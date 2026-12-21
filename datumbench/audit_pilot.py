"""Offline validation of one retained pilot attempt. Never invokes agy."""
from pathlib import Path
import sys

from episode import read, replay
from pilot import Session, TASK, lines, quota, require
from prepare import digest


def audit(run):
    frozen = read(run.parent / "freeze.json")
    require(read(run / "protocol.json") == frozen, "protocol_change")
    result = read(run / "result.json")
    for name, expected in result["hashes"].items():
        path = (run / name).resolve()
        require(path.is_relative_to(run.resolve()) and digest(path) == expected, "artifact_changed")
    require(digest(run / "backend/drawing.png") == frozen["task"]["png_sha256"], "input_changed")
    session = Session(Path(read(run / "isolation.json")["cwd"]))
    for entry in lines(run / "agy.jsonl"):
        session.accept(entry)
    require(session.finished and session.cid == result["conversation"], "session_mismatch")
    require(session.usage == result["usage"] and session.turns == result["responses"], "usage_mismatch")
    names = [params["ToolName"] for params, usage in session.calls]
    require(names == lines(run / "backend/gate.jsonl"), "gate_mismatch")
    requests = lines(run / "backend/calls.jsonl")
    require(len(requests) == len(names), "call_count")
    for request, (args, _) in zip(requests, session.calls):
        params = request["params"]
        require(params["name"] == args["ToolName"] and params.get("arguments", {}) == args.get("Arguments", {}),
                "arguments_mismatch")
        require(params["_meta"]["antigravity.google/conversation_id"] == session.cid, "session_mismatch")
    if result["status"] in ("submitted", "truncated"):
        require(replay(TASK, run / "reconstruction") == dict(status=result["status"], reward=result["reward"]),
                "replay_mismatch")
    elif result.get("error") == "missing_cad_actions":
        require(names == ["drawing"] and result["reward"] is None and not (run / "backend/submission.dxf").exists(),
                "unexpected_submission")
    return dict(status=result["status"], error=result.get("error"), reward=result["reward"],
                tools=names, usage=session.usage, before=quota(read(run / "before.json")),
                after=quota(read(run / "after.json")))


if __name__ == "__main__":
    print(audit(Path(sys.argv[1])))
