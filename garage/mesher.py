# DRAFT - engineering analysis, not validated for safety-critical use.
"""Gmsh meshing of a CAD solid into 10-node tetrahedra, with refinement for the bracket arm."""
import os
import tempfile
from dataclasses import dataclass

import cadquery as cq
import gmsh
import numpy as np

from .generator import _rib_centres
from .tet10 import jacobians, straighten_invalid

# Re-entrant edges turning by more than this are sharp. Tessellated fillets turn by up to 22 degrees per
# facet pair, and the only true sharp edge in the family, the rib run-out, turns by 45.
SHARP_DEG = 35.0
# Elements per full circle. Coarser elements across the rib flank fillets invert when curved, and straightening
# them replaced the fillet arcs by chords, which added up to 0.6 % volume and 2.6 % stiffness.
CURVATURE = 12


@dataclass(frozen=True)
class TetMesh:
    points: np.ndarray  # (n, 3)
    tets: np.ndarray    # (ne, 10), Gmsh node order
    tris: np.ndarray    # (nf, 6) boundary facets, Gmsh node order
    straightened: int   # mid-edge nodes moved off the true surface because the curved element was invalid

    def volume(self):
        return float(jacobians(self.points, self.tets)[:, :4].sum() / 24)  # the four quadrature points

    def facets(self, predicate):
        """Boundary facets whose corner centroid (x, y, z) satisfies the predicate."""
        return self.tris[predicate(*self.points[self.tris[:, :3]].mean(axis=1).T)]


def _collect():
    tags, xyz, _ = gmsh.model.mesh.getNodes()
    index = np.full(int(tags.max()) + 1, -1)
    index[tags.astype(int)] = np.arange(len(tags))
    tets = index[gmsh.model.mesh.getElementsByType(11)[1].astype(int)].reshape(-1, 10)
    tris = index[gmsh.model.mesh.getElementsByType(9)[1].astype(int)].reshape(-1, 6)
    used = np.unique(tets)  # drop nodes of construction geometry that no tetrahedron uses
    renumber = np.full(len(tags), -1)
    renumber[used] = np.arange(len(used))
    return xyz.reshape(-1, 3)[used], renumber[tets], renumber[tris]


def mesh_solid(solid, h, imprint=None, fields=None):
    """Mesh a CadQuery solid. `imprint` adds surfaces to fragment into it; `fields` returns size-field tags."""
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "part.step")
        cq.exporters.export(cq.Workplane(solid), path)
        gmsh.initialize(interruptible=False)
        try:
            for name, value in {"General.Terminal": 0, "General.NumThreads": 1, "Mesh.MeshSizeMax": h,
                                "Mesh.MeshSizeExtendFromBoundary": 0, "Mesh.MeshSizeFromPoints": 0,
                                "Mesh.MeshSizeFromCurvature": CURVATURE, "Mesh.RandomSeed": 1}.items():
                gmsh.option.setNumber(name, value)
            occ = gmsh.model.occ
            vols = occ.importShapes(path)
            if imprint:
                vols = [e for e in occ.fragment(vols, imprint(occ))[0] if e[0] == 3]
            occ.synchronize()
            skin = set(gmsh.model.getBoundary(vols, oriented=False))
            loose = [e for e in gmsh.model.getEntities(2) if e not in skin]
            if loose:  # imprint pieces outside the part or spanning a hole
                occ.remove(loose, recursive=True)
                occ.synchronize()
            if fields:
                tag = gmsh.model.mesh.field.add("Min")
                gmsh.model.mesh.field.setNumbers(tag, "FieldsList", fields())
                gmsh.model.mesh.field.setAsBackgroundMesh(tag)
            gmsh.model.mesh.generate(3)
            gmsh.model.mesh.setOrder(2)
            points, tets, tris = _collect()
        finally:
            gmsh.finalize()
    points, straightened = straighten_invalid(points, tets)
    return TetMesh(points, tets, tris, straightened)


def sharp_concave_points(surface, spacing=0.4):
    """Points along sharp re-entrant edges of a fine surface tessellation (stress-singular lines)."""
    pick = ~surface.face_adjacency_convex & (surface.face_adjacency_angles > np.radians(SHARP_DEG))
    out = []
    for a, b in surface.vertices[surface.face_adjacency_edges[pick]]:
        n = max(2, int(np.ceil(np.linalg.norm(b - a) / spacing)) + 1)
        out.append(a + np.linspace(0, 1, n)[:, None] * (b - a))
    return np.vstack(out) if out else np.empty((0, 3))


def mesh_bracket(part, p, spec, h, scale=1.0, average_radius=1.0, half=True):
    """Mesh the bracket: size `h` in bulk; root fillets, holes and sharp edges refined, times `scale`.

    The part and its load are symmetric about y = 0; `half` meshes y >= 0 only.
    """
    g, r = spec["fixed_geometry"], p["fillet_radius"]
    fixed = spec["fixed_surfaces"][0]["select"]
    washer = spec["load_cases"][0]["application_surface"]["select"]
    sharp, solid = sharp_concave_points(part.mesh), part.solid
    if half:
        sharp = sharp[sharp[:, 1] >= 0]
        solid = solid.intersect(cq.Solid.makeBox(400, 200, 200, cq.Vector(-200, 0, -100)))

    def imprint(occ):
        def disk(d):
            return occ.addDisk(*washer["center_xy"], washer["plane_z"], d / 2, d / 2)

        ring = occ.cut([(2, disk(washer["outer_diameter"]))], [(2, disk(washer["inner_diameter"]))])[0]
        x0, x1 = fixed["x_range"]
        return ring + [(2, occ.addRectangle(x0, -g["pad_width"] / 2, z, x1 - x0, g["pad_width"]))
                       for z in fixed["planes_z"]]

    def fields():
        field, tags = gmsh.model.mesh.field, []

        def near(surfaces, size, reach):
            if not surfaces:
                return
            dist = field.add("Distance")
            field.setNumbers(dist, "SurfacesList", surfaces)
            field.setNumber(dist, "Sampling", 40)
            thr = field.add("Threshold")
            for k, v in {"InField": dist, "SizeMin": min(size * scale, h), "SizeMax": h,
                         "DistMin": size, "DistMax": reach}.items():
                field.setNumber(thr, k, v)
            tags.append(thr)

        root, holes = [], []
        for _, s in gmsh.model.getEntities(2):
            if gmsh.model.getType(2, s) == "Plane":
                continue
            x0, y0, _, x1, y1, _ = gmsh.model.getBoundingBox(2, s)
            if x0 > -0.1 and x1 < r + 0.1:
                root.append(s)
            elif x0 > 0 and max(x1 - x0, y1 - y0) < p["hole_diameter"] + 0.1 and x1 < g["load_x"] - 5:
                holes.append(s)
        near(root, max(r / 2, 0.5), 5.0)
        near(holes, max(p["hole_diameter"] / 4, 1.0), 4.0)
        def box(lo, hi, size, blend):
            tag = field.add("Box")
            values = [min(size * scale, h), h, blend, *np.column_stack([lo, hi]).ravel()]
            for k, v in zip(("VIn", "VOut", "Thickness", "XMin", "XMax", "YMin", "YMax", "ZMin", "ZMax"), values):
                field.setNumber(tag, k, v)
            tags.append(tag)

        rows = sharp[np.argsort(sharp[:, 1])]  # one box per rib end
        for edge in np.split(rows, np.flatnonzero(np.diff(rows[:, 1]) > 2.0) + 1) if len(rows) else []:
            box(edge.min(axis=0) - average_radius, edge.max(axis=0) + average_radius, 0.7 * average_radius, 3.0)
        # Where a root fillet meets a rib's side face at its top: the highest stress in every design studied.
        top = p["plate_thickness"] + p["rib_height"]
        for c in _rib_centres(p, p["root_width"]):
            for y in (c - p["rib_thickness"] / 2, c + p["rib_thickness"] / 2):
                box((0, y - 0.5, top - 0.5), (r, y + 0.5, top + 0.5), max(r / 5, 0.25), 3.0)
        rim = washer["outer_diameter"] / 2
        x, y = washer["center_xy"]
        box((x - rim, y - rim, -1), (x + rim, y + rim, 1), 1.5, 3.0)
        bulk = field.add("MathEval")
        field.setString(bulk, "F", str(h))
        return tags + [bulk]

    return mesh_solid(solid, h, imprint, fields), sharp
