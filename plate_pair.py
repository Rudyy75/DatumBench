"""Development switch panel. Only the first switch datum changes between sheets."""
from itertools import product
from pathlib import Path

import ezdxf
from matplotlib import rc_context
from matplotlib.figure import Figure
from matplotlib.patches import Arc, Circle

from prepare import prepare, primitives

DEFAULT = Path("tasks/switch_review")
HOLES = list(product((12, 51, 129, 168), (12, 100)))
ROWS = (29.5, 55, 80.5)
PITCH = 26.5
FIRST = 36.5
SIDE = 14


def reference(path):
    doc = ezdxf.new("R2013", units=4)
    space = doc.modelspace()
    for run in [
        [(6, 0), (98, 0), (98, 8), (122, 8), (122, 0), (174, 0)],
        [(174, 112), (104, 112), (104, 102), (70, 102), (70, 112), (6, 112)],
    ]:
        for a, b in zip(run, run[1:]):
            space.add_line(a, b)
    for x in (0, 180):
        space.add_line((x, 6), (x, 48))
        space.add_line((x, 64), (x, 106))
        start = 90 if x else -90
        space.add_arc((x, 56), 8, start, start+180)
    for i, corner in enumerate([(174, 106), (6, 106), (6, 6), (174, 6)]):
        space.add_arc(corner, 6, i*90, (i+1)*90)
    for center in HOLES:
        space.add_circle(center, 2.5)
    for y in ROWS:
        for i in range(5):
            x = FIRST + i*PITCH + (7.5 if y == ROWS[1] else 0)
            space.add_lwpolyline([(x+a*SIDE/2, y+b*SIDE/2) for a, b in
                                  [(-1,-1), (1,-1), (1,1), (-1,1)]], close=True)
    fixed = ezdxf.options.write_fixed_meta_data_for_testing
    try:
        ezdxf.options.write_fixed_meta_data_for_testing = True
        doc.saveas(path)
    finally:
        ezdxf.options.write_fixed_meta_data_for_testing = fixed


def sheet(path, dxf, hole_datum):
    fig = Figure(figsize=(11, 8.5))
    ax = fig.add_axes([0, 0, 1, 1], xlim=(-42, 222), ylim=(-48, 156), aspect="equal")
    ax.axis("off")
    ink, dim, axis = "#101C29", "#204963", "#598394"

    def line(a, b, color=dim, width=.52, style="-"):
        ax.plot(*zip(a, b), color=color, lw=width, ls=style)

    def text(x, y, label, vertical=False, size=10, color=dim):
        ax.text(x, y, label, rotation=90 if vertical else 0, fontsize=size,
                color=color, ha="center", va="center",
                bbox=dict(fc="white", ec="none", pad=.55))

    def dimension(a, b, offset, start, end, vertical=False, label=None):
        def xy(p, q):
            return (q, p) if vertical else (p, q)
        for pos, origin in [(a, start), (b, end)]:
            sign = 1 if offset > origin else -1
            line(xy(pos, origin+sign), xy(pos, offset+sign*1.5))
        ax.annotate("", xy(b, offset), xy(a, offset),
                    arrowprops=dict(arrowstyle="<|-|>", color=dim, lw=.6,
                                    shrinkA=0, shrinkB=0, mutation_scale=9))
        mid = (a+b)/2 - (12 if vertical and b-a == 88 else 0)
        text(*xy(mid, offset+(-2.6 if vertical else 2.6)),
             label or f"{b-a:g}", vertical)

    def cross(x, y, r):
        for dx, dy in [(r, 0), (0, r)]:
            line((x-dx, y-dy), (x+dx, y+dy), axis, .42, (0, (7, 2, 1, 2)))

    for entity in primitives(ezdxf.readfile(dxf)):
        e = entity.dxf
        if entity.dxftype() == "LINE":
            line((e.start.x, e.start.y), (e.end.x, e.end.y), ink, 1.35)
        elif entity.dxftype() == "ARC":
            ax.add_patch(Arc((e.center.x, e.center.y), 2*e.radius, 2*e.radius, theta1=e.start_angle,
                             theta2=e.end_angle, color=ink, lw=1.35))
        else:
            ax.add_patch(Circle((e.center.x, e.center.y), e.radius, fill=False, color=ink, lw=1.35))
            cross(*(e.center.x, e.center.y), 4)
    for y in ROWS:
        x = FIRST + (7.5 if y == ROWS[1] else 0)
        for i in range(5):
            cross(x+i*PITCH, y, 8.5)
    for x in (0, 180):
        cross(x, 56, 3)

    dimension(12 if hole_datum else 0, FIRST, 122, 104 if hole_datum else 106, 89)
    dimension(FIRST, 142.5, 122, 89, 89, label="4 × 26.5 = 106")
    dimension(80.5, 100 if hole_datum else 112, -12, 28, 8 if hole_datum else 6, True)
    dimension(29.5, 55, -12, 28, 35.5, True)
    dimension(55, 80.5, -12, 35.5, 28, True)
    dimension(142.5, 150, 68, 72, 63.5)
    dimension(0, 70, 134, 106, 112)
    dimension(70, 104, 134, 112, 112)
    dimension(0, 180, 146, 106, 106)
    dimension(102, 112, 110, 104, 104, True)
    dimension(0, 98, -20, 6, 0)
    dimension(98, 122, -20, 0, 0)
    dimension(0, 8, 92, 98, 98, True)
    for a, b in zip((0, 12, 51, 129), (12, 51, 129, 168)):
        dimension(a, b, -9, 8 if a else 6, 8)
    dimension(0, 12, 191, 174, 172, True)
    dimension(12, 100, 191, 172, 172, True)
    dimension(0, 56, 202, 174, 183, True, "2 × 56")
    dimension(0, 112, 214, 174, 174, True)
    for a, b in [(-3, 12), (167, 183)]:
        line((a, 56), (b, 56), axis, .45, (0, (8, 2, 1, 2)))

    for y in (-44, -28, 153):
        line((-39, y), (219, y))
    for x in (-39, 219):
        line((x, -44), (x, 153))
    for x in (18, 87, 180):
        line((x, -44), (x, -28))
    text(-10.5, -34, "SWITCH PANEL", size=13, color=ink)
    text(-10.5, -40, "MAIN VIEW   /   mm   /   DO NOT SCALE", size=7)
    text(52.5, -33, "15 × 14 SQ     /     8 × Ø5", color=ink)
    text(52.5, -39, "4 × 2 HOLE GRID   /   ALL THROUGH", size=8)
    text(133.5, -33, "5 SQ PER ROW   /   SAME X PITCH IN EACH ROW", size=8)
    text(133.5, -39, "TOP AND BOTTOM SQUARE COLUMNS ALIGNED", size=8)
    text(199.5, -33, "4 CORNERS R6", size=8)
    text(199.5, -39, "2 SEMICIRCLES R8", size=8)
    with rc_context({"pdf.fonttype": 42}):
        fig.savefig(path, metadata={"CreationDate": None})


def generate(root):
    root.mkdir(parents=True, exist_ok=False)
    source = root / "private"
    source.mkdir()
    dxf = source / "reference.dxf"
    reference(dxf)
    for name in ("edge", "hole"):
        pdf = source / f"{name}.pdf"
        sheet(pdf, dxf, name == "hole")
        prepare(pdf, dxf, root / name)


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--dest", type=Path, default=DEFAULT)
    generate(parser.parse_args().dest)

