"""Deterministic CAD transitions. Only observations cross the agent boundary."""
import io
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory

import ezdxf
from ezdxf.path import make_path
from matplotlib.figure import Figure

FIELDS = dict(line="start end", circle="center radius", arc="center radius start_angle end_angle",
              rectangle="lower upper", polyline="points", move="id delta", copy="id delta",
              erase="id", get="id")


def number(x):
    if type(x) not in (int, float) or not -100000 <= x <= 100000:
        raise ValueError("Expected finite number within ±100000")
    return x


def point(p):
    if not isinstance(p, list) or len(p) != 2:
        raise ValueError("Expected [x,y]")
    return tuple(map(number, p))


def add(space, op, a):
    if op == "line":
        start, end = point(a["start"]), point(a["end"])
        if start == end:
            raise ValueError("Zero length line")
        return space.add_line(start, end)
    if op in ("arc", "circle"):
        center, radius = point(a["center"]), number(a["radius"])
        if radius <= 0:
            raise ValueError("Expected positive radius")
        if op == "circle":
            return space.add_circle(center, radius)
        start, end = number(a["start_angle"]), number(a["end_angle"])
        if (end-start) % 360 == 0:
            raise ValueError("Use circle for full sweep")
        return space.add_arc(center, radius, start, end)
    if op == "rectangle":
        (x, y), (u, v) = point(a["lower"]), point(a["upper"])
        if not (x < u and y < v):
            raise ValueError("Expected lower-left and upper-right")
        points = [(x, y), (u, y), (u, v), (x, v)]
    else:
        raw = a["points"]
        if not isinstance(raw, list) or not 3 <= len(raw) <= 256:
            raise ValueError("Expected 3 to 256 vertices")
        points = list(map(point, raw))
        if len(set(points)) != len(points):
            raise ValueError("Omit repeated vertices")
    return space.add_lwpolyline(points, close=True)


def describe(key, e):
    attrs = e.dxf
    data = dict(id=key, type=e.dxftype())
    if e.dxftype() == "LWPOLYLINE":
        data["points"] = [list(p) for p in e.get_points("xy")]
    elif e.dxftype() == "LINE":
        data.update(start=list(attrs.start)[:2], end=list(attrs.end)[:2])
    else:
        data.update(center=list(attrs.center)[:2], radius=attrs.radius)
        if e.dxftype() == "ARC":
            data.update(start_angle=attrs.start_angle, end_angle=attrs.end_angle)
    return data


class Environment:
    workspace = None

    def close(self):
        if self.workspace:
            self.workspace.cleanup()
            self.workspace = None

    def reset(self, task, seed=0):
        from prepare import load_task
        public, reference, tolerance = load_task(task)
        obs = self.start(public)
        self.reference, self.tolerance = reference, tolerance
        return obs, {"seed": seed}

    def start(self, public):
        self.close()
        self.public = public
        self.reference = None
        self.workspace = TemporaryDirectory()
        self.path = Path(self.workspace.name) / "submission.dxf"
        self.turns = self.public["turns"]
        self.remaining = self.public["operations"]
        self.history = []
        self.done = False
        self.serial = 0
        self.new_document()
        return {**deepcopy(self.public), "parameters": FIELDS.copy(),
                "rules": "R2013 mm. Arcs counterclockwise in degrees. Polylines close automatically. "
                         "create clears the document. save does not submit."}

    def new_document(self):
        self.doc = ezdxf.new("R2013", units=4)
        self.space = self.doc.modelspace()
        self.entities = {}

    def render(self):
        fig = Figure(figsize=(12, 7.5), dpi=200)
        ax = fig.subplots()
        ax.set_aspect("equal")
        for entity in self.entities.values():
            pts = make_path(entity).flattening(0.01)
            ax.plot(*zip(*[(p.x, p.y) for p in pts]), color="black")
        buf = io.BytesIO()
        fig.savefig(buf, format="png")
        return buf.getvalue()

    def execute(self, a):
        if not isinstance(a, dict) or a.get("action") not in self.public["allowed"]:
            raise ValueError("Unsupported action")
        op = a["action"]
        fields = FIELDS.get(op, "").split()
        if a.keys() != {"action", *fields}:
            raise ValueError(f"Expected fields {fields}")
        if op == "create":
            self.new_document()
            return {}
        if op in ("save", "submit"):
            self.doc.saveas(self.path)
            self.done = op == "submit"
            return {"saved": True}
        if op in ("count", "inspect"):
            return dict(count=len(self.entities), units="mm", version="R2013")
        if op == "list":
            return dict(entities=[describe(k, e) for k, e in self.entities.items()])
        if op == "render":
            return dict(image=self.render())
        if "id" in a:
            key = a["id"]
            if not isinstance(key, str) or key not in self.entities:
                raise ValueError("Unknown entity id")
            entity = self.entities[key]
            if op == "get":
                return describe(key, entity)
            if op == "erase":
                self.space.delete_entity(entity)
                del self.entities[key]
                return {"id": key}
            dx, dy = point(a["delta"])
            if op == "move":
                entity.translate(dx, dy, 0)
                return describe(key, entity)
            entity = entity.copy()
            entity.translate(dx, dy, 0)
            self.space.add_entity(entity)
        else:
            entity = add(self.space, op, a)
        self.serial += 1
        key = f"E{self.serial}"
        self.entities[key] = entity
        return describe(key, entity)

    def step(self, action):
        if not self.workspace or self.done or not self.turns or not self.remaining:
            raise RuntimeError("Reset required")
        self.turns -= 1
        batch = action if isinstance(action, list) else [action]
        results = []
        if not batch or len(batch) > self.public["batch"]:
            self.remaining = max(0, self.remaining - max(1, len(batch)))
            results.append(dict(ok=False, error="Invalid batch size", operations_remaining=self.remaining))
        else:
            for a in batch:
                self.remaining -= 1
                try:
                    result = dict(ok=True, **self.execute(a))
                except ValueError as error:
                    result = dict(ok=False, error=str(error))
                results.append(dict(result, operations_remaining=self.remaining))
                if self.done or not self.remaining:
                    break
        self.history.append(deepcopy((action, results)))
        truncated = not self.done and (self.turns == 0 or self.remaining == 0)
        info = {}
        if self.done and self.reference is not None:
            from grade import grade
            info = grade(self.reference, self.path, self.tolerance)
        return dict(results=results, turns_remaining=self.turns), float(info.get("pass", False)), self.done, truncated, info
