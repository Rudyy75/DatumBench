"""Privileged feasibility check. Never expose this policy to a model."""
import ezdxf
from prepare import contours, primitives


def construction(reference):
    x, y = contours(reference).bounds[:2]

    def xy(p):
        return [p.x-x, p.y-y]

    for entity in primitives(ezdxf.readfile(reference)):
        a = entity.dxf
        if entity.dxftype() == "LINE":
            yield dict(action="line", start=xy(a.start), end=xy(a.end))
        else:
            if a.extrusion.z != 1:
                raise ValueError("Expected positive Z extrusion")
            action = dict(action=entity.dxftype().lower(), center=xy(a.center), radius=a.radius)
            if entity.dxftype() == "ARC":
                action.update(start_angle=a.start_angle, end_angle=a.end_angle)
            yield action
    yield dict(action="submit")
