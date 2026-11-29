# DRAFT - engineering analysis, not validated for safety-critical use.
"""Linear isotropic elasticity on isoparametric 10-node tetrahedra, and the bracket evaluation."""
import time

import numpy as np
import scipy.sparse as sp
import scipy.sparse.linalg as spla
from scipy.spatial import cKDTree

from .generator import generate
from .mesher import mesh_bracket
from .tet10 import EDGES, GAUSS4, NODES10, MeshError, gradients

try:
    import pypardiso
except ImportError:  # documented fallback, about three times slower
    pypardiso = None

# Production settings; the mesh-sensitivity study in docs/verification.md justifies them.
MESH_H_MM = 4.0
MESH_SCALE = 1.0
# Averaging length near sharp edges, about two printed road widths (0.4 mm nozzle). ASSUMPTION, not measured.
AVERAGE_RADIUS_MM = 1.0
MAX_VOLUME_ERROR = 1e-3
ZONE_RADIUS_MM = 1.5


def lame(E, nu):
    return E * nu / ((1 + nu) * (1 - 2 * nu)), E / (2 * (1 + nu))


def stiffness(mesh, E, nu):
    lam, mu = lame(E, nu)
    g, det = gradients(mesh.points, mesh.tets, GAUSS4)
    G = np.einsum("eqai,eqbj,eq->eaibj", g, g, det / 24, optimize=True)
    trace = np.einsum("eakbk->eab", G)
    K = lam * G + mu * G.transpose(0, 1, 4, 3, 2)
    for i in range(3):
        K[:, :, i, :, i] += mu * trace
    dofs = (3 * mesh.tets[:, :, None] + np.arange(3)).reshape(len(mesh.tets), 30)
    n = 3 * len(mesh.points)
    rows = np.repeat(dofs, 30, axis=1).ravel()
    return sp.csr_matrix((K.reshape(-1), (rows, np.tile(dofs, 30).ravel())), shape=(n, n))


def _opposite(mesh, tris):
    """For each boundary facet, the corner node of its own tetrahedron that is not on the facet."""
    n = len(mesh.points)

    def key(corners):
        a, b, c = np.sort(corners, axis=1).T.astype(np.int64)
        return (a * n + b) * n + c

    faces = np.concatenate([key(np.delete(mesh.tets[:, :4], k, axis=1)) for k in range(4)])
    opposite = mesh.tets[:, :4].T.ravel()
    order = np.argsort(faces)
    return opposite[order[np.searchsorted(faces[order], key(tris[:, :3]))]]


def surface_integral(mesh, tris, fn):
    """Consistent nodal forces (n, 3) for traction fn(x, unit_normal) on facets, and the loaded area."""
    f, area = np.zeros_like(mesh.points), 0.0
    inside = mesh.points[_opposite(mesh, tris)]
    # 6-point rule, exact to degree 4
    a1, a2, w1, w2 = 0.445948490915965, 0.091576213509771, 0.223381589678011, 0.109951743655322
    for a, w in ((a1, w1), (a2, w2)):
        for L in ((a, a, 1 - 2 * a), (a, 1 - 2 * a, a), (1 - 2 * a, a, a)):
            l1, l2, l3 = L
            N = np.array([l1 * (2 * l1 - 1), l2 * (2 * l2 - 1), l3 * (2 * l3 - 1), 4 * l1 * l2, 4 * l2 * l3, 4 * l3 * l1])
            d1 = np.array([4 * l1 - 1, 0, 1 - 4 * l3, 4 * l2, -4 * l2, 4 * (l3 - l1)])
            d2 = np.array([0, 4 * l2 - 1, 1 - 4 * l3, 4 * l1, 4 * (l3 - l2), -4 * l1])
            X = mesh.points[tris]
            x = np.einsum("a,fai->fi", N, X)
            nrm = np.cross(np.einsum("a,fai->fi", d1, X), np.einsum("a,fai->fi", d2, X))
            mag = np.linalg.norm(nrm, axis=1)
            nrm /= mag[:, None]
            nrm[np.einsum("fi,fi->f", nrm, x - inside) < 0] *= -1  # point away from the solid
            area += (w * mag / 2).sum()
            t = np.broadcast_to(fn(x, nrm), x.shape)
            for k in range(6):
                np.add.at(f, tris[:, k], (N[k] * w * mag / 2)[:, None] * t)
    return f, area


def solve(K, f, fixed):
    """Displacement (n, 3) and reactions (n, 3) with zero displacement on `fixed` dof indices."""
    n = f.size
    free = np.setdiff1d(np.arange(n), fixed)
    A, b, u = K[free][:, free], f.ravel()[free], np.zeros(n)
    if pypardiso:
        solver = pypardiso.PyPardisoSolver(mtype=2)
        u[free] = solver.solve(sp.triu(A, format="csr"), b)
        solver.free_memory(everything=True)
    else:
        u[free] = spla.spsolve(A.tocsc(), b)
    residual = np.linalg.norm(A @ u[free] - b) / np.linalg.norm(b)
    if not residual < 1e-8:
        raise RuntimeError(f"linear solve failed, relative residual {residual:.2e}")
    reaction = np.zeros(n)  # constrained dofs only: summed over all dofs, K u - f equals -f for any u at all
    reaction[fixed] = (K @ u - f.ravel())[fixed]
    return u.reshape(-1, 3), reaction.reshape(-1, 3)


def stress_at(mesh, u, E, nu, xi):
    """Cauchy stress (ne, nq, 3, 3) at reference points xi, with determinants."""
    lam, mu = lame(E, nu)
    g, det = gradients(mesh.points, mesh.tets, xi)
    H = np.einsum("eqaj,eai->eqij", g, u[mesh.tets])
    eps = (H + H.transpose(0, 1, 3, 2)) / 2
    return 2 * mu * eps + lam * np.trace(eps, axis1=2, axis2=3)[..., None, None] * np.eye(3), det


def nodal_stress(mesh, u, E, nu):
    """Volume-weighted nodal average (n, 3, 3) of the element stress evaluated at the nodes."""
    s, det = stress_at(mesh, u, E, nu, NODES10)
    out, weight = np.zeros((len(mesh.points), 3, 3)), np.zeros(len(mesh.points))
    vol = det.mean(axis=1)
    for a in range(10):
        np.add.at(out, mesh.tets[:, a], s[:, a] * vol[:, None, None])
        np.add.at(weight, mesh.tets[:, a], vol)
    return out / weight[:, None, None]


def von_mises(s):
    dev = s - np.trace(s, axis1=-2, axis2=-1)[..., None, None] / 3 * np.eye(3)
    return np.sqrt(1.5 * np.einsum("...ij,...ij->...", dev, dev))


def ball_average(mesh, u, E, nu, centres, radius, half=False):
    """Stress tensor (m, 3, 3) averaged over the material within `radius` of each centre."""
    s, det = stress_at(mesh, u, E, nu, GAUSS4)
    x = positions(mesh, GAUSS4)
    x, s, w = x.reshape(-1, 3), s.reshape(-1, 3, 3), det.ravel() / 24
    if half:  # mirror about y = 0 so that balls reaching across the symmetry plane are complete
        flip = np.array([1, -1, 1])
        x, s, w = np.vstack([x, x * flip]), np.concatenate([s, s * np.outer(flip, flip)]), np.tile(w, 2)
    hits = cKDTree(x).query_ball_point(centres, radius)
    if min(map(len, hits), default=8) < 8:
        raise MeshError("mesh too coarse for the averaging radius")
    return np.array([np.average(s[i], axis=0, weights=w[i]) for i in hits])


def positions(mesh, xi):
    L = np.column_stack([1 - xi.sum(axis=1), xi])
    N = np.column_stack([L * (2 * L - 1)] + [4 * L[:, i] * L[:, j] for i, j in EDGES])
    return np.einsum("qa,eai->eqi", N, mesh.points[mesh.tets])


def hotspots(points, value, count=5, separation=5.0):
    """Largest values at mutually separated points."""
    out = []
    for i in np.argsort(value)[::-1]:
        if all(np.linalg.norm(points[i] - points[j]) >= separation for j in out):
            out.append(int(i))
            if len(out) == count:
                break
    return [{"x": points[i].round(3).tolist(), "von_mises_MPa": float(value[i])} for i in out]


def check_area(name, area, expected, tolerance=0.01):
    """Guard against a facet selection that is empty, partial or too large."""
    if not abs(area - expected) <= tolerance * expected:
        raise MeshError(f"{name} area is {area:.3f} mm2, expected {expected:.3f}")


def analyse(p, spec, h=MESH_H_MM, scale=MESH_SCALE, radius=AVERAGE_RADIUS_MM, fields=False, material=None, part=None,
            half=True):
    """Generate, mesh, solve and post-process one design. No verification gate: see garage.gate.evaluate."""
    m = material or spec["material"]
    E, nu = m["youngs_modulus_MPa"], m["poisson_ratio"]
    t0 = time.perf_counter()
    part = part or generate(p, spec)
    t1 = time.perf_counter()
    mesh, sharp = mesh_bracket(part, p, spec, h, scale, radius, half)
    volume_error = mesh.volume() / (part.volume_mm3 * (0.5 if half else 1.0)) - 1
    if abs(volume_error) > MAX_VOLUME_ERROR:
        raise MeshError(f"mesh volume differs from the CAD volume by {volume_error:.2%}")
    t2 = time.perf_counter()

    fixed_sel, case = spec["fixed_surfaces"][0]["select"], spec["load_cases"][0]
    sel = case["application_surface"]["select"]
    cx, cy = sel["center_xy"]
    tol = 1e-6
    clamp = mesh.facets(lambda x, y, z: (x < fixed_sel["x_range"][1])
                        & np.any([np.abs(z - zz) < tol for zz in fixed_sel["planes_z"]], axis=0))
    washer = mesh.facets(lambda x, y, z: (np.abs(z - sel["plane_z"]) < tol)
                         & (np.hypot(x - cx, y - cy) < sel["outer_diameter"] / 2))
    clamp_nodes = np.unique(clamp)
    fixed = (3 * clamp_nodes[:, None] + np.arange(3)).ravel()
    if half:
        cut = np.abs(mesh.points[mesh.tris[:, :3], 1]).max(axis=1) < tol
        # A closed skin has zero net normal, so the rest of it must balance the cut face.
        rest = surface_integral(mesh, mesh.tris[~cut], lambda x, n: n)[0].sum(axis=0)[1]
        check_area("symmetry plane", surface_integral(mesh, mesh.tris[cut], lambda x, n: n)[1], rest)
        plane = np.unique(mesh.tris[cut])
        fixed = np.union1d(fixed, 3 * plane + 1)
    F = case["magnitude_N"] * (0.5 if half else 1.0) * np.array(case["direction"])
    unit, area = surface_integral(mesh, washer, lambda x, n: np.ones(3))
    share, g = 0.5 if half else 1.0, spec["fixed_geometry"]
    face = np.ptp(fixed_sel["x_range"]) * g["pad_width"] - 2 * np.pi / 4 * g["pad_bolt_diameter"]**2
    check_area("clamp", surface_integral(mesh, clamp, lambda x, n: n)[1], share * face * len(fixed_sel["planes_z"]))
    check_area("washer", area, share * np.pi / 4 * (sel["outer_diameter"]**2 - sel["inner_diameter"]**2))
    f = unit * F / area
    K = stiffness(mesh, E, nu)
    u, reaction = solve(K, f, fixed)
    t3 = time.perf_counter()

    s = nodal_stress(mesh, u, E, nu)
    vm = von_mises(s)
    pts = mesh.points
    # Regular region: away from the clamp edge and from sharp re-entrant lines, where stress is unbounded.
    in_clamp = pts[:, 0] < fixed_sel["x_range"][1] + 2.0
    zone = (cKDTree(sharp).query(pts)[0] < radius * ZONE_RADIUS_MM / AVERAGE_RADIUS_MM) if len(sharp) else in_clamp & False
    regular = ~in_clamp & ~zone
    vm_regular = np.where(regular, vm, -np.inf)
    # Inside the zone the unbounded point value is replaced by averages over balls centred on its surface nodes.
    skin = np.unique(mesh.tris)
    centres = pts[skin[zone[skin]]]
    zone_avg = float(von_mises(ball_average(mesh, u, E, nu, centres, radius, half)).max()) if len(centres) else 0.0
    sigma = max(float(vm_regular.max()), zone_avg)
    if not (np.isfinite(zone_avg) and 0 < sigma < np.inf):
        raise RuntimeError("stress is not finite")
    washer_nodes = np.unique(washer)
    out = {
        "mass_g": part.mass_g,
        "max_von_mises_MPa": sigma,
        "max_regular_MPa": float(vm_regular.max()),
        "max_sharp_zone_averaged_MPa": zone_avg,
        "max_raw_anywhere_MPa": float(vm.max()),
        "max_raw_sharp_zone_MPa": float(vm[zone].max()) if zone.any() else 0.0,
        "max_raw_clamp_edge_MPa": float(vm[in_clamp].max()),
        "governed_by": "regular" if vm_regular.max() >= zone_avg else "sharp_zone",
        "safety_factor": m["yield_strength_MPa"] / sigma,
        "max_displacement_mm": float(np.linalg.norm(u, axis=1).max()),
        "load_point_displacement_mm": float(u[washer_nodes].mean(axis=0) @ np.array(case["direction"])),
        "displacement_over_arm_length": float(np.linalg.norm(u, axis=1).max()) / spec["fixed_geometry"]["arm_length"],
        "max_interlayer_tension_MPa": float(s[regular, 2, 2].max()),
        "reaction_error": float(np.linalg.norm(reaction.sum(axis=0) + F) / np.linalg.norm(F)),
        "washer_area_mm2": float(area) * (2 if half else 1),
        "hotspots": hotspots(pts[regular], vm[regular]),
        "tets": len(mesh.tets), "straightened_nodes": mesh.straightened, "dofs": int(3 * len(pts)),
        "volume_error": volume_error, "mesh_h_mm": h, "mesh_scale": scale,
        "seconds": {"cad": t1 - t0, "mesh": t2 - t1, "solve": t3 - t2, "post": time.perf_counter() - t3},
    }
    if fields:
        out["_fields"] = {"mesh": mesh, "u": u, "von_mises": vm, "regular": regular, "part": part}
    return out
