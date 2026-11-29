# DRAFT - engineering analysis, not validated for safety-critical use.
"""Verification of the FEA against closed-form solutions and an independent code."""
import cadquery as cq
import numpy as np
import scipy.sparse.linalg as spla
import skfem
from skfem.models.elasticity import lame_parameters, linear_elasticity

from .fea import (GAUSS4, analyse, nodal_stress, positions, solve, stiffness, stress_at, surface_integral, von_mises)
from .mesher import mesh_solid

E, NU = 2300.0, 0.35  # same as the spec, so the cases exercise the Poisson ratio actually used
TOL_MM = 1e-6


def _case(name, computed, expected, tolerance, **extra):
    error = abs(computed - expected) / abs(expected) if expected else abs(computed)
    return {"name": name, "computed": float(computed), "expected": float(expected), "error": float(error),
            "tolerance": tolerance, "passed": bool(error <= tolerance), **extra}


def _dofs(mesh, mask, axes=(0, 1, 2)):
    nodes = np.flatnonzero(mask)
    return np.concatenate([3 * nodes + a for a in axes])


def patch_test():
    """A linear displacement on the boundary must give that field and its uniform stress exactly."""
    mesh = mesh_solid(cq.Solid.makeBox(10, 8, 6), 3.0)
    gradient = np.array([[1.0, 0.3, -0.2], [0.1, -0.5, 0.4], [0.2, 0.6, 0.8]]) * 1e-3
    exact = mesh.points @ gradient.T
    K = stiffness(mesh, E, NU)
    fixed = np.zeros(len(mesh.points), bool)
    fixed[np.unique(mesh.tris)] = True
    lift = np.where(fixed[:, None], exact, 0.0)
    u = lift + solve(K, -(K @ lift.ravel()).reshape(-1, 3), _dofs(mesh, fixed))[0]
    s = stress_at(mesh, u, E, NU, GAUSS4)[0]
    eps = (gradient + gradient.T) / 2
    lam, mu = E * NU / ((1 + NU) * (1 - 2 * NU)), E / (2 * (1 + NU))
    s_exact = 2 * mu * eps + lam * np.trace(eps) * np.eye(3)
    return [_case("patch_test_displacement", np.abs(u - exact).max() / np.abs(exact).max(), 0.0, 1e-9),
            _case("patch_test_stress", np.abs(s - s_exact).max() / np.abs(s_exact).max(), 0.0, 1e-9)]


def rigid_body():
    """Rigid translations and infinitesimal rotations must produce no force, on a curved mesh."""
    mesh = mesh_solid(cq.Workplane().circle(8).circle(5).extrude(4).val(), 3.0)
    K = stiffness(mesh, E, NU)
    x, worst = mesh.points, 0.0
    for a in range(3):
        axis = np.eye(3)[a]
        for u in (np.tile(axis, (len(x), 1)), np.cross(axis, x)):
            worst = max(worst, np.abs(K @ u.ravel()).max() / (np.abs(K).max() * np.abs(u).max()))
    return [_case("rigid_body_force", worst, 0.0, 1e-10)]


L, B, H, P = 100.0, 10.0, 5.0, 5.0


def cantilever(h=2.5, nu=NU):
    """End-loaded cantilever, L/h = 20, fully fixed at x = 0."""
    mesh = mesh_solid(cq.Solid.makeBox(L, B, H), h)
    unit, area = surface_integral(mesh, mesh.facets(lambda x, y, z: x > L - TOL_MM), lambda x, n: np.ones(3))
    f = unit * np.array([0, 0, P]) / area
    u, reaction = solve(stiffness(mesh, E, nu), f, _dofs(mesh, mesh.points[:, 0] < TOL_MM))
    inertia = B * H**3 / 12
    tip = np.abs(mesh.points[:, 0] - L) < TOL_MM
    s = nodal_stress(mesh, u, E, nu)
    # Bending stress on the tension and compression faces over the middle half, away from both ends.
    x, _, z = mesh.points.T
    mid = (x > 0.25 * L) & (x < 0.75 * L) & ((z < TOL_MM) | (z > H - TOL_MM))
    ratio = s[mid, 0, 0] / (P * (L - x[mid]) * (H / 2 - z[mid]) / inertia)
    return {"h_mm": h, "dofs": int(u.size), "deflection_mm": float(u[tip, 2].mean()),
            "euler_bernoulli_mm": P * L**3 / (3 * E * inertia),
            "stress_ratio_mean": float(ratio.mean()), "stress_ratio_worst": float(ratio[np.abs(ratio - 1).argmax()]),
            "max_stress_midspan_MPa": float(np.abs(s[mid, 0, 0]).max()),
            "reaction_error": float(np.linalg.norm(reaction.sum(axis=0) + [0, 0, P]) / P)}


def cantilever_cases(h=2.5):
    r = cantilever(h)
    # Without Poisson coupling the fixed end adds no restraint, so Timoshenko theory (kappa = 5/6, G = E/2) applies.
    free = cantilever(h / 2, nu=0.0)
    timoshenko = free["euler_bernoulli_mm"] + P * L / (5 / 6 * (E / 2) * B * H)
    return [_case("cantilever_deflection", r["deflection_mm"], r["euler_bernoulli_mm"], 0.01, h_mm=h, dofs=r["dofs"]),
            _case("cantilever_zero_poisson_vs_timoshenko", free["deflection_mm"], timoshenko, 0.001),
            _case("cantilever_bending_stress_mean_ratio", r["stress_ratio_mean"], 1.0, 0.01),
            _case("cantilever_bending_stress_worst_ratio", r["stress_ratio_worst"], 1.0, 0.03),
            _case("cantilever_reaction_balance", r["reaction_error"], 0.0, 1e-8)]


RI, RO, THICK, PRESSURE = 10.0, 20.0, 5.0, 1.0


def lame_cylinder(h):
    """Quarter of a thick cylinder under internal pressure in plane strain: curved boundary, stress gradient."""
    quarter = cq.Workplane().circle(RO).circle(RI).extrude(THICK).intersect(
        cq.Workplane().box(RO, RO, THICK, centered=False)).val()
    mesh = mesh_solid(quarter, h)
    x, y, z = mesh.points.T
    fixed = np.unique(np.concatenate([
        _dofs(mesh, x < TOL_MM, (0,)), _dofs(mesh, y < TOL_MM, (1,)),
        _dofs(mesh, (z < TOL_MM) | (z > THICK - TOL_MM), (2,))]))
    bore = mesh.tris[(np.abs(np.hypot(x, y)[mesh.tris[:, :3]] - RI) < 1e-3).all(axis=1)]
    f, area = surface_integral(mesh, bore, lambda x, n: -PRESSURE * n)
    u, _ = solve(stiffness(mesh, E, NU), f, fixed)

    A, C = PRESSURE * RI**2 / (RO**2 - RI**2), PRESSURE * RI**2 * RO**2 / (RO**2 - RI**2)

    def exact(points):
        rr = np.hypot(points[..., 0], points[..., 1])
        c, s = points[..., 0] / rr, points[..., 1] / rr
        sr, st = A - C / rr**2, A + C / rr**2
        out = np.zeros(points.shape + (3,))
        out[..., 0, 0], out[..., 1, 1] = sr * c**2 + st * s**2, sr * s**2 + st * c**2
        out[..., 0, 1] = out[..., 1, 0] = (sr - st) * c * s
        out[..., 2, 2] = 2 * NU * A
        return out

    s, det = stress_at(mesh, u, E, NU, GAUSS4)
    ref = exact(positions(mesh, GAUSS4))
    l2 = np.sqrt((((s - ref) ** 2).sum(axis=(2, 3)) * det).sum() / ((ref**2).sum(axis=(2, 3)) * det).sum())
    rr = np.hypot(x, y)
    on_bore = np.abs(rr - RI) < 1e-3
    vm_exact = von_mises(exact(mesh.points[on_bore]))[0]
    vm = von_mises(nodal_stress(mesh, u, E, NU))[on_bore]
    ur = (u[on_bore, 0] * x[on_bore] + u[on_bore, 1] * y[on_bore]) / rr[on_bore]
    ur_exact = (1 + NU) / E * (A * (1 - 2 * NU) * RI + C / RI)
    return {"h_mm": h, "dofs": int(u.size), "bore_area_error": float(area / (np.pi / 2 * RI * THICK) - 1),
            "stress_l2_error": float(l2), "bore_displacement": float(ur.mean()), "bore_displacement_exact": ur_exact,
            "bore_von_mises_max": float(vm.max()), "bore_von_mises_mean": float(vm.mean()),
            "bore_von_mises_exact": float(vm_exact)}


def lame_cases(sizes=(5.0, 2.5, 1.8, 1.25, 0.9, 0.65)):
    runs = [lame_cylinder(h) for h in sizes]
    fine = runs[-1]
    errors = [r["stress_l2_error"] for r in runs]
    # The coarse meshes have one or two elements through the ring and are pre-asymptotic; fit the last three.
    rate = float(np.polyfit(np.log(sizes[-3:]), np.log(errors[-3:]), 1)[0])
    rate_all = float(np.polyfit(np.log(sizes), np.log(errors), 1)[0])
    return runs, [
        _case("lame_bore_area", 1 + fine["bore_area_error"], 1.0, 1e-4),
        _case("lame_bore_displacement", fine["bore_displacement"], fine["bore_displacement_exact"], 1e-3),
        _case("lame_bore_von_mises_max", fine["bore_von_mises_max"], fine["bore_von_mises_exact"], 0.02),
        _case("lame_stress_l2_error", fine["stress_l2_error"], 0.0, 0.01),
        {"name": "lame_stress_convergence_rate", "computed": rate, "expected": 2.0, "error": max(0.0, 2.0 - rate),
         "tolerance": 0.3, "passed": rate >= 1.7, "rate_over_all_sizes": rate_all}]


def cross_check():
    """Same straight-sided quadratic mesh in scikit-fem: an independent assembly must agree."""
    mesh = mesh_solid(cq.Solid.makeBox(30, 10, 5), 5.0)
    f = np.zeros_like(mesh.points)
    tip = mesh.points[:, 0] > 30 - TOL_MM
    f[tip] = np.array([0.1, -0.2, 1.0]) / tip.sum()
    u, _ = solve(stiffness(mesh, E, NU), f, _dofs(mesh, mesh.points[:, 0] < TOL_MM))
    corners, compact = np.unique(mesh.tets[:, :4], return_inverse=True)
    basis = skfem.Basis(skfem.MeshTet(mesh.points[corners].T, compact.reshape(-1, 4).T),
                        skfem.ElementVector(skfem.ElementTetP2()), intorder=2)
    K = linear_elasticity(*lame_parameters(E, NU)).assemble(basis)

    def key(x):
        return [tuple(v) for v in np.round(x, 6) + 0.0]

    ours = {k: i for i, k in enumerate(key(mesh.points))}
    order = np.array([ours[k] for k in key(basis.doflocs.T)])  # our node for each scikit-fem dof
    axis = np.zeros(basis.N, int)
    for a in range(3):
        axis[basis.nodal_dofs[a]] = a
        axis[basis.edge_dofs[a]] = a
    b = f[order, axis]
    free = np.flatnonzero(mesh.points[order, 0] >= TOL_MM)
    v = np.zeros(basis.N)
    v[free] = spla.spsolve(K.tocsr()[free][:, free].tocsc(), b[free])
    return [_case("scikit_fem_displacement", np.abs(v - u[order, axis]).max() / np.abs(u).max(), 0.0, 1e-8)]


def symmetry_cases(p, spec):
    """Half model against full model of the reference design."""
    half, full = analyse(p, spec), analyse(p, spec, half=False)
    return [_case("half_vs_full_displacement", half["load_point_displacement_mm"],
                  full["load_point_displacement_mm"], 0.005),
            _case("half_vs_full_max_stress", half["max_von_mises_MPa"], full["max_von_mises_MPa"], 0.03),
            _case("bracket_mesh_volume", 1 + half["volume_error"], 1.0, 1e-4),
            _case("bracket_reaction_balance", half["reaction_error"], 0.0, 1e-6)]


def run_all(reference, spec):
    runs, lame = lame_cases()
    cases = patch_test() + rigid_body() + cantilever_cases() + lame + cross_check() + symmetry_cases(reference, spec)
    return cases, runs
