import json
from pathlib import Path
import subprocess
from uuid import uuid4

import pytest

from cad_stdio import image
from episode import COUNTERS, read
from pilot import MODEL, Session, evaluate, isolation, lines, quota, stage
from policy import construction
from prepare import load_task, prepare


def init(work, cid):
    return dict(event="init", conversation_id=cid, init=dict(
        model=MODEL, cwd=str(work), permission_mode="request-review"))


def test_isolated_pilot(tmp_path):
    task = tmp_path / "task"
    src = Path("assets/fluxpad/302_PLATE")
    prepare(src.with_suffix(".PDF"), src.with_suffix(".DXF"), task)
    public, reference, _ = load_task(task)
    run = tmp_path / "isolated"
    run.mkdir()
    work, env, gate, server = stage(run, public)
    isolation(work, env, gate)
    backend = run / "backend"
    assert {p.name for p in backend.iterdir()} == {
        "environment.py", "cad_stdio.py", "public.json", "drawing.png", "gate.py"}
    assert str(task) not in str(server) and str(reference) not in str(server)
    assert not list(work.iterdir())
    actions = list(construction(reference))
    requests = []
    cid = str(uuid4())
    session = Session(work)
    session.accept(init(work, cid))
    for i, batch in enumerate([None, [{"action": "render"}], actions[:32], actions[32:]]):
        name = "drawing" if batch is None else "cad"
        args = {} if batch is None else {"actions": batch}
        params = dict(ServerName="datum", ToolName=name, Arguments=args)
        call = dict(name="call_mcp_tool", args=params)
        decision = subprocess.check_output(gate, input=json.dumps({"toolCall":call}),
                                           cwd=work, env=env, timeout=10, text=True)
        assert json.loads(decision)["decision"] == "allow"
        requests.append(dict(jsonrpc="2.0", id=i, method="tools/call",
                             params=dict(name=name, arguments=args,
                                         _meta={"antigravity.google/conversation_id":cid})))
        session.accept(dict(event="step_update", step_update=dict(conversation_id=cid,
                      step_type="agent_response", state="DONE", usage=dict.fromkeys(COUNTERS, 5))))
        session.accept(dict(event="step_update", step_update=dict(conversation_id=cid,
                      step_type="tool", state="DONE", tool_name="call_mcp_tool", tool_info=dict(parameters=params))))
    session.accept(dict(event="result", result=dict(conversation_id=cid, status="SUCCESS",
                                                   usage=dict.fromkeys(COUNTERS, 20))))
    out = subprocess.run(server, cwd=work, env=env, text=True, capture_output=True, timeout=60,
                         input="".join(json.dumps(r)+"\n" for r in requests))
    assert out.returncode == 0, out.stderr
    assert not list(work.iterdir())
    responses = [json.loads(row)["result"]["content"] for row in out.stdout.splitlines()]
    assert responses[0][1] == image(public["drawing"])
    assert responses[1][1]["type"] == "image"
    assert all(k not in out.stdout for k in ("reference", "reward", "score", "302_PLATE"))
    assert not (backend / "score.json").exists()
    assert evaluate(task, run, session) == dict(status="submitted", reward=1, comparison=True)
    assert read(run / "reconstruction/result.json")["usage"]["total_tokens"] == 20


def test_reject_identity_tools_usage(tmp_path):
    cid = str(uuid4())
    session = Session(tmp_path)
    wrong = init(tmp_path, cid)
    wrong["init"]["model"] = "gemini-4-hydrogen-low"
    with pytest.raises(ValueError, match="identity"):
        session.accept(wrong)
    session.accept(init(tmp_path, cid))
    with pytest.raises(ValueError, match="unexpected_tool"):
        session.accept(dict(event="step_update", step_update=dict(conversation_id=cid,
                       step_type="tool", state="ACTIVE", tool_name="run_command")))
    with pytest.raises(ValueError, match="session"):
        session.accept(dict(event="result", result=dict(status="SUCCESS", conversation_id=str(uuid4()))))
    with pytest.raises(ValueError, match="usage"):
        session.accept(dict(event="result", result=dict(status="SUCCESS", conversation_id=cid, usage={})))
    with pytest.raises(ValueError, match="quota_exhausted"):
        session.accept(dict(event="result", result=dict(status="ERROR", error="Quota exceeded")))
    with pytest.raises(ValueError, match="quota_unavailable"):
        quota(dict(status="ERROR"))


def test_inline_image_round_trip():
    import base64
    from acp_probe import prompt
    from environment import Environment
    from PIL import Image
    import io
    with Image.new("RGB", (3300, 2550), "white") as sheet:
        file = io.BytesIO()
        sheet.save(file, format="PNG")
    env = Environment()
    try:
        env.start(dict(turns=5, operations=5, batch=2, allowed=["circle", "render"]))
        feedback = env.step([dict(action="circle", center=[10, 10], radius=5), dict(action="render")])
        for png in (file.getvalue(), feedback[0]["results"][1]["image"]):
            message = json.loads(json.dumps(prompt("synthetic", "Inspect", png)))
            block = message["params"]["prompt"][1]
            assert block.keys() == {"type", "mimeType", "data"}
            assert base64.b64decode(block["data"], validate=True) == png
    finally:
        env.close()
    with pytest.raises(ValueError):
        prompt("synthetic", "Inspect", b"filename.png")
