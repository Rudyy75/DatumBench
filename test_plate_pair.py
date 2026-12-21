"""Independent transcription of the reviewed sheets, in drawing coordinates."""
from collections import Counter
from hashlib import sha256
from itertools import accumulate, pairwise, product

import ezdxf

from development import Environment
from plate_pair import generate


def segment(a, b):
    return tuple(sorted((a, b)))


def drawing_edges(hole):
    xs = list(accumulate([12, 39, 78, 39]))
    ys = [12, 12+88]
    x, y = (xs[0]+24.5, ys[1]-19.5) if hole else (36.5, 112-31.5)
    for col, row in product(xs, ys):
        yield ("CIRCLE", col, row, 2.5)
    for i, j in product(range(5), range(3)):
        a = x + 26.5*i + (7.5 if j == 1 else 0)
        b = y - 25.5*j
        for sign in (-7, 7):
            yield segment((a+sign, b-7), (a+sign, b+7))
            yield segment((a-7, b+sign), (a+7, b+sign))

    for level, left, width, depth in [(112, 70, 34, -10), (0, 98, 24, 8)]:
        right = left+width
        run = [(6, level), (left, level), (left, level+depth),
               (right, level+depth), (right, level), (180-6, level)]
        for a, b in pairwise(run):
            yield segment(a, b)
    for side, start in [(0, 270), (180, 90)]:
        yield segment((side, 6), (side, 56-8))
        yield segment((side, 56+8), (side, 112-6))
        yield ("ARC", side, 56, 8, start, (start+180) % 360)
    for a, b, start in [(6, 6, 180), (174, 6, 270), (6, 106, 90), (174, 106, 0)]:
        yield ("ARC", a, b, 6, start, (start+90) % 360)


def dxf_edges(doc):
    for entity in doc.modelspace():
        e = entity.dxf
        if entity.dxftype() == "LWPOLYLINE":
            assert entity.closed and not entity.has_arc
            points = list(entity.get_points("xy"))
            for a, b in pairwise(points + points[:1]):
                yield segment(a, b)
        elif entity.dxftype() == "LINE":
            yield segment((e.start.x, e.start.y), (e.end.x, e.end.y))
        else:
            item = (entity.dxftype(), e.center.x, e.center.y, e.radius)
            if entity.dxftype() == "ARC":
                item += (e.start_angle % 360, e.end_angle % 360)
            yield item



# Manual reading of the two public rasters. Any new raster needs a fresh review.
REVIEWED = {
    "edge": "34b4ca5d232888985f987c9ab7a0155f1ebfe4136d4fa6c70315ac72e6ce685c",
    "hole": "da0b9dd73efd986f02a6ea201c65c05d91a315be094b31f5337fb49374149243",
}


def actions_from_png(png):
    name, = [key for key, digest in REVIEWED.items() if digest == sha256(png).hexdigest()]
    for edge in drawing_edges(name == "hole"):
        if edge[0] == "CIRCLE":
            yield dict(action="circle", center=list(edge[1:3]), radius=edge[3])
        elif edge[0] == "ARC":
            yield dict(action="arc", center=list(edge[1:3]), radius=edge[3],
                       start_angle=edge[4], end_angle=edge[5])
        else:
            yield dict(action="line", start=list(edge[0]), end=list(edge[1]))
    yield dict(action="submit")


def test_pair(tmp_path):
    root = tmp_path / "pair"
    generate(root)
    for name in REVIEWED:
        task = root / name
        png = (task / "public/drawing.png").read_bytes()
        assert sha256(png).hexdigest() == REVIEWED[name]
        actions = list(actions_from_png(png))
        env = Environment()
        try:
            public, _ = env.reset(task)
            assert public["drawing"] == png
            assert env.reference == (root / "private/reference.dxf").resolve()
            for i in range(0, len(actions), public["batch"]):
                obs, reward, done, truncated, info = env.step(actions[i:i+public["batch"]])
                assert all(r["ok"] for r in obs["results"])
            assert done and not truncated and reward == 1, info
            assert (len(actions), len(env.history)) == (89, 3)
            assert Counter(dxf_edges(ezdxf.readfile(env.reference))) == Counter(dxf_edges(ezdxf.readfile(env.path)))
        finally:
            env.close()
