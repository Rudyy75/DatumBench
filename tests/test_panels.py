"""Manual PNG readings. Only the final comparison opens the private geometry."""
from collections import Counter
from hashlib import sha256
from itertools import accumulate, combinations, pairwise
from pathlib import Path

import ezdxf
import pytest

from development import Environment
from prepare import contours
from test_plate_pair import dxf_edges

# Edge and hole readings (right, down), hole chains, then row drops, shifts and pitches.
READINGS = {
    "fork": (150, (33.5, 33), (21.5, 21), (6, [12,70,93,36], 12,126, {"TR"}), [
        (0, 0, 16, [28,31,76]), (27.5, -7.5, 14, [26.5,25,90,25]),
        (28.5, 13, 16, [28,27,68,26]), (28.5, -8, 14, [25,27,30,29,25,24])]),
    "pendant": (124, (30, 33.5), (16, 22.5), (5, [14,52,82,24,59], 11,102, {"BR"}), [
        (0, 0, 18, [31,32.5,34,30,23]), (30.5, 15.5, 14, [25,28,30,26,29,26]),
        (28, -14.5, 16, [29,24,25.5,32,24])]),
    "saddle": (166, (34, 33), (21, 21), (6.5, [13,75,56,48], 13,141, {"BL","TR"}), [
        (0, 0, 14, [24,23,28,25]), (26, -7.5, 16, [29,30,27,31,33]),
        (25, 12.5, 12, [22,21,55,25]), (26, 8.5, 16, [26,68,24]), (25, 19.5, 14, [72,28])]),
    "comb": (154, (73, 34.5), (62, 21.5), (5.5, [11,77,78,53], 11,130, {"BR"}), [
        (0, 0, 16, [30,25,28,31]), (30.5, 11.5, 14, [25,26,24,28]),
        (18, -56.5, 12, [21,23,22,26,25,26,27]), (26.5, 68, 16, [30,31,25])]),
    "yoke": (160, (30.5, 33), (18.5, 21), (6, [12,40,62,64,29], 12,136, {"BL","TR"}), [
        (0, 0, 14, [20,58,26,29,24]), (27, 4.5, 16, [76,27,25]),
        (23.5, 7, 12, [23,25,24.5,22,25]), (22.5, -12, 14, [26,23,25,20,64]),
        (23, 38.5, 16, [27,25,69])]),
}

# Solved straight runs and (cx, cy, radius, start, end) for each drawing.
OUTLINES = {
    "fork": ([
        [(7,0),(44,0),(44,16),(66,16),(66,0),(217,0)],
        [(224,7),(224,36),(210,36),(210,60),(224,60),(224,118),(197,150),(150,150),(150,83)],
        [(114,83),(114,150),(7,150)], [(0,143),(0,7)]],
        [(7,7,7,180,270),(217,7,7,270,360),(132,83,18,180,360),(7,143,7,90,180)]),
    "pendant": ([
        [(9,0),(184,0),(184,48),(246,48),(246,70),(211,70)],
        [(211,98),(246,98),(246,115)],
        [(237,124),(114,124),(114,108),(82,108),(82,124),(9,124)],
        [(0,115),(0,63),(16,63),(16,43),(0,43),(0,9)]],
        [(9,9,9,180,270),(211,84,14,90,270),(237,115,9,0,90),(9,115,9,90,180)]),
    "saddle": ([
        [(0,160),(0,67),(58,0),(94,0),(94,60)], [(126,60),(126,0),(200,0)],
        [(206,6),(206,42),(184,42),(184,72),(206,72),(206,122),(163,122),
         (163,166),(82,166),(82,152),(56,152),(56,166),(6,166)]],
        [(6,160,6,90,180),(110,60,16,0,180),(200,6,6,270,360)]),
    "comb": ([
        [(8,0),(110,0),(110,17),(138,17),(138,0),(188,0),(232,35),(232,77),
         (213,77),(213,111),(232,111),(232,146)], [(224,154),(8,154)],
        [(0,146),(0,124),(39,124)], [(39,92),(0,92),(0,61),(62,61)], [(62,35),(0,35),(0,8)]],
        [(8,8,8,180,270),(224,146,8,0,90),(8,146,8,90,180),
         (39,108,16,270,450),(62,48,13,270,450)]),
    "yoke": ([
        [(0,153),(0,75),(14,75),(14,59),(0,59),(0,38),(42,38),(42,0),(138,0),(138,44)],
        [(172,44),(172,0),(213,0)], [(220,7),(220,79),(197,79)],
        [(197,105),(220,105),(220,131),(188,160),(92,160),(92,108)], [(62,108),(62,160),(7,160)]],
        [(7,153,7,90,180),(155,44,17,0,180),(213,7,7,270,360),
         (197,92,13,90,270),(77,108,15,180,360)]),
}

REVIEWED = {
    ("comb", "edge"): "dd51fec2245964f0f57c55f0331d621d557acb952d20778290a6e22248819a5d",
    ("comb", "hole"): "e76161f19cea2bd5a5ee3d5dc809af39ae0c052d233e1c3b0309c26e67b94c86",
    ("fork", "edge"): "04d763da605cd4f84b6ddb02a479ca1796eef2f5b1d405be3299049e81c67523",
    ("fork", "hole"): "3f843152ae6711322af2a4dedc5245fc2a36b4cea9d1210e9a549c7d39f2b6f1",
    ("pendant", "edge"): "16ea663dc541c5b66bbe86dfd918eda80da85f8d63968f49e6b584b1b3402e3d",
    ("pendant", "hole"): "94af9d205bb91da2943dc6d3f8f475f806225b27148bde97423e7e7744d77ff8",
    ("saddle", "edge"): "baf429bb85c9c911ea3c47e47d3dab57231e9a66842116f6ab52ff020b09f204",
    ("saddle", "hole"): "0b73b39c65c5677251864213dbd683f8337d3eada62b8624dc93c9aadd568c83",
    ("yoke", "edge"): "7b6870e47b88fed15ab3c3414f6b4be48c3dd9b0611770a9718ee6d6e5f82e3f",
    ("yoke", "hole"): "92381ef24d8b23d86168cc48da523043a4324252d5b290a669cd92c49482cb85",
}


def reconstruct(key, variant):
    runs, arcs = OUTLINES[key]
    for run in runs:
        for a, b in pairwise(run):
            yield dict(action="line", start=list(a), end=list(b))
    for x, y, r, a, b in arcs:
        yield dict(action="arc", center=[x, y], radius=r, start_angle=a, end_angle=b)
    height, edge, hole, grid, rows = READINGS[key]
    dia, steps, low, span, omitted = grid
    columns = list(accumulate(steps))
    for i, x in enumerate(columns):
        for row, y in (("B", low), ("T", low+span)):
            if i == 0 and row+"L" in omitted or i == len(columns)-1 and row+"R" in omitted:
                continue
            yield dict(action="circle", center=[x, y], radius=dia/2)
    if variant == "edge":
        first, y = edge[0], height-edge[1]
    else:
        first, y = columns[0]+hole[0], low+span-hole[1]
    for drop, shift, side, pitches in rows:
        y -= drop
        first += shift
        r = side/2
        for x in accumulate(pitches, initial=first):
            yield dict(action="rectangle", lower=[x-r, y-r], upper=[x+r, y+r])
    yield dict(action="submit")


def validate(root, key, variant):
    task = root / key / variant
    png = (task / "public/drawing.png").read_bytes()
    assert sha256(png).hexdigest() == REVIEWED[key, variant], "Review changed PNG"
    actions = list(reconstruct(key, variant))
    env = Environment()
    try:
        public, _ = env.reset(task)
        assert public["drawing"] == png
        assert env.reference == (root / key / "private/reference.dxf").resolve()
        batch = public["batch"]
        for i in range(0, len(actions), batch):
            obs, reward, done, truncated, info = env.step(actions[i:i+batch])
            assert all(r["ok"] for r in obs["results"]), obs
        assert done and not truncated and reward == 1, info
        actual = Counter(dxf_edges(ezdxf.readfile(env.path)))
        assert actual == Counter(dxf_edges(ezdxf.readfile(env.reference)))
        part = contours(env.path)
        gap = min(a.distance(b) for a, b in combinations([part.exterior, *part.interiors], 2))
        assert gap > 0
        assert len(env.history) == 2
        print(key, variant, len(actions), len(env.history), reward, actual.total(), round(gap, 3))
        return actual
    finally:
        env.close()


@pytest.mark.parametrize("key, variant", REVIEWED)
def test_panel(panels, key, variant):
    validate(panels, key, variant)


if __name__ == "__main__":
    for pair in REVIEWED:
        submitted = validate(Path("tasks/panels_marked"), *pair)
        original = Path("tasks/panels") / pair[0] / "private/reference.dxf"
        if original.exists():
            assert submitted == Counter(dxf_edges(ezdxf.readfile(original)))
