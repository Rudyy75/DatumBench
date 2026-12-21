"""Post-hoc square placement measurements for the three frozen ACP submissions."""
from itertools import permutations
from math import dist
from pathlib import Path

from matplotlib.figure import Figure
from matplotlib.lines import Line2D
from shapely.geometry import Polygon

from acp_pilot import ROOT, TASK, audit
from episode import events, read
from grade import center, features, size
from prepare import load_task


def grid(cuts):
    # Axis-aligned squares fill their envelopes. A rounded opening does not.
    squares = [r for r in cuts if Polygon(r).equals(r.envelope) and abs(size(r)[0]-size(r)[1]) < 1e-7]
    if len(squares) != 4:
        raise ValueError("Expected four square openings. Inspect this submission manually.")
    return squares


def measure(target, cuts):
    expected = sorted(grid(target), key=lambda r: (-center(r)[1], center(r)[0]))
    actual = min(permutations(grid(cuts)), key=lambda p: sum(
        dist(center(a), center(b)) for a, b in zip(expected, p)))
    rows = []
    for a, b in zip(expected, actual):
        x, y = center(b)
        u, v = center(a)
        rows.append((x, y, x-u, y-v, size(b)[0], dist((x, y), (u, v))))
    return rows


def overlay(ax, ref, part):
    a, b = ref.boundary, part.boundary
    for g, color, width in [(a, "#8796a5", 2.7), (b.intersection(a.buffer(.05)), "#008363", 1.5),
                            (a.difference(b.buffer(.05)), "#e4870a", 2),
                            (b.difference(a.buffer(.05)), "#c33251", 1.7)]:
        for edge in getattr(g, "geoms", [g]):
            if edge.geom_type in ("LineString", "LinearRing"):
                ax.plot(*edge.xy, color=color, lw=width)
    ax.set_aspect("equal")
    ax.set(xlim=(-2, 72), ylim=(-2, 51), xticks=range(0, 71, 10), yticks=range(0, 51, 10))
    ax.tick_params(labelsize=8, length=0, colors="#536579")
    ax.grid(color="#e3eaf0", lw=.5)
    ax.set_axisbelow(True)
    for spine in ax.spines.values():
        spine.set_color("#dce5ed")


def main():
    ref, _, target, _ = features(load_task(TASK)[1], relative=True)
    fig = Figure(figsize=(16, 8.2), dpi=150, facecolor="white")

    def label(x, y, text, n=11, color="#142e42", weight="normal"):
        fig.text(x, y, text, fontsize=n, va="top", color=color, weight=weight)

    label(.035, .965, "DATUMBENCH     /     FLUXPAD     /     HYDROGEN HIGH     /     ACP v2", 11, "#008363", "bold")
    label(.035, .91, "Square placement across three independent trials", 22, weight="bold")
    label(.035, .844, "Reference centers (mm)     X = 36 and 55     •     Y = 34 and 15     •     Pitch = 19 on both axes     •     No submission alignment", 12)
    sessions = set()
    for i in (1, 2, 3):
        run = ROOT / str(i)
        status, reward = audit(run)
        if status != "submitted":
            raise ValueError(status)
        result = read(run / "result.json")
        sessions.add(result["session"])
        ep = run / "episode"
        score = read(ep / "score.json")
        part, _, cuts, _ = features(ep / "submission.dxf")
        rows = measure(target, cuts)
        print("Trial", i, "x, y, dx, dy, side, center error (mm)", rows)
        print("Format errors", sum(e["response"]["format_error"] for e in events(ep) if "response" in e),
              "invalid operations", sum(not r["ok"] for e in events(ep) for r in e.get("results", [])))
        hit = all(r[-1] < .05 for r in rows)
        x = .035 + (i-1)*.322
        label(x, .765, f"Trial {i}    /    " + ("Centers match" if hit else "Centers displaced"),
              14, "#008363" if hit else "#b72745", "bold")
        overlay(fig.add_axes([x, .32, .288, .405]), ref, part)
        for j, (key, values) in enumerate([
                ("X centers  ·  left / right", [rows[0][0], rows[1][0]]),
                ("Y centers  ·  top / bottom", [rows[0][1], rows[2][1]]),
                ("Pitch  ·  horizontal / vertical", [rows[1][0]-rows[0][0], rows[0][1]-rows[2][1]])]):
            label(x, .274-j*.047, key, 10)
            label(x+.192, .274-j*.047, "  /  ".join(f"{v:.2f}" for v in values), 10, weight="bold")
        label(x, .125, f"Track A   {'Pass' if score['comparison'] else 'Fail'}      •      Strict reward   {reward:.1f}", 10, weight="bold")
    if len(sessions) != 3:
        raise ValueError("Session reuse")
    fig.legend([Line2D([0],[0],color=c,lw=3) for c in ["#8796a5","#008363","#e4870a","#c33251"]],
               ["Reference", "Within 0.05 mm", "Missing", "Extra"], ncol=4, loc="lower center",
               bbox_to_anchor=(.5,.011), frameon=False, fontsize=11)
    fig.savefig(ROOT / "comparison.png")


if __name__ == "__main__":
    main()
