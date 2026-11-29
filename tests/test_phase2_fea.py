# DRAFT - engineering analysis, not validated for safety-critical use.
"""Phase 2: the FEA verification and the gate that depends on it, as part of the normal suite."""
import json

import cadquery as cq
import numpy as np
import pytest

from experiments.phase1_geometry import REFERENCE
from garage import fea, gate, mesher, tet10, verify
from garage.generator import InvalidDesign, generate
from garage.spec import load_spec, sample_params

SPEC = load_spec()


@pytest.fixture(scope="module")
def box():
    return mesher.mesh_solid(cq.Solid.makeBox(10, 8, 6), 3.0)


@pytest.fixture(scope="module")
def reference():
    return fea.analyse(REFERENCE, SPEC)


def assert_passed(cases):
    failed = [c for c in cases if not c["passed"]]
    assert not failed, failed


def test_patch():
    assert_passed(verify.patch_test())


def test_rigid_body_motion_is_force_free():
    assert_passed(verify.rigid_body())


def test_cantilever_matches_beam_theory():
    assert_passed(verify.cantilever_cases())


def test_thick_cylinder_matches_lame():
    assert_passed(verify.lame_cases()[1])


def test_displacements_match_scikit_fem():
    assert_passed(verify.cross_check())


def test_half_model_matches_full_model():
    assert_passed(verify.symmetry_cases(REFERENCE, SPEC))


def test_pypardiso_and_superlu_agree(box, monkeypatch):
    K = fea.stiffness(box, 2300.0, 0.35)
    f = np.zeros_like(box.points)
    f[box.points[:, 0] > 10 - 1e-6] = 1.0
    fixed = verify._dofs(box, box.points[:, 0] < 1e-6)
    u = fea.solve(K, f, fixed)[0]
    monkeypatch.setattr(fea, "pypardiso", None)
    np.testing.assert_allclose(fea.solve(K, f, fixed)[0], u, rtol=0, atol=1e-9 * np.abs(u).max())


def test_stress_scales_with_load_and_not_with_modulus(reference):
    doubled = load_spec()
    doubled["load_cases"][0]["magnitude_N"] *= 2
    assert fea.analyse(REFERENCE, doubled)["max_von_mises_MPa"] == pytest.approx(
        2 * reference["max_von_mises_MPa"], rel=1e-6)
    stiff = fea.analyse(REFERENCE, SPEC, material=dict(SPEC["material"], youngs_modulus_MPa=4600.0))
    assert stiff["max_von_mises_MPa"] == pytest.approx(reference["max_von_mises_MPa"], rel=1e-6)
    assert stiff["load_point_displacement_mm"] == pytest.approx(reference["load_point_displacement_mm"] / 2, rel=1e-6)


def test_safety_factor_is_yield_over_reported_stress(reference):
    assert reference["safety_factor"] == pytest.approx(
        SPEC["material"]["yield_strength_MPa"] / reference["max_von_mises_MPa"])
    assert reference["max_von_mises_MPa"] == max(reference["max_regular_MPa"], reference["max_sharp_zone_averaged_MPa"])


def test_analysis_is_deterministic(reference):
    again = fea.analyse(REFERENCE, SPEC)
    assert again["dofs"] == reference["dofs"]
    assert again["max_von_mises_MPa"] == pytest.approx(reference["max_von_mises_MPa"], rel=1e-9)


def test_load_bends_the_tip_towards_gravity(reference):
    assert reference["load_point_displacement_mm"] > 0
    assert reference["washer_area_mm2"] == pytest.approx(np.pi / 4 * (10**2 - 5.5**2), rel=1e-3)


def test_von_mises_of_known_states():
    uniaxial, shear, hydrostatic = np.zeros((3, 3)), np.zeros((3, 3)), 7.0 * np.eye(3)
    uniaxial[0, 0] = 5.0
    shear[0, 1] = shear[1, 0] = 5.0
    np.testing.assert_allclose(fea.von_mises(np.stack([uniaxial, shear, hydrostatic])), [5, 5 * np.sqrt(3), 0], atol=1e-12)


def test_ball_average_of_a_linear_field_is_its_centre_value(box):
    u = np.zeros_like(box.points)
    u[:, 0] = box.points[:, 0] ** 2 / 2 * 1e-3  # strain_xx = 1e-3 x
    s = fea.ball_average(box, u, 1000.0, 0.0, np.array([[5.0, 4.0, 3.0]]), 2.5)[0]
    assert s[0, 0] == pytest.approx(5.0, rel=0.02)


def test_ball_average_rejects_a_mesh_coarser_than_the_ball(box):
    with pytest.raises(tet10.MeshError):
        fea.ball_average(box, np.zeros_like(box.points), 1.0, 0.0, np.array([[5.0, 4.0, 3.0]]), 0.01)


def test_half_symmetry_ball_average_matches_a_full_ball():
    full = mesher.mesh_solid(cq.Solid.makeBox(12, 12, 6, cq.Vector(0, -6, 0)), 1.5)
    half = mesher.mesh_solid(cq.Solid.makeBox(12, 6, 6), 1.5)

    def field(m):  # symmetric in y, so shear xy is odd and must cancel over the full ball
        x, y, _ = m.points.T
        return np.column_stack([x * y**2, x**2 * y, 0 * x]) * 1e-3

    at = np.array([[6.0, 0.0, 3.0]])
    a = fea.ball_average(full, field(full), 1000.0, 0.3, at, 2.5)
    b = fea.ball_average(half, field(half), 1000.0, 0.3, at, 2.5, half=True)
    np.testing.assert_allclose(a, b, atol=0.05 * np.abs(a).max())


def test_pressure_on_a_closed_surface_is_self_equilibrated():
    ring = mesher.mesh_solid(cq.Workplane().circle(8).circle(5).extrude(4).val(), 2.0)
    f, _ = fea.surface_integral(ring, ring.tris, lambda x, n: n)
    assert np.linalg.norm(f.sum(axis=0)) < 1e-9
    # Divergence theorem: the flux of x through the skin is three times the volume.
    flux = fea.surface_integral(ring, ring.tris, lambda x, n: (x * n).sum(axis=1, keepdims=True))[0][:, 0].sum()
    assert flux == pytest.approx(3 * np.pi * (64 - 25) * 4, rel=1e-3)


def test_normals_on_a_concave_bore_all_point_to_the_axis():
    """Regression: the nearest element centroid gave one facet of exactly this mesh a reversed normal."""
    quarter = cq.Workplane().circle(20).circle(10).extrude(5).intersect(
        cq.Workplane().box(20, 20, 5, centered=False)).val()
    m = mesher.mesh_solid(quarter, 2.5)
    bore = m.tris[(np.abs(np.hypot(*m.points[:, :2].T)[m.tris[:, :3]] - 10) < 1e-3).all(axis=1)]
    f, _ = fea.surface_integral(m, bore, lambda x, n: n)
    np.testing.assert_allclose(f.sum(axis=0), [-50, -50, 0], atol=0.01)


def test_inverted_elements_are_straightened_or_rejected(box):
    bad = box.points.copy()
    bad[box.tets[0, 4]] += 20.0
    points, moved = tet10.straighten_invalid(bad, box.tets)
    assert moved > 0 and tet10.jacobians(points, box.tets).min() > 0
    flipped = box.tets[:, [1, 0, 2, 3, 4, 6, 5, 9, 8, 7]]
    with pytest.raises(tet10.MeshError):
        tet10.gradients(box.points, flipped, tet10.GAUSS4)


def test_rib_flank_fillets_keep_their_volume():
    """Regression: straightened elements used to turn this design's flank fillets into chords (+0.6 % volume)."""
    p = dict(plate_thickness=2.414, root_width=30.435, tip_width_ratio=0.634, rib_count=2, rib_height=2.366,
             rib_tip_ratio=0.97, rib_thickness=2.856, fillet_radius=1.964, hole_diameter=5.588, hole_count=5)
    part = generate(p, SPEC)
    for h, scale in ((4.0, 1.0), (3.0, 0.7)):
        mesh, _ = mesher.mesh_bracket(part, p, SPEC, h, scale)
        assert mesh.volume() == pytest.approx(part.volume_mm3 / 2, rel=1e-4)


def test_mesh_volume_of_a_box_is_exact(box):
    assert box.volume() == pytest.approx(480, rel=1e-12)


def test_analysis_rejects_a_mesh_that_is_not_the_part(monkeypatch):
    monkeypatch.setattr(mesher.TetMesh, "volume", lambda self: 1.0)
    with pytest.raises(tet10.MeshError, match="volume"):
        fea.analyse(REFERENCE, SPEC)


def test_only_the_rib_run_out_is_treated_as_sharp():
    """Anything else in the exclusion zone would average down a genuine peak."""
    rng, seen = np.random.default_rng(3), 0
    while seen < 15:
        p = sample_params(SPEC, rng)
        try:
            part = generate(p, SPEC)
        except InvalidDesign:
            continue
        sharp = mesher.sharp_concave_points(part.mesh)
        assert len(sharp) and np.allclose(sharp[:, 0], SPEC["fixed_geometry"]["rib_end_x"], atol=1e-6)
        assert np.allclose(sharp[:, 2], p["plate_thickness"], atol=1e-6)
        seen += 1


def test_raw_run_out_stress_exceeds_the_averaged_one(reference):
    assert reference["max_raw_sharp_zone_MPa"] > reference["max_sharp_zone_averaged_MPa"] > 0


def test_reaction_sees_a_wrong_solution(box):
    K = fea.stiffness(box, 2300.0, 0.35)
    f = np.zeros_like(box.points)
    f[box.points[:, 0] > 10 - 1e-6] = 1.0
    reaction = fea.solve(K, f, verify._dofs(box, box.points[:, 0] < 1e-6))[1]
    assert not reaction[box.points[:, 0] > 1e-6].any()
    np.testing.assert_allclose(reaction.sum(axis=0), -f.sum(axis=0), rtol=1e-9)


@pytest.mark.parametrize("name", ["washer", "clamp", "symmetry plane"])
def test_a_missing_boundary_selection_is_refused(name, monkeypatch):
    real = fea.surface_integral

    def drop(mesh, tris, fn):  # lose facets of one selection
        c = mesh.points[tris[:, :3]].mean(axis=1)
        if name == "washer" and (np.hypot(c[:, 0] - 100, c[:, 1]) < 5).all():
            tris = tris[1:]
        if name == "clamp" and (c[:, 0] < -5).all():
            tris = tris[c[:, 2] > 1]
        if name == "symmetry plane" and (np.abs(c[:, 1]) < 1e-6).all():
            tris = tris[::2]
        return real(mesh, tris, fn)

    monkeypatch.setattr(fea, "surface_integral", drop)
    with pytest.raises(tet10.MeshError, match=name):
        fea.analyse(REFERENCE, SPEC)


def test_a_clamp_reaching_past_the_pad_is_refused():
    wrong = load_spec()
    wrong["fixed_surfaces"][0]["select"]["x_range"] = [-30.0, 5.0]
    with pytest.raises(tet10.MeshError, match="clamp"):
        fea.analyse(REFERENCE, wrong)


# The gate.

def record(tmp_path, **changes):
    r = {"fingerprint": gate.fingerprint(), "cases": [{"name": "a", "passed": True}]} | changes
    path = tmp_path / "verification.json"
    path.write_text(json.dumps(r), encoding="utf-8")
    return path


def test_gate_accepts_a_current_passing_record(tmp_path):
    assert gate.require_verified(record(tmp_path)) == gate.fingerprint()


@pytest.mark.parametrize("changes", [
    {"fingerprint": "stale"},
    {"cases": []},
    {"cases": [{"name": "a", "passed": True}, {"name": "b", "passed": False}]},
])
def test_gate_rejects_bad_records(tmp_path, changes):
    with pytest.raises(gate.UnverifiedSolver):
        gate.require_verified(record(tmp_path, **changes))


def test_gate_rejects_a_missing_record(tmp_path):
    with pytest.raises(gate.UnverifiedSolver):
        gate.require_verified(tmp_path / "none.json")


def test_fingerprint_follows_source_and_versions(monkeypatch):
    before = gate.fingerprint()
    monkeypatch.setattr(gate, "installed", lambda name: "0.0")
    assert gate.fingerprint() != before
    monkeypatch.undo()
    monkeypatch.setattr(gate, "SOURCES", gate.SOURCES[:-1])
    assert gate.fingerprint() != before


def test_evaluate_runs_nothing_when_unverified(tmp_path, monkeypatch):
    def refuse(path=None):
        raise gate.UnverifiedSolver("test")

    monkeypatch.setattr(gate, "require_verified", refuse)
    monkeypatch.setattr(gate, "analyse", lambda *a, **k: pytest.fail("analysed without verification"))
    with pytest.raises(gate.UnverifiedSolver):
        gate.evaluate(REFERENCE, SPEC)


def test_committed_verification_record_is_current():
    """Fails whenever the solver changed without rerunning experiments/phase2_verification.py."""
    gate.require_verified()
