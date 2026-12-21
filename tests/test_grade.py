"""Synthetic mutations only, never model observations."""
import ezdxf
import pytest
import development
from grade import grade, published_plate, match


def fixture(ref):
    doc = ezdxf.readfile(ref)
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
    ("box", False, False), ("empty", False, False), ("corrupt", False, False),
    ("offset0.049", True, True), ("offset0.05", True, False), ("offset0.051", False, False),
    ("rad0.049", True, True), ("rad0.05", True, False), ("rad0.051", False, False),
    ("rad-0.05", True, False), ("split_circle", True, True), ("hole_box", False, False),
    ("mirror", False, False), ("rotate", False, False), ("extra_tiny", False, False),
    ("partial_edge", False, False), ("duplicate_hole", False, False), ("outside", False, False),
    ("nested", False, False), ("unsupported", False, False), ("nonplanar", False, False),
    ("chamfer", False, True), ("wrong_sweep", False, True),
    ("reverse", True, True), ("unsubmitted", False, False)])
@pytest.mark.parametrize("scorer", [grade, development.grade], ids=["pilot", "development"])
def test_matrix(tmp_path, defect, strict, comparison, scorer, fluxpad):
    ref = fluxpad.with_suffix(".DXF")
    doc = fixture(ref)
    space = doc.modelspace()
    line = space[0]
    hole = space.query("CIRCLE")[0]
    if defect.startswith("offset"):
        hole.translate(float(defect[6:]), 0, 0)
    elif defect.startswith("rad") and defect != "radius":
        hole.dxf.radius += float(defect[3:])
    elif defect in ("split_circle", "hole_box"):
        x, y, _ = hole.dxf.center
        space.delete_entity(hole)
        if defect == "split_circle":
            for start, end in [(250, 10), (10, 250)]:
                space.add_arc((x, y), 1.1, start, end)
        else:
            space.add_lwpolyline([(x+i, y+j) for i,j in [(-1.1,-1.1), (1.1,-1.1),
                                                       (1.1,1.1), (-1.1,1.1)]], close=True)
    elif defect == "mirror":
        for e in space:
            e.scale(-1, 1, 1)
            e.translate(70, 0, 0)
    elif defect == "rotate":
        for e in space:
            e.rotate_z(3.141592653589793)
            e.translate(70, 49, 0)
    elif defect == "extra_tiny":
        space.add_circle((26, 25), 0.01)
    elif defect == "partial_edge":
        space.add_line(line.dxf.start, (62, 34))
    elif defect == "duplicate_hole":
        space.add_entity(hole.copy())
    elif defect == "outside":
        space.add_circle((80, 20), 1)
    elif defect == "nested":
        space.add_circle(hole.dxf.center, 0.2)
    elif defect == "unsupported":
        space.add_point((0, 0))
    elif defect == "nonplanar":
        hole.translate(0, 0, 0.001)
    elif defect in ("chamfer", "wrong_sweep"):
        arc = space.query("ARC")[0]
        if defect == "chamfer":
            space.add_line(arc.start_point, arc.end_point)
            space.delete_entity(arc)
        else:
            arc.dxf.start_angle, arc.dxf.end_angle = arc.dxf.end_angle, arc.dxf.start_angle
    elif defect == "reverse":
        for e in space.query("LINE"):
            e.dxf.start, e.dxf.end = e.dxf.end, e.dxf.start
    elif defect.startswith("shift"):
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
    if defect != "unsubmitted":
        doc.saveas(path)
    if defect == "corrupt":
        path.write_bytes(b"not dxf")
    score = scorer(ref, path)
    assert score["pass"] == strict, score
    assert 0 <= score["progress"] <= 1 and (score["progress"] == 1) == strict
    assert published_plate(ref, path) == comparison


def test_unique_matching():
    assert match([1, 1], [1], lambda a, b: a == b) == 1
    assert match([1, 0], [0, 1], lambda a, b: b <= a) == 2

def test_same_vertices_different_profile(tmp_path):
    paths = []
    for i, order in enumerate(([0, 1, 2, 4, 3], [0, 4, 1, 2, 3])):
        points = [(0, 0), (10, 0), (10, 10), (0, 10), (5, 5)]
        doc = ezdxf.new(units=4)
        doc.modelspace().add_lwpolyline([points[j] for j in order], close=True)
        path = tmp_path / f"v{i}.dxf"
        doc.saveas(path)
        paths.append(path)
    assert "outer profile" in grade(*paths)["defects"]


@pytest.mark.parametrize("invalid", [b"", b"0\nSECTION\n2\nENTITIES\n0\nLINE\n10\nnan\n", b"\xff\x00"])
def test_malformed(tmp_path, invalid, fluxpad):
    path = tmp_path / "broken.dxf"
    ref = fluxpad.with_suffix(".DXF")
    path.write_bytes(invalid)
    assert not grade(ref, path)["pass"]
    assert not development.grade(ref, path)["pass"]
    assert not published_plate(ref, path)
