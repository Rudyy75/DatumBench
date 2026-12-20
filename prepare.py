"""Prepare evaluator-owned task files. Only public/drawing.png goes to the agent."""
import argparse
import json
from hashlib import sha256
from pathlib import Path

import ezdxf
import pymupdf
from ezdxf.path import make_path
from matplotlib.figure import Figure
from shapely import LineString, MultiLineString, Polygon, line_merge
from shapely.affinity import translate


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def contours(path):
    doc = ezdxf.readfile(path)
    audit = doc.audit()
    if audit.errors or audit.fixes or doc.units != 4:
        raise ValueError("Expected clean millimetre DXF")
    edges = []
    for e in doc.modelspace():
        if e.dxftype() not in {"LINE", "ARC", "CIRCLE", "LWPOLYLINE", "POLYLINE"}:
            raise ValueError(f"Unsupported {e.dxftype()}")
        if e.dxftype() == "POLYLINE" and not e.is_2d_polyline:
            raise ValueError("Expected planar polyline")
        points = list(make_path(e).flattening(0.001))
        if any(abs(p.z) > 1e-8 for p in points):
            raise ValueError("Expected XY geometry")
        edges.append(LineString([(round(p.x, 8), round(p.y, 8)) for p in points]))
    merged = line_merge(MultiLineString(edges))
    rings = list(getattr(merged, "geoms", [merged]))
    if not rings or not all(r.is_ring for r in rings):
        raise ValueError("Open or intersecting contour")
    outer = max(rings, key=lambda r: Polygon(r).area)
    part = Polygon(outer, [r for r in rings if r is not outer])
    if not part.is_valid:
        raise ValueError("Expected one part with disjoint openings")
    return part


def prepare(drawing, reference, dest, page=1, crop=None):
    part = contours(reference)
    x, y = part.bounds[:2]
    normalized = translate(part, -x, -y)
    if drawing.suffix.lower() not in {".pdf", ".png", ".jpg", ".jpeg"}:
        raise ValueError("Expected PDF, PNG or JPEG")
    with pymupdf.open(drawing) as doc:
        if not 1 <= page <= len(doc):
            raise ValueError("Invalid page")
        view = doc[page - 1]
        clip = pymupdf.Rect(crop) if crop else view.rect
        if clip.is_empty or not view.rect.contains(clip):
            raise ValueError("Invalid crop in page points")
        pix = view.get_pixmap(dpi=300 if doc.is_pdf else None, clip=clip, alpha=False)
    dest.mkdir(parents=True, exist_ok=False)
    public = dest / "public"
    public.mkdir()
    private = dest / "private"
    private.mkdir()
    png = public / "drawing.png"
    pix.save(str(png))
    fig = Figure(figsize=(8, 6))
    ax = fig.subplots()
    ax.set_aspect("equal")
    for ring in [normalized.exterior, *normalized.interiors]:
        ax.plot(*ring.xy, color="black")
    fig.savefig(private / "preview.png")
    manifest = dict(id=dest.name, version=1, page=page, crop=crop, dpi=pix.xres,
                    drawing=str(drawing), reference=str(reference),
                    drawing_sha256=digest(drawing), reference_sha256=digest(reference),
                    png_sha256=digest(png), reference_offset_mm=[-x, -y],
                    review="Check view, dimensions and legibility before admission")
    (dest / "task.json").write_text(json.dumps(manifest, indent=2))
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    for name in ("drawing", "reference", "dest"):
        parser.add_argument("--" + name, required=True, type=Path)
    parser.add_argument("--page", type=int, default=1)
    parser.add_argument("--crop", type=float, nargs=4)
    print(prepare(**vars(parser.parse_args())))
