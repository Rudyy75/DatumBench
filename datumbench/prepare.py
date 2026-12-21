"""Prepare evaluator-owned task files. Only public/drawing.png goes to the agent."""
import argparse
import json
import math
from hashlib import sha256
from pathlib import Path

import ezdxf
import pymupdf
from matplotlib.figure import Figure
from shapely import LineString, MultiLineString, Polygon, line_merge
from shapely.affinity import translate

OPERATIONS = "create inspect save line circle arc rectangle polyline move copy erase list get count render submit".split()
PROMPT = ("Reconstruct the main view as a full-scale XY part in millimetres. Include the "
          "external profile, holes and cutouts. Place the lower-left bounding box corner at "
          "(0,0), X right and Y up. Use the CAD operations and submit the DXF. Report uncertain "
          "dimensions. Every attempted operation counts. Batches continue after errors until "
          "submission or exhaustion. Only explicit submission counts. Unsaved changes are included.")


def load_task(folder):
    data = json.loads((folder / "task.json").read_text())
    public = data["public"]
    if (data["version"] != 1 or not data["id"] or data["drawing_units"] != "mm"
            or data["output_units"] != "mm" or data["origin"] != "bbox_min"
            or data["scope"] != "main_view_xy" or data["submission"] != "explicit_dxf"
            or public.keys() != {"turns", "operations", "batch", "allowed"}
            or any(type(public[k]) is not int or public[k] < 1 for k in ("turns", "operations", "batch"))
            or not isinstance(public["allowed"], list) or "submit" not in public["allowed"]
            or not set(public["allowed"]) <= set(OPERATIONS)):
        raise ValueError("Invalid task version, budget or operation set")
    tol = data["tolerance_mm"]
    if type(tol) not in (int, float) or not 0.01 <= tol <= 0.1:
        raise ValueError("Unsupported tolerance")
    png = folder / "public/drawing.png"
    ref = (folder / data["reference"]).resolve()
    if digest(ref) != data["reference_sha256"] or digest(png) != data["png_sha256"]:
        raise ValueError("Task hash mismatch")
    return dict(prompt=PROMPT, drawing=png.read_bytes(), **public), ref, tol


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def primitives(doc):
    for entity in doc.modelspace():
        kind = entity.dxftype()
        if kind in ("LINE", "ARC", "CIRCLE"):
            yield entity
        elif kind == "LWPOLYLINE" or (kind == "POLYLINE" and entity.is_2d_polyline):
            if len(entity) < 2 or entity.has_width or entity.dxf.get("thickness", 0):
                raise ValueError("Invalid or wide polyline")
            yield from entity.virtual_entities()
        else:
            raise ValueError(f"Unsupported {kind}")


def contours(path, require_mm=True, curves=None):
    doc = ezdxf.readfile(path)
    audit = doc.audit()
    if audit.errors or audit.fixes or (require_mm and doc.units != 4):
        raise ValueError("Expected clean millimetre DXF")
    edges = []
    for e in primitives(doc):
        if e.dxf.get("thickness", 0):
            raise ValueError("Expected zero thickness")
        if e.dxftype() == "LINE":
            points = [e.dxf.start, e.dxf.end]
        else:
            if not 0 < e.dxf.radius <= 100000:
                raise ValueError("Invalid radius")
            if e.dxftype() == "ARC" and not all(map(math.isfinite, (e.dxf.start_angle, e.dxf.end_angle))):
                raise ValueError("Invalid arc angle")
            points = list(e.flattening(0.0002))
        if any(abs(p.z) > 1e-8 or not all(map(math.isfinite, p)) for p in points):
            raise ValueError("Expected XY geometry")
        if len(points) < 2 or any(a == b for a, b in zip(points, points[1:])):
            raise ValueError("Degenerate edge")
        edges.append(LineString([(round(p.x, 8), round(p.y, 8)) for p in points]))
        if not edges[-1].length:
            raise ValueError("Collapsed edge")
        if curves is not None and e.dxftype() != "LINE":
            center = e.ocs().to_wcs(e.dxf.center)
            curves.append(((center.x, center.y), e.dxf.radius, edges[-1]))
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
    if crop is not None and (len(crop) != 4 or not all(map(math.isfinite, crop))):
        raise ValueError("Invalid crop")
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
                    drawing=str(drawing.resolve()), reference=str(reference.resolve()),
                    public=dict(turns=60, operations=300, batch=32, allowed=OPERATIONS),
                    tolerance_mm=0.05, drawing_units="mm", output_units="mm",
                    origin="bbox_min", scope="main_view_xy", submission="explicit_dxf",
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
