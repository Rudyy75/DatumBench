"""Private DXF checks. Distances are in millimetres."""
from math import dist

import ezdxf
from shapely import MultiLineString, Polygon, hausdorff_distance
from shapely.affinity import translate

from prepare import contours


def features(path, relative=False, require_mm=False):
    curves = []
    part = contours(path, require_mm, curves)
    x, y = part.bounds[:2] if relative else (0, 0)
    # Every edge of a circular hole must come from the same supporting circle.
    segments = {}
    for index, (_, _, edge) in enumerate(curves):
        points = list(edge.coords)
        for a, b in zip(points, points[1:]):
            segments[min((a, b), (b, a))] = index
    holes, cutouts, used = [], [], set()
    for ring in part.interiors:
        points = list(ring.coords)
        indices = {segments.get(min((a, b), (b, a))) for a, b in zip(points, points[1:])}
        if None not in indices:
            c, radius, _ = curves[next(iter(indices))]
            if all(dist(c, curves[i][0]) < 1e-7 and abs(radius-curves[i][1]) < 1e-7 for i in indices):
                holes.append(((c[0]-x, c[1]-y), radius))
                used.update(indices)
                continue
        cutouts.append(translate(ring, -x, -y))
    arcs = [((u-x, v-y), r, translate(edge, -x, -y))
            for i, ((u, v), r, edge) in enumerate(curves) if i not in used]
    return translate(part, -x, -y), holes, cutouts, arcs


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


def metrics(expected, found, hits):
    return dict(missing=expected-hits, extra=found-hits,
                precision=hits/found if found else float(not expected),
                recall=hits/expected if expected else 1.0)


def grade(reference, submission, tolerance=0.05):
    ref, holes, cuts, curves = features(reference, True, True)
    try:
        actual, drilled, openings, predicted = features(submission)
        units = ezdxf.readfile(submission).units
    except (OSError, ezdxf.DXFError, ValueError) as error:
        label = "missing artifact" if isinstance(error, FileNotFoundError) else "invalid CAD"
        return {"pass": False, "defects": [label], "detail": str(error), "progress": 0.0}
    limit = tolerance + 1e-9
    defects = []
    origin = dist(actual.bounds[:2], (0, 0))
    scale = max(abs(x-y) for x, y in zip(size(actual), size(ref)))
    outer = actual.exterior.hausdorff_distance(ref.exterior)
    if units != 4:
        defects.append("units")
    if origin > limit:
        defects.append("origin")
    if scale > limit:
        defects.append("scale")
    def within(a, b):
        # Discrete Hausdorff alone misses edges that reconnect the same vertices.
        return (a.buffer(limit, quad_segs=64).covers(b)
                and b.buffer(limit, quad_segs=64).covers(a))

    profile_ok = outer <= limit and within(actual.exterior, ref.exterior)
    if not profile_ok:
        defects.append("outer profile")
        outer = float(hausdorff_distance(actual.exterior, ref.exterior, densify=0.25))

    def covered(edges, candidates):
        for c, r, edge in edges:
            pieces = [g for p, radius, g in candidates
                      if dist(c, p) <= limit and abs(r-radius) <= limit]
            if not pieces or not MultiLineString(pieces).buffer(limit).covers(edge):
                return False
        return True

    if not covered(curves, predicted) or not covered(predicted, curves):
        defects.append("arc")

    def equivalent(a, b):
        return (dist(center(a), center(b)) <= limit
                and all(abs(x-y) <= limit for x, y in zip(size(a), size(b)))
                and a.hausdorff_distance(b) <= limit and within(a, b))

    hole_hits = match(holes, drilled, lambda a, b: dist(a[0], b[0]) + abs(a[1]-b[1]) <= limit)
    cut_hits = match(cuts, openings, equivalent)
    hits = hole_hits + cut_hits
    expected, found = len(ref.interiors), len(actual.interiors)
    if hits < expected:
        defects.append("missing or incorrect openings")
    if hits < found:
        defects.append("extra or incorrect openings")
    errors = []
    for targets, guesses in [([c for c, r in holes], [c for c, r in drilled]),
                             (list(map(center, cuts)), list(map(center, openings)))]:
        if guesses:
            errors.extend(min(dist(a, b) for b in guesses) for a in targets)
    f1 = 2*hits/(expected+found) if expected+found else 1
    return {"pass": not defects, "defects": defects, "units": units, "origin_mm": origin,
            "size_error_mm": scale, "outer_error_mm": outer, **metrics(expected, found, hits),
            "holes": metrics(len(holes), len(drilled), hole_hits),
            "cutouts": metrics(len(cuts), len(openings), cut_hits),
            "max_displacement_mm": max(errors, default=None),
            "mean_displacement_mm": sum(errors)/len(errors) if errors else None,
            "area_difference_mm2": ref.symmetric_difference(actual).area,
            "progress": 1.0 if not defects else 0.5*f1 + 0.4*profile_ok}


def published_plate(reference, submission):
    """Plate-only comparison using relative coordinates and nominal square size."""
    ref, holes, cuts, _ = features(reference, True, True)
    try:
        actual, drilled, openings, _ = features(submission, True)
    except (OSError, ezdxf.DXFError, ValueError):
        return False
    limit = 0.05 - 1e-9
    if any(abs(round(a, 2)-round(b, 2)) >= limit for a, b in zip(size(ref), size(actual))):
        return False

    def squares(rings):
        return [center(r) for r in rings if all(abs(d-14) < 0.5 for d in size(r))]

    a, b = squares(cuts), squares(openings)
    return (len(holes) == len(drilled) == match(holes, drilled, lambda p, q:
            dist(p[0], q[0]) < limit and abs(p[1]-q[1]) < limit)
            and len(a) == len(b) == match(a, b, lambda p, q: dist(p, q) < limit))
