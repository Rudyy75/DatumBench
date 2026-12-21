"""Private development scoring. The frozen pilot continues to use grade.py."""
from itertools import combinations
from math import cos, dist, pi

import ezdxf
import numpy as np
from shapely import MultiLineString, Point, line_locate_point, line_merge, points
from shapely.errors import GEOSException

from environment import Environment as PilotEnvironment
from grade import center, features, match, metrics, size


def separated(part, holes, cuts):
    # Flattened circles can miss a tangent between sampled vertices.
    return (part.boundary.is_simple
            and all(dist(a, b) > r+s+1e-9 for (a, r), (b, s) in combinations(holes, 2))
            and all(Point(c).distance(edge) > r+1e-9
                    for c, r in holes for edge in [part.exterior, *cuts]))


def follows(a, b, limit):
    # Unwrap distance along the closed reference across its arbitrary start vertex.
    station = line_locate_point(a, points(b.coords))
    path = np.unwrap(station, period=a.length)
    if b.is_ccw != a.is_ccw:
        path = -path
    if abs(path[-1]-path[0]-a.length) > 1e-7:
        return False
    # Detect long return cuts even when the whole path stays inside the band.
    path = np.concatenate((path, path[1:]+a.length))
    return np.max(np.maximum.accumulate(path)-path) <= 2*limit


def within(a, b, limit):
    if a.equals(b):
        return True
    if a.hausdorff_distance(b) > limit:
        return False
    # Circumscribe round buffer joins so exact diagonal offsets survive discretization.
    radius = limit / cos(pi/1024)
    return (a.buffer(radius, quad_segs=256).covers(b)
            and b.buffer(radius, quad_segs=256).covers(a))


def arcs_match(expected, actual, limit):
    def covered(edges, candidates):
        for c, r, edge in edges:
            pieces = [g for p, s, g in candidates if dist(c, p) <= limit and abs(r-s) <= limit]
            if not pieces or not MultiLineString(pieces).buffer(limit/cos(pi/1024), quad_segs=256).covers(edge):
                return False
        return True

    def runs(edges):
        if not edges:
            return []
        merged = line_merge(MultiLineString([edge for _, _, edge in edges]))
        return list(getattr(merged, "geoms", [merged]))

    a, b = runs(expected), runs(actual)
    return (len(a) == len(b) == match(a, b, lambda p, q: within(p, q, limit))
            and covered(expected, actual) and covered(actual, expected))


def grade(reference, submission, tolerance=0.05):
    if not 0.01 <= tolerance <= 0.1:
        raise ValueError("Unsupported tolerance")
    ref, holes, cuts, curves = features(reference, True, True)
    if not separated(ref, holes, cuts):
        raise ValueError("Touching reference contours")
    try:
        part, drilled, openings, arcs = features(submission)
        units = ezdxf.readfile(submission).units
    except (OSError, ezdxf.DXFError, ValueError, ArithmeticError, GEOSException) as error:
        label = "missing artifact" if isinstance(error, FileNotFoundError) else "invalid CAD"
        return {"pass": False, "defects": [label], "detail": str(error), "progress": 0.0}
    if not separated(part, drilled, openings):
        return {"pass": False, "defects": ["touching contours"], "progress": 0.0}

    limit = tolerance + 1e-9
    origin = dist(part.bounds[:2], (0, 0))
    scale = max(abs(x-y) for x, y in zip(size(part), size(ref)))

    def contour(a, b):
        return a.equals(b) or (within(a, b, limit) and follows(a, b, limit))

    def equivalent(a, b):
        return (dist(center(a), center(b)) <= limit
                and all(abs(x-y) <= limit for x, y in zip(size(a), size(b)))
                and contour(a, b))

    profile = contour(ref.exterior, part.exterior)
    circles = match(holes, drilled, lambda a, b: dist(a[0], b[0])+abs(a[1]-b[1]) <= limit)
    cut_hits = match(cuts, openings, equivalent)
    hits = circles+cut_hits
    expected, found = len(ref.interiors), len(part.interiors)
    checks = {"units": units == 4, "origin": origin <= limit, "scale": scale <= limit,
              "outer profile": profile, "arc": arcs_match(curves, arcs, limit),
              "missing or incorrect openings": hits == expected,
              "extra or incorrect openings": hits == found}
    defects = [name for name, ok in checks.items() if not ok]
    f1 = 2*hits/(expected+found) if expected+found else 1
    errors = []
    for targets, guesses in [([c for c, r in holes], [c for c, r in drilled]),
                             (list(map(center, cuts)), list(map(center, openings)))]:
        if guesses:
            errors.extend(min(dist(a, b) for b in guesses) for a in targets)
    return {"pass": not defects, "defects": defects, "units": units, "origin_mm": origin,
            "size_error_mm": scale, "outer_error_mm": ref.exterior.hausdorff_distance(part.exterior),
            "holes": metrics(len(holes), len(drilled), circles),
            "cutouts": metrics(len(cuts), len(openings), cut_hits), **metrics(expected, found, hits),
            "max_displacement_mm": max(errors, default=None),
            "mean_displacement_mm": sum(errors)/len(errors) if errors else None,
            "area_difference_mm2": ref.symmetric_difference(part).area,
            "progress": 1.0 if not defects else float(0.5*f1 + 0.4*profile)}


class Environment(PilotEnvironment):
    def step(self, action):
        # Run the frozen transition without triggering the pilot scorer.
        reference = self.reference
        self.reference = None
        try:
            obs, reward, done, truncated, info = super().step(action)
        finally:
            self.reference = reference
        if done and reference is not None:
            info = grade(reference, self.path, self.tolerance)
            reward = float(info["pass"])
        return obs, reward, done, truncated, info
