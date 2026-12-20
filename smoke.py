"""One synthetic MCP episode. Run only in an empty disposable directory."""
import base64
import io
import json
import os
from pathlib import Path
import secrets
import sys

import ezdxf
from PIL import Image, ImageDraw


def picture(circle=None):
    image = Image.new("RGB", (64, 64), "white")
    draw = ImageDraw.Draw(image)
    color = secrets.choice(["red", "blue", "green", "yellow"])
    if circle is None:
        draw.rectangle((24, 24, 40, 40), fill=color)
    else:
        x, y, _ = circle.dxf.center * 3.2
        r = circle.dxf.radius * 3.2
        draw.ellipse((x-r, y-r, x+r, y+r), outline="black", fill=color)
    buf = io.BytesIO()
    image.save(buf, "PNG")
    return dict(type="image", mimeType="image/png", data=base64.b64encode(buf.getvalue()).decode())


TOOLS = [
    ("drawing", "Get the input image", {}),
    ("create_circle", "Create a circle at (10,10) mm with radius 5 mm and render it",
     {"square_color": {"type": "string"}}),
    ("submit", "Save the DXF", {"circle_color": {"type": "string"}}),
]


def serve():
    doc = ezdxf.new("R2013", units=4)
    stage = 0
    for line in sys.stdin:
        request = json.loads(line)
        if "id" not in request:
            continue
        method = request["method"]
        response = dict(jsonrpc="2.0", id=request["id"])
        if method == "initialize":
            result = dict(protocolVersion="2025-06-18", capabilities={"tools": {}},
                          serverInfo=dict(name="smoke", version="1"))
        elif method == "tools/list":
            result = dict(tools=[
                dict(name=name, description=desc, inputSchema=dict(
                    type="object", properties=props, required=list(props), additionalProperties=False))
                for name, desc, props in TOOLS])
        elif method == "tools/call" and stage < len(TOOLS):
            params = request["params"]
            args = params.get("arguments", {})
            name, _, props = TOOLS[stage]
            if (params.get("name") != name or not isinstance(args, dict)
                    or args.keys() != props.keys() or not all(isinstance(v, str) for v in args.values())):
                result = dict(isError=True, content=[dict(type="text", text="Invalid smoke operation")])
            else:
                if stage == 0:
                    block = picture()
                elif stage == 1:
                    block = picture(doc.modelspace().add_circle((10, 10), 5))
                else:
                    with open("submission.dxf", "x", encoding="utf8") as stream:
                        doc.write(stream)
                    block = dict(type="text", text="Saved")
                result = dict(content=[block])
                stage += 1
        else:
            response["error"] = dict(code=-32601, message="Unavailable")
            print(json.dumps(response), flush=True)
            continue
        response["result"] = result
        if method == "tools/call":
            with open("calls.jsonl", "a") as log:
                print(json.dumps([request, response]), file=log)
        print(json.dumps(response), flush=True)


if __name__ == "__main__":
    if len(sys.argv) == 2:
        os.chdir(Path(sys.argv[1]))
    serve()
