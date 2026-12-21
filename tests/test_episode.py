import json
from pathlib import Path

import pytest

from environment import Environment
from episode import COUNTERS, read, record, replay
from policy import construction
from prepare import digest, prepare


@pytest.fixture(scope="module")
def task(tmp_path_factory, fluxpad):
    source = fluxpad
    folder = tmp_path_factory.mktemp("episodes") / "plate"
    prepare(source.with_suffix(".PDF"), source.with_suffix(".DXF"), folder)
    return folder


def reply(action, tokens=10):
    return dict(model="scripted", conversation_id="fake-session", action=action,
                usage=dict.fromkeys(COUNTERS, tokens))


def test_recovery_and_replay(task, tmp_path):
    run = tmp_path / "run"
    actions = list(construction(Path(read(task / "task.json")["reference"])))
    responses = iter([reply([{"action": "invalid"}, {"action": "render"}]),
                      reply(actions[:32], 20), reply(actions[32:], 30)])

    def agent(observation):
        assert "reference" not in observation and "reward" not in observation
        if observation.get("turns_remaining") == 59:
            assert not observation["results"][0]["ok"]
            assert observation["results"][1]["image"].startswith(b"\x89PNG")
        return next(responses)

    result = record(task, run, agent, plate=True)
    assert result["usage"]["total_tokens"] == 30 and result["operations"] == 49
    assert read(run / "score.json")["comparison"]
    assert replay(task, run) == {"status": "submitted", "reward": 1.0}
    with pytest.raises(FileExistsError):
        record(task, run, agent)
    (run / "score.json").write_text("{}")
    with pytest.raises(ValueError, match="Changed artifact"):
        replay(task, run)
    result["hashes"]["score.json"] = digest(run / "score.json")
    (run / "result.json").write_text(json.dumps(result))
    with pytest.raises(ValueError, match="Replay mismatch"):
        replay(task, run)


@pytest.mark.parametrize("status,bad", [
    ("identity_mismatch", {"model": "other"}),
    ("session_mismatch", {"conversation_id": "other"}),
    ("missing_usage", {"usage": {}}),
    ("counter_reset", {"usage": dict.fromkeys(COUNTERS, 2)}),
    ("token_limit", {"usage": dict.fromkeys(COUNTERS, 2_000_001)}),
    ("quota_exhausted", {"error": "quota_exhausted"}),
    ("authentication_failure", {"error": "authentication_failure"}),
    ("tool_error", {"error": "tool_error"}),
    ("cli_crash", {"error": "cli_crash"}),
    ("transport_error", {"error": "submitted"}),
    ("missing_response", None),
    ("timeout", TimeoutError()), ("transport_error", ConnectionError())])
def test_infrastructure(task, tmp_path, status, bad):
    run = tmp_path / "run"
    calls = []

    def agent(obs):
        calls.append(obs)
        if len(calls) == 1:
            return reply({"action": "save"})
        if isinstance(bad, Exception):
            raise bad
        return None if bad is None else reply({"action": "submit"}) | bad

    result = record(task, run, agent)
    assert len(calls) == 2 and result["status"] == status
    assert (run / "unsubmitted.dxf").exists() and not (run / "score.json").exists()
    assert replay(task, run) == {"status": status, "reward": None}


def test_lock_and_interrupt(task, tmp_path, monkeypatch):
    close = Environment.close

    def locked(env):
        if env.workspace:
            close(env)
            raise PermissionError()

    monkeypatch.setattr(Environment, "close", locked)
    run = tmp_path / "partial"

    def interrupt(_):
        raise KeyboardInterrupt()

    with pytest.raises(KeyboardInterrupt):
        record(task, run, interrupt)
    assert read(run / "cleanup.json") == {"error": "PermissionError"}
    assert replay(task, run) == {"status": "interrupted", "reward": None}
    assert replay(task, tmp_path) == {"status": "interrupted", "reward": None}


def test_truncated(task, tmp_path):
    run = tmp_path / "budget"
    result = record(task, run, lambda _: reply([{}]*300))
    assert result["reward"] == 0
    assert replay(task, run)["status"] == "truncated"

def test_mcp_round_trip(task, tmp_path):
    import base64
    import subprocess
    import sys

    run = tmp_path / "mcp"
    actions = list(construction(Path(read(task / "task.json")["reference"])))
    commands = [("initialize", {}), ("tools/list", {}), ("tools/call", {"name": "drawing"}),
                ("tools/call", {"name": "reference"})]
    for batch in ([{"action": "save", "path": "../outside.dxf"}, {"action": "render"}],
                  actions[:32], actions[32:]):
        commands.append(("tools/call", dict(name="cad", arguments={"actions": batch})))
    messages = [json.dumps(dict(jsonrpc="2.0", id=i, method=m, params=p))
                for i, (m, p) in enumerate(commands)]
    messages.insert(4, '{"jsonrpc":"2.0","id":1,"method":"tools/call","method":"initialize"}')
    proc = subprocess.run([sys.executable, str(Path(__file__).resolve().parents[1] / "datumbench/cad_stdio.py"), task, run, "--plate"],
                          input="\n".join(messages)+"\n", text=True, capture_output=True,
                          check=True, timeout=60, cwd=tmp_path)
    replies = [json.loads(line) for line in proc.stdout.splitlines()]
    assert len(replies) == len(messages)
    assert [tool["name"] for tool in replies[1]["result"]["tools"]] == ["drawing", "cad"]
    assert "error" in replies[3] and "error" in replies[4]
    delivered = replies[2]["result"]["content"]
    assert base64.b64decode(delivered[1]["data"]) == (task / "public/drawing.png").read_bytes()
    assert all(s not in proc.stdout for s in ("302_PLATE", "reference", "reward", "comparison", "tolerance"))
    first = replies[5]["result"]["content"]
    assert not json.loads(first[0]["text"])["results"][0]["ok"]
    assert first[1]["mimeType"] == "image/png"
    assert not (tmp_path / "outside.dxf").exists()
    assert json.loads(replies[-1]["result"]["content"][0]["text"])["status"] == "submitted"
    assert replay(task, run)["reward"] == 1
