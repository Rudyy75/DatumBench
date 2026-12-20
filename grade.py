"""Private saved-artifact checks. All distances are in millimetres."""
from math import dist

import ezdxf
from shapely import Polygon, MultiLineString
from shapely.affinity import translate

from prepare import contours


def normalized(path, require_mm=True):
    part = contours(path, require_mm)
    x, y = part.bounds[:2]
    return translate(part, -x, -y)


def size(ring):
    x, y, u, v = ring.bounds
    return u-x, v-y


def center(ring):
    c = Polygon(ring).centroid
    return c.x, c.y


def match(expected, actual, accepts):
    # Augmenting paths prevent reuse even for closely spaced features.
    links = [[j for j, b in enumerate(actual) if accepts(a, b)] for a in expected]
    owners = {}

    def assign(i, seen):
        for j in links[i]:
            if j in seen:
                continue
            seen.add(j)
            if j not in owners or assign(owners[j], seen):
                owners[j] = i
                return True
        return False

    for i in range(len(expected)):
        assign(i, set())
    return len(owners)


def grade(reference, submission, tolerance=0.05):
    curves, predicted = [], []
    source = contours(reference, curves=curves)
    x, y = source.bounds[:2]
    ref = translate(source, -x, -y)
    curves = [((u-x, v-y), r, translate(edge, -x, -y)) for (u, v), r, edge in curves]
    try:
        actual = contours(submission, require_mm=False, curves=predicted)
        units = ezdxf.readfile(submission).units
    except (OSError, ezdxf.DXFError, ValueError) as error:
        return {"pass": False, "defects": ["invalid CAD"], "detail": str(error), "progress": 0.0}
    defects = []
    origin = dist(actual.bounds[:2], (0, 0))
    scale = max(abs(x-y) for x, y in zip(size(actual), size(ref)))
    outer = actual.exterior.hausdorff_distance(ref.exterior)
    if units != 4:
        defects.append("units")
    if origin > tolerance + 1e-9:
        defects.append("origin")
    if scale > tolerance + 1e-9:
        defects.append("scale")
    if outer > tolerance + 1e-9:
        defects.append("outer profile")

    def covered(edges, candidates):
        for c, r, edge in edges:
            pieces = [g for p, radius, g in candidates
                      if dist(c, p) <= tolerance + 1e-9 and abs(r-radius) <= tolerance + 1e-9]
            if not pieces or not MultiLineString(pieces).buffer(tolerance + 1e-9).covers(edge):
                return False
        return True

    if not covered(curves, predicted) or not covered(predicted, curves):
        defects.append("arc or circle")

    def equivalent(a, b):
        return (dist(center(a), center(b)) <= tolerance + 1e-9
                and all(abs(x-y) <= tolerance + 1e-9 for x, y in zip(size(a), size(b)))
                and a.hausdorff_distance(b) <= tolerance + 1e-9)

    hits = match(ref.interiors, actual.interiors, equivalent)
    expected, found = len(ref.interiors), len(actual.interiors)
    if hits < expected:
        defects.append("missing or incorrect openings")
    if hits < found:
        defects.append("extra or incorrect openings")
    f1 = 2*hits/(expected+found) if expected+found else 1
    return {"pass": not defects, "defects": defects, "units": units, "origin_mm": origin,
            "size_error_mm": scale, "outer_error_mm": outer, "missing": expected-hits,
            "extra": found-hits, "precision": hits/found if found else float(not expected),
            "recall": hits/expected if expected else 1.0,
            "area_difference_mm2": ref.symmetric_difference(actual).area,
            "progress": 1.0 if not defects else 0.5*f1 + 0.4*(outer <= tolerance)}


def published_plate(reference, submission):
    """Plate-only comparison using relative coordinates and nominal square size."""
    ref = normalized(reference)
    try:
        actual = normalized(submission, require_mm=False)
    except (OSError, ezdxf.DXFError, ValueError):
        return False
    if any(abs(round(a, 2)-round(b, 2)) >= 0.05-1e-9 for a, b in zip(size(ref), size(actual))):
        return False
    for side in (2.2, 14):
        def candidates(part):
            return [r for r in part.interiors if all(abs(d-side) < 0.5 for d in size(r))]

        def close(a, b):
            return (dist(center(a), center(b)) < 0.05-1e-9 and
                    (side == 14 or abs(size(a)[0]-size(b)[0])/2 < 0.05-1e-9))

        a, b = candidates(ref), candidates(actual)
        if len(a) != len(b) or match(a, b, close) != len(a):
            return False
    return True
