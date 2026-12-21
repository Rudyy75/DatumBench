"""Privileged feasibility check. Never expose this policy to a model."""
import ezdxf
from environment import Environment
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


def check_task(task):
    """Verify feasibility with the configured operations and limits."""
    env = Environment()
    try:
        public, _ = env.reset(task)
        actions = list(construction(env.reference))
        batch = public["batch"]
        if len(actions) > min(public["operations"], batch * public["turns"]):
            raise ValueError("Insufficient construction budget")
        for start in range(0, len(actions), batch):
            obs, reward, done, _, info = env.step(actions[start:start+batch])
            for result in obs["results"]:
                if not result["ok"]:
                    raise ValueError(result["error"])
        if not done or reward != 1:
            raise ValueError(f"Reference construction failed: {info}")
        return dict(policy="privileged", operations=len(actions), turns=len(env.history),
                    reward=reward, review="Manual drawing review required")
    finally:
        env.close()


if __name__ == "__main__":
    from pathlib import Path
    import sys
    print(check_task(Path(sys.argv[1])))
