"""Synthetic mutations only, never model observations."""
from pathlib import Path
import ezdxf
import pytest
from grade import grade, published_plate, match

REF = Path("assets/fluxpad/302_PLATE.DXF")


def fixture():
    doc = ezdxf.readfile(REF)
    for e in doc.modelspace():
        e.translate(45, 24.5, 0)
    return doc


@pytest.mark.parametrize("defect,strict,comparison", [
    ("correct", True, True), ("polyline", True, True), ("split", True, True),
    ("shift0.049", True, True), ("shift0.05", True, False), ("shift0.051", False, False),
    ("shift2.25", False, False), ("shift3.25", False, False), ("pitch18", False, False),
    ("wrong_size", False, True), ("rounded", False, True), ("units", False, True),
    ("translation", False, True), ("scale", False, False), ("duplicate", False, False),
    ("hole", False, False), ("extra", False, False), ("radius", False, False),
    ("arc", False, False), ("open", False, False), ("cross", False, False),
    ("box", False, False), ("empty", False, False), ("corrupt", False, False)])
def test_matrix(tmp_path, defect, strict, comparison):
    doc = fixture()
    space = doc.modelspace()
    line = space[0]
    hole = space.query("CIRCLE")[0]
    if defect.startswith("shift"):
        for e in list(space)[:8]:
            e.translate(0, -float(defect[5:]), 0)
    elif defect == "pitch18":
        for e in list(space)[:4] + list(space)[-4:]:
            e.translate(-1, 0, 0)
    elif defect in ("polyline", "wrong_size", "cross"):
        for e in list(space)[:4]:
            space.delete_entity(e)
        p = [(48, 27), (62, 27), (62, 41), (48, 41)]
        if defect == "wrong_size":
            p = [(47.9, 27), (62.1, 27), (62.1, 41), (47.9, 41)]
        if defect == "cross":
            p[1], p[2] = p[2], p[1]
        space.add_lwpolyline(p[::-1], close=True)
    elif defect == "split":
        space.add_line(line.dxf.end, (62, 34))
        line.dxf.end = (62, 34)
    elif defect == "rounded":
        for e in list(space)[14:22]:
            space.delete_entity(e)
    elif defect == "units":
        doc.units = 6
    elif defect == "translation":
        for e in space:
            e.translate(1, 0, 0)
    elif defect == "scale":
        for e in space:
            e.scale_uniform(2)
    elif defect == "duplicate":
        space.add_entity(line.copy())
    elif defect == "hole":
        space.delete_entity(hole)
    elif defect == "extra":
        space.add_circle((26, 25), 1.1)
    elif defect == "radius":
        hole.dxf.radius += 0.1
    elif defect == "arc":
        space.query("ARC")[0].dxf.radius += 0.1
    elif defect == "open":
        space.delete_entity(line)
    elif defect in ("box", "empty"):
        space.delete_all_entities()
        if defect == "box":
            space.add_lwpolyline([(0, 0), (70, 0), (70, 49), (0, 49)], close=True)
    path = tmp_path / "saved.dxf"
    doc.saveas(path)
    if defect == "corrupt":
        path.write_bytes(b"not dxf")
    score = grade(REF, path)
    assert score["pass"] == strict, score
    assert 0 <= score["progress"] <= 1 and (score["progress"] == 1) == strict
    assert published_plate(REF, path) == comparison


def test_unique_matching():
    assert match([1, 1], [1], lambda a, b: a == b) == 1
    assert match([1, 0], [0, 1], lambda a, b: b <= a) == 2
