"""Offline only. Negotiate ACP capabilities and round-trip public image blocks locally."""
import base64
import json
from pathlib import Path
import subprocess
import tempfile

from cad_stdio import image


def prompt(session, text, png):
    if not png.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValueError("Expected a PNG")
    return dict(jsonrpc="2.0", id=2, method="session/prompt",
                params=dict(sessionId=session, prompt=[dict(type="text", text=text), image(png)]))


def capabilities():
    request = dict(jsonrpc="2.0", id=1, method="initialize",
                   params=dict(protocolVersion=1, clientCapabilities={},
                               clientInfo=dict(name="datumbench", version="1")))
    with tempfile.TemporaryDirectory() as folder:
        reply = subprocess.check_output(
            ["agy", "acp", "--stdio", "--disable-telemetry", "--include-default-customizations=false",
             "--app-data-dir", "probe", "--gemini-dir", folder],
            input=json.dumps(request)+"\n", text=True, cwd=folder, timeout=15)
    result = json.loads(reply)["result"]
    if not result["agentCapabilities"]["promptCapabilities"].get("image"):
        raise ValueError("Image prompts unavailable")
    return result["agentInfo"]


if __name__ == "__main__":
    import sys
    print(capabilities())
    for path in sys.argv[1:]:
        data = Path(path).read_bytes()
        wire = json.dumps(prompt("offline", "Inspect the image.", data))
        block = json.loads(wire)["params"]["prompt"][1]
        if base64.b64decode(block["data"], validate=True) != data:
            raise ValueError("Image changed")
        print(path, len(data), "bytes, local round trip passed")
