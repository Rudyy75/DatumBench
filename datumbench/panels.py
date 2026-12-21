"""Five development pairs. All dimensions in mm. No model or transport dependency."""
from dataclasses import dataclass
from itertools import pairwise
from pathlib import Path

import ezdxf
from matplotlib import patheffects, rc_context
from matplotlib.figure import Figure
from matplotlib.patches import Arc, Circle

from prepare import prepare, primitives


@dataclass(frozen=True)
class Panel:
    title: str
    width: int
    height: int
    radius: int
    corners: dict  # corner -> (step or bevel, width, height)
    cuts: list  # edge, center station, mouth width, full depth, end type
    holes: tuple  # diameter, columns, lower and upper Y, omitted sites
    rows: list  # first X, Y, square size, consecutive pitches


PANELS = {
    "fork": Panel("Spindle guard", 224, 150, 7, {"TR": ("bevel", 27, 32)},
        [("T", 132, 36, 85, "U"), ("R", 48, 24, 14, "flat"), ("B", 55, 22, 16, "flat")],
        (6, [12, 82, 175, 211], 12, 138, {(211, 138)}),
        [(33.5, 117, 16, [28, 31, 76]), (26, 89.5, 14, [26.5, 25, 90, 25]),
         (39, 61, 16, [28, 27, 68, 26]), (31, 32.5, 14, [25, 27, 30, 29, 25, 24])]),
    "pendant": Panel("Pendant fascia", 246, 124, 9, {"BR": ("step", 62, 48)},
        [("R", 84, 28, 49, "U"), ("L", 53, 20, 16, "flat"), ("T", 98, 32, 16, "flat")],
        (5, [14, 66, 148, 172, 231], 11, 113, {(231, 11)}),
        [(30, 90.5, 18, [31, 32.5, 34, 30, 23]), (45.5, 60, 14, [25, 28, 30, 26, 29, 26]),
         (31, 32, 16, [29, 24, 25.5, 32, 24])]),
    "saddle": Panel("Cable saddle", 206, 166, 6,
        {"BL": ("bevel", 58, 67), "TR": ("step", 43, 44)},
        [("B", 110, 32, 76, "U"), ("R", 57, 30, 22, "flat"), ("T", 69, 26, 14, "flat")],
        (6.5, [13, 88, 144, 192], 13, 154, {(13, 13), (192, 154)}),
        [(34, 133, 14, [24, 23, 28, 25]), (26.5, 107, 16, [29, 30, 27, 31, 33]),
         (39, 82, 12, [22, 21, 55, 25]), (47.5, 56, 16, [26, 68, 24]), (67, 31, 14, [72, 28])]),
    "comb": Panel("Dual conduit guard", 232, 154, 8, {"BR": ("bevel", 44, 35)},
        [("L", 48, 26, 75, "U"), ("L", 108, 32, 55, "U"),
         ("B", 124, 28, 17, "flat"), ("R", 94, 34, 19, "flat")],
        (5.5, [11, 88, 166, 219], 11, 141, {(219, 11)}),
        [(73, 119.5, 16, [30, 25, 28, 31]), (84.5, 89, 14, [25, 26, 24, 28]),
         (28, 71, 12, [21, 23, 22, 26, 25, 26, 27]), (96, 44.5, 16, [30, 31, 25])]),
    "yoke": Panel("Harness yoke", 220, 160, 7, {"BL": ("step", 42, 38), "TR": ("bevel", 32, 29)},
        [("T", 77, 30, 67, "U"), ("B", 155, 34, 61, "U"), ("R", 92, 26, 36, "U"),
         ("L", 67, 16, 14, "flat")],
        (6, [12, 52, 114, 178, 207], 12, 148, {(12, 12), (207, 148)}),
        [(30.5, 127, 14, [20, 58, 26, 29, 24]), (35, 100, 16, [76, 27, 25]),
         (42, 76.5, 12, [23, 25, 24.5, 22, 25]), (30, 54, 14, [26, 23, 25, 20, 64]),
         (68.5, 31, 16, [27, 25, 69])]),
}


def panel_document(p):
    doc = ezdxf.new("R2013", units=4)
    m = doc.modelspace()
    w, h, r = p.width, p.height, p.radius
    # Join the trimmed horizontal and vertical edges at each corner.
    starts, ends = {}, {}
    for name, x, y, sx, sy, angle in [
            ("BL", 0, 0, 1, 1, 180), ("BR", w, 0, -1, 1, 270),
            ("TR", w, h, -1, -1, 0), ("TL", 0, h, 1, -1, 90)]:
        kind, a, b = p.corners.get(name, ("round", r, r))
        u, v = x+sx*a, y+sy*b
        if kind == "round":
            m.add_arc((u, v), r, angle, angle+90)
        elif kind == "step":
            m.add_line((u, y), (u, v))
            m.add_line((u, v), (x, v))
        else:
            m.add_line((u, y), (x, v))
        starts[name] = (u, y)
        ends[name] = (x, v)

    for edge, first, last, angle in [
            ("B", starts["BL"], starts["BR"], 0), ("T", starts["TL"], starts["TR"], 180),
            ("L", ends["BL"], ends["TL"], 270), ("R", ends["BR"], ends["TR"], 90)]:
        def xy(s, d):
            return {"B": (s, d), "T": (s, h-d), "L": (d, s), "R": (w-d, s)}[edge]
        for side, s, width, depth, kind in sorted(p.cuts):
            if side != edge:
                continue
            half = width/2
            d = depth-half if kind == "U" else depth
            a, b = s-half, s+half
            m.add_line(first, xy(a, 0))
            m.add_line(xy(a, 0), xy(a, d))
            if kind == "U":
                m.add_arc(xy(s, d), half, angle, angle+180)
            else:
                m.add_line(xy(a, d), xy(b, d))
            m.add_line(xy(b, d), xy(b, 0))
            first = xy(b, 0)
        m.add_line(first, last)
    dia, columns, low, high, omitted = p.holes
    for x in columns:
        for y in (low, high):
            if (x, y) not in omitted:
                m.add_circle((x, y), dia/2)
    for x, y, side, pitches in p.rows:
        for pitch in [0, *pitches]:
            x += pitch
            m.add_lwpolyline([(x+i*side/2, y+j*side/2)
                              for i, j in [(-1,-1), (1,-1), (1,1), (-1,1)]], close=True)
    # ezdxf discovers classes from a set. Keep the class order reproducible.
    doc.classes.add_required_classes(doc.dxfversion)
    doc.classes.classes.move_to_end(("LAYOUT", "AcDbLayout"))
    return doc


def reference(p, path):
    fixed = ezdxf.options.write_fixed_meta_data_for_testing
    try:
        ezdxf.options.write_fixed_meta_data_for_testing = True
        panel_document(p).saveas(path)
    finally:
        ezdxf.options.write_fixed_meta_data_for_testing = fixed


def sheet(p, dxf, path, hole):
    w, h = p.width, p.height
    ink, blue, axis = "#101C29", "#174763", "#598394"
    fig = Figure(figsize=(15.6, 9.6))
    left, bottom = w/2-154, h/2-140
    ax = fig.add_axes([0, 0, 1, 1], xlim=(left-22, left+446), ylim=(bottom, bottom+288))
    ax.axis("off")

    def line(a, b, color=blue, lw=.55, style="-"):
        ax.plot(*zip(a, b), color=color, lw=lw, ls=style)

    def text(x, y, value, size=9, align="center", vertical=False, bold=False, color=blue):
        ax.text(x, y, value, fontsize=size, rotation=90 if vertical else 0,
                weight="bold" if bold else "normal", color=color, va="center", ha=align,
                bbox=dict(fc="white", ec="none", pad=.5))

    def leader(tip, label, radius):
        ax.annotate(f"R{radius:g}", tip, label, fontsize=8.7, color=blue,
                    ha="center", va="center",
                    arrowprops=dict(arrowstyle="-|>", color=blue, lw=.75,
                                    shrinkA=1, shrinkB=0, mutation_scale=10))

    def dim(a, b, offset, start, end, vertical=False, shift=0):
        def xy(s, d):
            return (d, s) if vertical else (s, d)
        for pos, origin in [(a, start), (b, end)]:
            sign = 1 if offset > origin else -1
            line(xy(pos, origin+sign), xy(pos, offset+sign*1.6))
        arrow = ax.annotate("", xy(b, offset), xy(a, offset),
                    arrowprops=dict(arrowstyle="<|-|>", color=blue, lw=.65,
                                    shrinkA=0, shrinkB=0, mutation_scale=9))
        # Break witness lines at crossings while keeping the dimension continuous.
        arrow.arrow_patch.set_path_effects([patheffects.withStroke(linewidth=2.4, foreground="white")])
        text(*xy((a+b)/2+shift, offset+(-3 if vertical else 3)), f"{b-a:g}", vertical=vertical)

    def cross(x, y, r):
        for dx, dy in [(r, 0), (0, r)]:
            line((x-dx, y-dy), (x+dx, y+dy), axis, .46, (0, (6, 2, 1, 2)))

    for entity in primitives(ezdxf.readfile(dxf)):
        e = entity.dxf
        if entity.dxftype() == "LINE":
            line((e.start.x, e.start.y), (e.end.x, e.end.y), ink, 1.25)
        elif entity.dxftype() == "ARC":
            ax.add_patch(Arc((e.center.x, e.center.y), 2*e.radius, 2*e.radius,
                             theta1=e.start_angle, theta2=e.end_angle, color=ink, lw=1.25))
        else:
            ax.add_patch(Circle((e.center.x, e.center.y), e.radius, fill=False, color=ink, lw=1.25))
            cross(e.center.x, e.center.y, e.radius+2)
    # Each radius leader points radially to its own arc.
    for name, x, y, dx, dy in [("TL", 0, h, 1, -1), ("TR", w, h, -1, -1),
                               ("BL", 0, 0, 1, 1), ("BR", w, 0, -1, 1)]:
        if name not in p.corners:
            inset = p.radius*(1-2**-0.5)
            leader((x+dx*inset, y+dy*inset), (x-6*dx, y-6*dy), p.radius)
            continue
        kind, a, b = p.corners[name]
        u, v = x+dx*a, y+dy*b
        inset = -11
        if name == "BL":
            inset = -32 if kind == "bevel" else 9
        dim(min(x,u), max(x,u), y-dy*11, v if dx == 1 else y, y if dx == 1 else v)
        dim(min(y,v), max(y,v), x+dx*inset, u if dy == 1 else x, x if dy == 1 else u,
            True, shift=-5 if name == "TR" else 0)

    dia, cols, low, high, omitted = p.holes
    x0, y0, side, _ = p.rows[0]
    dim(cols[0] if hole else 0, x0, h+10, high+dia/2+2 if hole else h-p.radius,
        y0+side/2+2, shift=5 if not hole and (cols[0], low) in omitted else 0)
    dim(y0, high if hole else h, -15, x0-side/2-2, cols[0]-dia/2-2 if hole else p.radius, True)
    left_stations = [s for edge, s, *_ in p.cuts if edge == "L"]
    if "BL" in p.corners:
        left_stations.append(p.corners["BL"][2])
    for upper, lower in pairwise(p.rows):
        middle = (lower[1]+upper[1])/2
        shift = next((6 if s <= middle else -6 for s in left_stations if abs(s-middle)<5), 0)
        dim(lower[1], upper[1], -15, lower[0]-lower[2]/2-2, upper[0]-upper[2]/2-2, True, shift)
    for i, (x, y, size, pitches) in enumerate(p.rows, 1):
        text(-7, y, f"S{i}", 8, bold=True, color="#006e65")
        for step in [0, *pitches]:
            x += step
            cross(x, y, size/2+1.5)

    bl = p.corners.get("BL", ("", p.radius, p.radius))
    for a, b in pairwise([0, *cols]):
        # Dimension the omitted lower grid sites from the populated top row.
        top = (b, low) in omitted or (a, low) in omitted
        origin = high+dia/2+2 if top else low-dia/2-2
        start = origin if a else (h-p.radius if top else bl[2])
        dim(a, b, h+23 if top else -24, start, origin)


    def row_origin(y):
        return max(x for x in cols if (x, y) not in omitted)+dia/2+2
    br = p.corners.get("BR", ("", p.radius, 0))[1]
    tr = p.corners.get("TR", ("", p.radius, p.radius))
    dim(0, low, w+23, w-br, row_origin(low), True)
    dim(low, high, w+23, row_origin(low), row_origin(high), True)
    dim(0, w, h+47, h-p.radius, h-tr[2])
    dim(0, h, w+48, w-br, w-tr[1], True)

    previous = {}
    for i, (edge, s, width, depth, kind) in enumerate(p.cuts):
        a = previous.get(edge, 0)
        previous[edge] = s
        if edge in "TB":
            top = edge == "T"
            base = h if top else 0
            start = base if a else (h-p.radius if top else bl[2])
            dim(a, s, base+(35 if top else -37), start, base)

        else:
            right = edge == "R"
            base = w if right else 0
            start = base if a else (w-br if right else bl[1])
            dim(a, s, base+(35 if right else -34), start, base, True)

        def local(d, lateral=0):
            normal = base-d if edge in "TR" else base+d
            return (s+lateral, normal) if edge in "TB" else (normal, s+lateral)

        line(local(-2), local(depth+2), axis, .6, (0, (7, 2, 1, 2)))
        text(*local(6, -width/4), chr(65+i), bold=True)
        if kind == "U":
            r = width/2
            center = depth-r
            line(local(center, -3), local(center, 3), axis, .6)
            side = -1 if edge == "L" and not a else 1
            leader(local(center+.8*r, side*.6*r), local(center-9, -side*6.75), r)

    # The right-hand schedule gives successive intervals, never absolute coordinates.
    sx, sy = left+342, bottom+284
    for x in [left-18, sx, sx+100]:
        line((x, bottom+4), (x, sy))
    for y in (bottom+4, sy):
        line((left-18, y), (sx+100, y))
    def note(y, value, size=8.2, bold=False):
        text(sx+4, sy-y, value, size, "left", bold=bold, color=ink if bold else blue)
    def rule(y):
        line((sx, sy-y), (sx+100, sy-y))
    note(9, p.title.upper(), 12, True)
    note(18, "MAIN VIEW    /    mm    /    ALL CUTS THROUGH", 7.5)
    rule(24)
    note(32, "SQUARES    /    LEFTMOST CENTERS", 9, True)
    note(40, "First center shift vs prior row. + right, - left.", 7.7)
    note(47, "Successive X pitches, center to center, L to R.", 7.7)
    prev = x0
    for i, (x, y, size, pitches) in enumerate(p.rows):
        shift = f"{x-prev:+g}" if i else "datum"
        note(57+i*15, f"S{i+1}     {len(pitches)+1} × {size} SQ     /     {shift}", 8.5, True)
        note(64+i*15, "       " + "   ·   ".join(f"{gap:g}" for gap in pitches))
        prev = x
    note(132, "S1 datum = top left square center. Rows level.", 7.5)
    rule(140)
    note(148, "EDGE CUTS    /    LOCATE BY CENTER", 9, True)
    note(156, "Width × full depth from edge to deepest point.", 7.4)
    note(163, "U = semicircle, R = width/2. Flat = square end.", 7.4)
    for i, (edge, s, width, depth, kind) in enumerate(p.cuts):
        side = dict(T="TOP", B="BOTTOM", R="RIGHT", L="LEFT")[edge]
        note(172+i*8, f"{chr(65+i)}    {side}     {width} × {depth}    {kind.upper()}", 8.4, True)
    rule(203)
    note(211, "OUTER CORNERS    /    X × Y", 8.5, True)
    for i, (name, (kind, a, b)) in enumerate(p.corners.items()):
        note(220+i*8, f"{name}   {kind.upper()}   {a} × {b}")
    note(236, f"Other envelope corners tangent R{p.radius}.", 7.5)
    rule(243)
    note(252, f"{2*len(cols)-len(omitted)} × Ø{dia:g}    /    {len(cols)} COL × 2 ROW GRID", 9, True)
    skip = ["".join(["T" if y == high else "B", "L" if x == cols[0] else "R"])
            for x, y in sorted(omitted)]
    names = {"BL": "bottom left", "BR": "bottom right", "TR": "top right"}
    note(261, "Omit " + " and ".join(names[site] for site in skip) + ".", 8)
    note(269, "Do not scale. Square edges parallel to axes.", 7.6)
    note(276, "T top   B bottom   L left   R right", 7.7)
    with rc_context({"pdf.fonttype": 42}):
        fig.savefig(path, metadata={"CreationDate": None})


def generate(root):
    root.mkdir(parents=True, exist_ok=False)
    for key, panel in PANELS.items():
        folder = root / key
        private = folder / "private"
        private.mkdir(parents=True)
        dxf = private / "reference.dxf"
        reference(panel, dxf)
        for name in ("edge", "hole"):
            pdf = private / f"{name}.pdf"
            sheet(panel, dxf, pdf, name == "hole")
            prepare(pdf, dxf, folder / name)


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--dest", type=Path, default=Path("tasks/panels_marked"))
    generate(parser.parse_args().dest)
