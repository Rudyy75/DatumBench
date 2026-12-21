"""Recheck a synthetic session from disk without running agy."""
import base64
import io
import json
from pathlib import Path
import sys

import ezdxf
from PIL import Image, ImageColor

from transport import MODEL


def verify(run):
    if not __debug__:
        raise RuntimeError("Verification requires assertions enabled")
    def lines(name):
        return [json.loads(line) for line in (run / name).read_text(encoding="utf8").splitlines()]

    events = lines("events.jsonl")
    first = events[0]
    assert first["event"] == "init" and first["init"]["model"] == MODEL
    cid = first["conversation_id"]
    assert cid and Path(first["init"]["cwd"]).name == "empty"
    completed = []
    for event in events:
        data = event.get(event["event"], event)
        assert data.get("conversation_id", cid) == cid
        assert data.get("model", MODEL) == MODEL
        if data.get("step_type") == "tool":
            assert data["tool_name"] == "call_mcp_tool" and data["state"] != "ERROR"
            assert data["tool_info"]["parameters"]["ServerName"] == "smoke"
            if data["state"] == "DONE":
                completed.append(data["tool_info"]["parameters"])
    assert events[-1]["event"] == "result"
    result = events[-1]["result"]
    assert result["status"] == "SUCCESS" and result["usage"]["total_tokens"] > 0
    assert lines("gate.jsonl") == ["call_mcp_tool"] * 3
    calls = lines("calls.jsonl")
    assert [req["params"]["name"] for req, _ in calls] == ["drawing", "create_circle", "submit"]
    assert len(completed) == 3
    for tool, (request, response) in zip(completed, calls):
        assert request["params"]["_meta"]["antigravity.google/conversation_id"] == cid
        assert request["id"] == response["id"] and not response["result"].get("isError")
        assert tool["ToolName"] == request["params"]["name"]
        assert tool["Arguments"] == request["params"].get("arguments", {})
    for (_, response), (request, _), key in zip(calls, calls[1:], ["square_color", "circle_color"]):
        block, = response["result"]["content"]
        assert block["type"] == "image" and block["mimeType"] == "image/png"
        image = Image.open(io.BytesIO(base64.b64decode(block["data"], validate=True)))
        color = request["params"]["arguments"][key]
        assert color in {"red", "blue", "yellow", "green"}
        assert image.getpixel((32, 32)) == ImageColor.getrgb(color)
    doc = ezdxf.readfile(run / "submission.dxf")
    circle, = doc.modelspace()
    assert doc.units == 4 and circle.dxftype() == "CIRCLE"
    assert circle.dxf.center == (10, 10, 0) and circle.dxf.radius == 5
    for file in ("before.json", "after.json"):
        assert json.loads((run / file).read_text())["status"] == "SUCCESS"
    return {"model": MODEL, "usage": result["usage"], "synthetic_reward": 1}


if __name__ == "__main__":
    print(verify(Path(sys.argv[1])))
