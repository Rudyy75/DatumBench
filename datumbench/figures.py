"""Static figures for the ten reviewed panel trials, in absolute DXF coordinates."""
from io import BytesIO

import ezdxf
from ezdxf.path import make_path
from matplotlib.figure import Figure
from matplotlib.patches import Rectangle
from PIL import Image
from shapely import LineString

INK = "#142c40"
GREEN = "#00735b"
RED = "#c33042"
ORANGE = "#e08000"


def summary(folder, rows):
    fig = Figure(figsize=(10, 4.15))
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set(xlim=(0, 100), ylim=(0, 42))
    ax.axis("off")

    def label(x, y, text, size=11, color=INK):
        ax.text(x, y, text, va="center", fontsize=size, weight="bold", color=color)

    label(2, 38, "Strict reward", 14)
    label(44, 38, "Square centers within 0.05 mm", 14)
    by_task = {row["task"]: row for row in rows}
    for j, (variant, color) in enumerate([("edge", "#205a95"), ("hole", "#007361")]):
        label(16 + 12*j, 32, variant.title(), color=color)
        label(44 + 28*j, 32, variant.title(), color=color)
        for k, part in enumerate(sorted({name.split("/")[0] for name in by_task})):
            row = by_task[part + "/" + variant]
            y = 26 - 5.6*k
            if j == 0:
                label(2, y, part.title())
            passed = int(row["reward"])
            label(16 + 12*j, y, "Pass" if passed else "Fail", color=GREEN if passed else "#81515a")
            x = 44 + 28*j
            ax.barh(y, 17, height=1.8, left=x, color="#e8edf1")
            ax.barh(y, 17*int(row["hits"])/int(row["expected"]), height=1.8, left=x, color=color)
            label(x+18, y, row["hits"]+"/"+row["expected"], 10)
    fig.savefig(folder / "pairs.png", dpi=180)


def compare_models(path, hydrogen_rows, helium_rows):
    fig = Figure(figsize=(10, 4.3))
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set(xlim=(0, 100), ylim=(0, 44))
    ax.axis("off")

    def label(x, y, text, size=10.5, color=INK, align="left", weight="bold"):
        ax.text(x, y, text, va="center", ha=align, fontsize=size, weight=weight, color=color)

    hyd = {r["task"]: r for r in hydrogen_rows}
    hel = {r["task"]: r for r in helium_rows}
    designs = sorted({t.split("/")[0] for t in hyd})
    hyd_pass = sum(int(r["reward"]) for r in hydrogen_rows)
    hel_pass = sum(int(r["reward"]) for r in helium_rows)
    label(12.5, 40, "Hydrogen High", 13, "#205a95")
    label(12.5, 36.6, f"{hyd_pass}/10 strict passes", 9.5, "#596b79", weight="normal")
    label(60.5, 40, "Helium High", 13, "#007361")
    label(60.5, 36.6, f"{hel_pass}/10 strict passes", 9.5, "#596b79", weight="normal")
    for base, data in ((16, hyd), (64, hel)):
        for j, variant in enumerate(("edge", "hole")):
            x = base + 15 * j
            label(x + 4, 31.8, variant.title(), 10, "#596b79", align="center")
            for k, part in enumerate(designs):
                y = 26 - 5.2 * k
                if j == 0 and base == 16:
                    label(3, y, part.title())
                row = data[part + "/" + variant]
                ok = int(row["reward"])
                color = GREEN if ok else RED
                ax.add_patch(Rectangle(
                    (x - 3.5, y - 1.9), 15, 3.8, fc="#e8f3f0" if ok else "#fbecee", ec="none"
                ))
                label(x + 4, y + 0.55, "Pass" if ok else "Fail", 9.5, color, align="center")
                label(x + 4, y - 1.05, row["hits"] + "/" + row["expected"], 7.5, "#596b79", align="center", weight="normal")
    label(3, 1.8, "Fractions show scored square centers (zero for invalid parts). On Yoke / Hole, Hydrogen misplaced the squares. Helium misplaced both holes and squares.", 7.8, "#596b79", weight="normal")
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=180)


def comparison(folder, row, task, env):
    fig = Figure(figsize=(12, 8))
    drawing, render, overlay, detail = fig.subplots(2, 2).flat
    fig.subplots_adjust(top=.88, bottom=.07, left=.03, right=.97, wspace=.08, hspace=.23)
    trial = int(row["trial"])
    title = row["task"].replace("/", " / ").title()
    fig.text(.04, .95, f"{trial:02}    {title}", fontsize=18, color=INK, weight="bold")
    fig.text(.96, .95, f"Reward {row['reward']}      Centers {row['hits']}/{row['expected']}",
             ha="right", fontsize=14, color=INK)
    for ax, name in zip((drawing, render, overlay, detail),
                        ("Input drawing", "Submitted document", "Absolute overlay", "Detail in mm")):
        ax.set_title(name, loc="left", fontsize=11, color=INK, weight="bold")
        if ax is not detail:
            ax.axis("off")
    with Image.open(task / "public/drawing.png") as image:
        drawing.imshow(image)
    with Image.open(BytesIO(env.render())) as image:
        render.imshow(image)

    # Line direction, first polyline vertex and arc wrapping differ between DXFs.
    def paths(space):
        return [LineString([(v.x, v.y) for v in make_path(e).flattening(.01)]) for e in space]

    reference = paths(ezdxf.readfile(env.reference).modelspace())
    remaining = paths(env.space)
    missing, matching = [], []
    for curve in reference:
        for i, candidate in enumerate(remaining):
            if curve.hausdorff_distance(candidate) <= env.tolerance:
                matching.append(remaining.pop(i))
                break
        else:
            missing.append(curve)
    if bool(missing or remaining) != (row["reward"] == "0"):
        raise ValueError(f"Overlay disagrees with trial {trial}")
    for ax in (overlay, detail):
        ax.set_aspect("equal")
        for group, color, style, width in [(reference, "#9aa7b2", "-", 2),
                                           (matching, GREEN, "-", .9),
                                           (missing, ORANGE, "--", 1.6),
                                           (remaining, RED, "-", 1.1)]:
            for points in group:
                ax.plot(*points.xy, color=color, ls=style, lw=width)
    x, y = (missing or matching)[0].centroid.coords[0]
    detail.set(xlim=(x-33, x+33), ylim=(y-21, y+21))
    detail.tick_params(labelsize=8)
    detail.grid(alpha=.15)
    for x, text, color in [(.05, "Reference", "#596b79"), (.26, "Matching", GREEN),
                           (.47, "Missing (dashed)", ORANGE), (.74, "Extra / displaced", RED)]:
        fig.text(x, .015, text, color=color, weight="bold")
    fig.savefig(folder / f"{trial:02}.png", dpi=170)
