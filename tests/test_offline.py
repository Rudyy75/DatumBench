import base64
import io
import json
import subprocess
import sys
from collections import Counter
from pathlib import Path

import ezdxf
import pytest
from PIL import Image, ImageColor

from prepare import contours, prepare, load_task


def test_fluxpad(tmp_path, fluxpad):
    source = fluxpad
    ref = source.with_suffix(".DXF")
    task = tmp_path / "plate"
    data = prepare(source.with_suffix(".PDF"), ref, task)
    assert data["drawing_sha256"] == "fb547ecb396957fff28374f83358e7edd454c5eb45e62e4b85b5d243535ee2f2"
    assert data["reference_sha256"] == "c36b5624e66f462ed18836080baf2aa117e320047585e6d3df9da27890bb0040"
    assert data["reference_offset_mm"] == [45, 24.5]
    assert Image.open(task / "public/drawing.png").size == (3300, 2550)
    space = ezdxf.readfile(ref).modelspace()
    assert Counter(e.dxftype() for e in space) == dict(LINE=28, ARC=12, CIRCLE=6)
    assert all(e.dxf.radius == pytest.approx(1.1) for e in space.query("CIRCLE"))
    part = contours(ref)
    assert part.bounds == (-45, -24.5, 25, 24.5)
    assert len(part.interiors) == 11
    assert sorted(r.bounds for r in part.interiors if len(r.coords) == 5) == [
        (x, y, x + 14, y + 14) for x in (-16, 3) for y in (-16.5, 2.5)]
    rounded = next(r for r in part.interiors if r.bounds == (-37, -17.3, -21.4, -1.7))
    assert len(rounded.coords) > 8


def test_other_task(tmp_path):
    drawing = tmp_path / "input.png"
    Image.new("RGB", (120, 120), "white").save(drawing)
    doc = ezdxf.new(units=4)
    doc.modelspace().add_lwpolyline([(0, 0), (2, 0), (2, 1), (0, 1)], close=True)
    ref = tmp_path / "secret.dxf"
    doc.saveas(ref)
    dest = tmp_path / "other"
    prepare(drawing, ref, dest)
    public, private, tolerance = load_task(dest)
    assert private == ref and tolerance == 0.05
    assert "secret" not in str(public) and "reference" not in public
    manifest = dest / "task.json"
    data = json.loads(manifest.read_text())
    data["public"]["turns"] = 0
    manifest.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="budget"):
        load_task(dest)
    assert [p.name for p in (dest / "public").iterdir()] == ["drawing.png"]
    with pytest.raises(ValueError, match="page"):
        prepare(drawing, ref, tmp_path / "bad", page=0)
    doc.modelspace().add_point((1, 1))
    doc.saveas(ref)
    with pytest.raises(ValueError, match="Unsupported"):
        contours(ref)



def color(block):
    image = Image.open(io.BytesIO(base64.b64decode(block["data"])))
    return next(c for c in ("red", "green", "blue", "yellow")
                if ImageColor.getrgb(c) == image.getpixel((32, 32)))


def test_smoke(tmp_path):
    events = tmp_path / "events.jsonl"
    with subprocess.Popen([sys.executable, str(Path(__file__).resolve().parents[1] / "datumbench/smoke.py")],
                          cwd=tmp_path, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          text=True) as proc:
        def rpc(method, **params):
            request = dict(jsonrpc="2.0", id=1, method=method, params=params)
            print(json.dumps(request), file=proc.stdin, flush=True)
            response = json.loads(proc.stdout.readline())
            with events.open("a") as log:
                print(json.dumps([request, response]), file=log)
            return response["result"]

        assert "tools" in rpc("initialize")["capabilities"]
        assert len(rpc("tools/list")["tools"]) == 3
        assert rpc("tools/call", name="submit")["isError"]
        square, = rpc("tools/call", name="drawing")["content"]
        circle, = rpc("tools/call", name="create_circle",
                      arguments={"square_color": color(square)})["content"]
        assert rpc("tools/call", name="submit",
                   arguments={"circle_color": color(circle)})["content"][0]["text"] == "Saved"
        proc.stdin.close()
        assert proc.wait(timeout=10) == 0
    drawing, creation, submission = [json.loads(line) for line in events.read_text().splitlines()[-3:]]
    for previous, current, key in [(drawing, creation, "square_color"),
                                   (creation, submission, "circle_color")]:
        assert color(previous[1]["result"]["content"][0]) == current[0]["params"]["arguments"][key]
    saved, = ezdxf.readfile(tmp_path / "submission.dxf").modelspace()
    assert saved.dxftype() == "CIRCLE"
    assert saved.dxf.center == (10, 10, 0) and saved.dxf.radius == 5
