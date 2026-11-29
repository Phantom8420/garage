# DRAFT - engineering analysis, not validated for safety-critical use.
"""Parametric bracket-arm generator (CadQuery): design vector -> checked solid -> STEP/STL."""
from dataclasses import dataclass
from pathlib import Path

import cadquery as cq
import numpy as np
import trimesh

from . import HEADER

STL_TOL_MM = 0.05
STL_ANG_TOL_RAD = 0.2
# A fillet that exactly consumes the face it lands on has no valid boundary, so leave a thin land.
FILLET_LAND_MM = 0.05


class InvalidDesign(Exception):
    """A design vector that cannot become a usable part; `code` is stable, `detail` is for people."""

    def __init__(self, code, detail):
        super().__init__(f"{code}: {detail}")
        self.code, self.detail = code, detail


@dataclass(frozen=True)
class Part:
    solid: cq.Solid
    volume_mm3: float
    mass_g: float
    bbox_mm: tuple
    mesh: trimesh.Trimesh


def _check_bounds(p, spec):
    bounds = spec["parameters"]
    if p.keys() != bounds.keys():
        raise InvalidDesign("parameter_names", f"expected exactly {sorted(bounds)}")
    for name, b in bounds.items():
        v = p[name]
        if not np.isfinite(v) or not b["min"] <= v <= b["max"]:
            raise InvalidDesign("out_of_bounds", f"{name}={v} not in [{b['min']}, {b['max']}]")
        if b.get("integer") and v != int(v):
            raise InvalidDesign("not_integer", f"{name}={v}")


def _width(p, g, x):
    """Arm width at x, constant inside the pad."""
    return p["root_width"] * (1 + (p["tip_width_ratio"] - 1) * max(x, 0.0) / g["arm_length"])


def _rib_centres(p, w):
    """Rib centre y positions at local arm width w; outer ribs are flush with the arm edges."""
    n, half = p["rib_count"], (w - p["rib_thickness"]) / 2
    return np.zeros(1) if n == 1 else np.linspace(-half, half, n)


def _bays(p, w):
    """Clear (lo, hi) y intervals between ribs, or rib-to-edge intervals for a single rib."""
    c, t = _rib_centres(p, w), p["rib_thickness"] / 2
    if p["rib_count"] == 1:
        return [(-w / 2, -t), (t, w / 2)]
    return [(a + t, b - t) for a, b in zip(c[:-1], c[1:])]


def hole_layout(p, spec):
    """Lightening-hole centres (x, y)."""
    g, m = spec["fixed_geometry"], p["hole_count"]
    x0, x1 = g["hole_row_x"]
    xs = [(x0 + x1) / 2] if m == 1 else np.linspace(x0, x1, m)
    return [(float(x), float(lo + hi) / 2) for x in xs for lo, hi in _bays(p, _width(p, g, x))]


def check_geometry(p, spec):
    """Reject vectors that break a geometric or printability rule before any CAD is run."""
    _check_bounds(p, spec)
    g, pc, r = spec["fixed_geometry"], spec["print_constraints"], p["fillet_radius"]
    wall = pc["min_wall_mm"]
    if min(p["plate_thickness"], p["rib_thickness"]) < wall:
        raise InvalidDesign("wall_too_thin", f"below {wall} mm")
    if p["plate_thickness"] + p["rib_height"] + r + FILLET_LAND_MM > g["pad_thickness"]:
        raise InvalidDesign("ribs_above_pad", "plate + rib + fillet exceeds pad thickness")
    if p["root_width"] + 2 * (r + FILLET_LAND_MM) > g["pad_width"]:
        raise InvalidDesign("arm_wider_than_pad", "no room for the root fillet")
    tip = _width(p, g, g["arm_length"])
    washer = spec["load_cases"][0]["application_surface"]["select"]["outer_diameter"]
    if tip < washer + 2 * wall:
        raise InvalidDesign("tip_too_narrow", f"tip width {tip:.2f} mm cannot carry the washer")
    if p["rib_tip_ratio"] * p["rib_height"] < r + FILLET_LAND_MM:
        raise InvalidDesign("rib_tip_too_low", "rib end is lower than the flank fillet")
    gap = min(hi - lo for lo, hi in _bays(p, _width(p, g, g["rib_end_x"])))
    if gap < 2 * r + pc["min_gap_mm"]:
        raise InvalidDesign("rib_gap", f"{gap:.2f} mm clear at the rib end")
    if p["hole_count"]:
        x0, x1 = g["hole_row_x"]
        # A hole sits centred in its bay: a fillet on each rib flank (one flank only for a single
        # rib, but centring makes that side govern too) plus a wall must remain outside it.
        need = p["hole_diameter"] + 2 * (r + wall)
        bay = min(hi - lo for lo, hi in _bays(p, _width(p, g, x1)))
        if bay < need:
            raise InvalidDesign("hole_ligament", f"bay {bay:.2f} mm, need {need:.2f} mm")
        if p["hole_count"] > 1 and (x1 - x0) / (p["hole_count"] - 1) - p["hole_diameter"] < 2 * wall:
            raise InvalidDesign("hole_pitch", "holes in a row are too close")


def _build_solid(p, spec):
    g = spec["fixed_geometry"]
    L, tp, H, r = g["arm_length"], p["plate_thickness"], p["rib_height"], p["fillet_radius"]
    overlap = 2.0  # arm and ribs run this far into the pad so the union is unambiguous

    def w(x):
        return _width(p, g, x)

    def strip(x_a, x_b, centre, width, height):
        """Straight-sided strip between stations x_a and x_b."""
        a, b, ca, cb = width(x_a) / 2, width(x_b) / 2, centre(x_a), centre(x_b)
        return (cq.Workplane("XY")
                .polyline([(x_a, ca - a), (x_b, cb - b), (x_b, cb + b), (x_a, ca + a)])
                .close().extrude(height))

    body = (cq.Workplane("XY").box(g["pad_length"], g["pad_width"], g["pad_thickness"], centered=(False, True, False))
            .translate((-g["pad_length"], 0, 0)))
    for x_a, x_b in ((-overlap, 0), (0, L)):
        body = body.union(strip(x_a, x_b, lambda x: 0.0, w, tp))

    xe, he = g["rib_end_x"], H * p["rib_tip_ratio"]
    # 45 degree run-out at the rib end instead of a vertical step.
    profile = (cq.Workplane("XZ")
               .polyline([(-overlap, 0), (xe, 0), (xe, tp), (xe - he, tp + he), (0, tp + H), (-overlap, tp + H)])
               .close().extrude(g["pad_width"], both=True))
    for i in range(p["rib_count"]):
        for x_a, x_b in ((-overlap, 0), (0, xe)):
            rib = strip(x_a, x_b, lambda x: float(_rib_centres(p, w(x))[i]), lambda x: p["rib_thickness"], tp + H)
            body = body.union(rib.intersect(profile))
    body = body.clean()

    eps = 1e-3

    def concave(e):
        """Re-entrant edges: arm outline on the pad face, and rib flanks on the plate top."""
        bb, m = e.BoundingBox(), e.Center()
        if abs(bb.xmin) < eps and abs(bb.xmax) < eps:
            return abs(m.y) <= w(0) / 2 + eps and eps < m.z < g["pad_thickness"] - eps
        on_plate_top = abs(bb.zmin - tp) < eps and abs(bb.zmax - tp) < eps
        # arm side edges also lie on the plate top but are convex, and sit at the full half-width
        return on_plate_top and abs(bb.xmin) < eps and bb.xmax > xe / 2 and abs(m.y) < w(m.x) / 2 - eps

    body = body.newObject([e for e in body.edges().vals() if concave(e)]).fillet(r)

    def drill(body, points, diameter):
        return body.cut(cq.Workplane("XY").pushPoints(points).circle(diameter / 2).extrude(g["pad_thickness"]))

    if p["hole_count"]:
        body = drill(body, hole_layout(p, spec), p["hole_diameter"])
    body = drill(body, [(g["load_x"], 0)], g["load_hole_diameter"])
    half = g["pad_bolt_spacing"] / 2
    return drill(body, [(-g["pad_length"] / 2, s * half) for s in (-1, 1)], g["pad_bolt_diameter"])


def _to_mesh(solid):
    verts, tris = solid.tessellate(STL_TOL_MM, STL_ANG_TOL_RAD)
    mesh = trimesh.Trimesh([v.toTuple() for v in verts], tris, process=True)
    # OCC emits triangles with a repeated vertex at the poles of spherical fillet corners.
    f = mesh.faces
    mesh.update_faces((f[:, 0] != f[:, 1]) & (f[:, 1] != f[:, 2]) & (f[:, 2] != f[:, 0]))
    return mesh


def generate(p, spec):
    """Return a checked Part, or raise InvalidDesign."""
    check_geometry(p, spec)
    try:
        solids = _build_solid(p, spec).solids().vals()
    except Exception as exc:  # OCC raises several unrelated types for failed fillets and booleans
        raise InvalidDesign("cad_failure", f"{type(exc).__name__}: {exc}") from exc
    if len(solids) != 1:
        raise InvalidDesign("not_single_solid", f"{len(solids)} solids")
    solid = solids[0]
    if not solid.isValid() or solid.Volume() <= 0:
        raise InvalidDesign("invalid_solid", "OCC validity check failed")
    bb = solid.BoundingBox()
    bbox = (bb.xlen, bb.ylen, bb.zlen)
    if any(a > b for a, b in zip(bbox, spec["build_volume_mm"])):
        raise InvalidDesign("outside_build_volume", f"{bbox}")
    mesh = _to_mesh(solid)
    if not mesh.is_watertight or not mesh.is_winding_consistent or mesh.volume <= 0:
        raise InvalidDesign("not_watertight", "tessellation is open or inconsistently wound")
    vol = solid.Volume()
    return Part(solid, vol, vol * 1e-3 * spec["material"]["density_g_cm3"], bbox, mesh)


def export(part, stem):
    """Write <stem>.step and <stem>.stl, each carrying the DRAFT header; return both paths."""
    stem = Path(stem)
    stem.parent.mkdir(parents=True, exist_ok=True)
    step, stl = Path(f"{stem}.step"), Path(f"{stem}.stl")
    cq.exporters.export(cq.Workplane(part.solid), str(step))
    magic, rest = step.read_text(encoding="utf-8").split("\n", 1)
    step.write_text(f"{magic}\n/* {HEADER} */\n{rest}", encoding="utf-8")
    data = bytearray(trimesh.exchange.stl.export_stl(part.mesh))
    data[:80] = HEADER.encode().ljust(80)
    stl.write_bytes(data)
    return step, stl
