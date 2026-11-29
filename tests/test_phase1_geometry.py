# DRAFT - engineering analysis, not validated for safety-critical use.
import copy
import itertools

import cadquery as cq
import numpy as np
import pytest
import trimesh
import yaml
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from garage import HEADER
from garage.generator import InvalidDesign, check_geometry, export, generate, hole_layout
from garage.spec import SPEC_PATH, load_spec, sample_params

SPEC = load_spec()
BASELINE = dict(
    plate_thickness=3.0, root_width=30.0, tip_width_ratio=0.7, rib_count=2, rib_height=6.0,
    rib_tip_ratio=0.4, rib_thickness=2.4, fillet_radius=1.5, hole_diameter=6.0, hole_count=3,
)
# Rejections that describe the design. Anything else would be a CAD-kernel failure in disguise.
GEOMETRIC_CODES = {
    "wall_too_thin", "ribs_above_pad", "arm_wider_than_pad", "tip_too_narrow", "rib_tip_too_low",
    "rib_gap", "hole_ligament", "hole_pitch",
}


def vectors():
    return st.fixed_dictionaries({
        n: st.integers(b["min"], b["max"]) if b.get("integer") else st.floats(b["min"], b["max"])
        for n, b in SPEC["parameters"].items()
    })


def assert_good(part, p):
    assert part.solid.isValid()
    assert part.mesh.is_watertight and part.mesh.is_winding_consistent
    assert part.mesh.body_count == 1
    assert part.mesh.volume == pytest.approx(part.volume_mm3, rel=0.005)
    assert all(a <= b for a, b in zip(part.bbox_mm, SPEC["build_volume_mm"]))
    assert part.bbox_mm == pytest.approx((140.0, 44.0, 12.0), abs=1e-6)
    # Through-holes set the genus: 2 bolts + load hole + lightening holes. V - E + F = 2 - 2g.
    holes = 3 + (len(hole_layout(p, SPEC)) if p["hole_count"] else 0)
    assert part.mesh.euler_number == 2 - 2 * holes


@settings(max_examples=150, deadline=None, derandomize=True, suppress_health_check=list(HealthCheck))
@given(vectors())
def test_every_in_bounds_vector_is_valid_or_rejected_with_a_geometric_reason(p):
    try:
        part = generate(p, SPEC)
    except InvalidDesign as e:
        assert e.code in GEOMETRIC_CODES and e.detail
    else:
        assert_good(part, p)


def test_bound_corners_and_fillet_tangencies_never_break_the_cad_kernel():
    """Exact equalities (rib end height == fillet radius, fillet top == pad edge) need explicit points."""
    tried = 0
    for tp, n, h, ratio, r in itertools.product((2.0, 4.0), (1, 2, 3), (2.0, 6.0, 8.0), (0.25, 1.0), (0.8, 2.0)):
        for ratio_ in (ratio, min(1.0, max(0.2, (r + 0.05) / h + 1e-9))):
            p = {**BASELINE, "plate_thickness": tp, "rib_count": n, "rib_height": h, "rib_tip_ratio": ratio_,
                 "fillet_radius": r, "root_width": 36.0, "tip_width_ratio": 1.0, "hole_count": 0}
            try:
                assert_good(generate(p, SPEC), p)
                tried += 1
            except InvalidDesign as e:
                assert e.code in GEOMETRIC_CODES, (e, p)
    assert tried > 30


@pytest.mark.parametrize("edit_spec,code", [
    (lambda s: s["print_constraints"].update(min_wall_mm=2.5), "wall_too_thin"),
    (lambda s: s["fixed_geometry"].update(pad_width=32.0), "arm_wider_than_pad"),
    (lambda s: s["load_cases"][0]["application_surface"]["select"].update(outer_diameter=20.0), "tip_too_narrow"),
    (lambda s: s["fixed_geometry"].update(hole_row_x=[20.0, 36.0]), "hole_pitch"),
])
def test_guards_that_only_fire_when_the_spec_changes(edit_spec, code):
    spec = copy.deepcopy(SPEC)
    edit_spec(spec)
    with pytest.raises(InvalidDesign) as e:
        check_geometry(BASELINE, spec)
    assert e.value.code == code


def test_random_sample_contains_enough_valid_parts():
    rng, ok = np.random.default_rng(7), 0
    for _ in range(100):
        p = sample_params(SPEC, rng)
        try:
            assert_good(generate(p, SPEC), p)
            ok += 1
        except InvalidDesign as e:
            assert e.code in GEOMETRIC_CODES
    assert ok >= 30


def test_root_and_rib_flank_edges_are_filleted():
    """No sharp re-entrant edge may remain at the pad face or along the ribs short of their run-out."""
    for n in (1, 2, 3):
        part = generate({**BASELINE, "rib_count": n, "hole_count": 0}, SPEC)
        radii = {round(f._geomAdaptor().Cylinder().Radius(), 6) for f in part.solid.Faces() if f.geomType() == "CYLINDER"}
        assert radii == {BASELINE["fillet_radius"], 2.75}  # fillets, plus the bolt and load holes
        mesh = part.mesh
        edges = mesh.vertices[mesh.face_adjacency_edges].mean(axis=1)
        near = (edges[:, 0] > -0.5) & (edges[:, 0] < 80) & (edges[:, 2] > 0.1)
        sharp = near & ~mesh.face_adjacency_convex & (mesh.face_adjacency_angles > np.radians(45))
        assert not sharp.any()


def test_parameters_move_the_mass_the_right_way():
    m = generate(BASELINE, SPEC).mass_g
    assert generate({**BASELINE, "plate_thickness": 3.5}, SPEC).mass_g > m
    assert generate({**BASELINE, "rib_height": 7.0}, SPEC).mass_g > m
    assert generate({**BASELINE, "hole_count": 5}, SPEC).mass_g < m
    assert generate({**BASELINE, "hole_count": 0}, SPEC).mass_g > m
    part = generate(BASELINE, SPEC)
    assert part.mass_g == pytest.approx(part.volume_mm3 * 1.24e-3)


@pytest.mark.parametrize("change,code", [
    ({"plate_thickness": 1.0}, "out_of_bounds"),
    ({"plate_thickness": float("nan")}, "out_of_bounds"),
    ({"rib_count": 2.5}, "not_integer"),
    ({"plate_thickness": 4.0, "rib_height": 8.0}, "ribs_above_pad"),
    ({"rib_tip_ratio": 0.2}, "rib_tip_too_low"),
    ({"rib_count": 3, "hole_diameter": 8.0}, "hole_ligament"),
    ({"rib_count": 3, "rib_thickness": 4.0, "root_width": 24.0, "tip_width_ratio": 0.6, "hole_count": 0,
      "fillet_radius": 2.0, "rib_height": 6.0}, "rib_gap"),
])
def test_rejection_reasons(change, code):
    with pytest.raises(InvalidDesign) as e:
        check_geometry({**BASELINE, **change}, SPEC)
    assert e.value.code == code


def test_unknown_or_missing_parameters_are_rejected():
    for bad in ({**BASELINE, "extra": 1}, {k: v for k, v in BASELINE.items() if k != "rib_count"}):
        with pytest.raises(InvalidDesign, match="parameter_names"):
            check_geometry(bad, SPEC)


def test_build_volume_is_enforced():
    small = copy.deepcopy(SPEC)
    small["build_volume_mm"] = [100.0, 100.0, 100.0]
    with pytest.raises(InvalidDesign, match="outside_build_volume"):
        generate(BASELINE, small)


def test_exports_reimport_and_carry_the_header(tmp_path):
    part = generate(BASELINE, SPEC)
    step, stl = export(part, tmp_path / "part")
    again = cq.importers.importStep(str(step))
    assert again.solids().size() == 1
    assert again.val().Volume() == pytest.approx(part.volume_mm3, rel=1e-6)
    mesh = trimesh.load(stl)
    assert mesh.is_watertight and mesh.volume == pytest.approx(part.mesh.volume, rel=1e-4)
    assert HEADER in step.read_text(encoding="utf-8")
    assert stl.read_bytes()[:80].decode().strip() == HEADER


def test_generation_is_deterministic():
    a, b = generate(BASELINE, SPEC), generate(BASELINE, SPEC)
    assert a.volume_mm3 == b.volume_mm3
    assert np.array_equal(a.mesh.vertices, b.mesh.vertices)


def test_sampling_is_seeded_and_in_bounds():
    one = [sample_params(SPEC, np.random.default_rng(3)) for _ in range(2)]
    assert one[0] == one[1]
    rng = np.random.default_rng(0)
    for _ in range(500):
        for n, v in sample_params(SPEC, rng).items():
            assert SPEC["parameters"][n]["min"] <= v <= SPEC["parameters"][n]["max"]


def test_spec_is_internally_consistent():
    g, m = SPEC["fixed_geometry"], SPEC["material"]
    sel = SPEC["load_cases"][0]["application_surface"]["select"]
    assert sel["center_xy"] == [g["load_x"], 0.0]
    assert sel["inner_diameter"] == g["load_hole_diameter"]
    fixed = SPEC["fixed_surfaces"][0]["select"]
    assert fixed["planes_z"] == [0.0, g["pad_thickness"]] and fixed["x_range"] == [-g["pad_length"], -5.0]
    assert SPEC["test_load"]["maximum_N"] == pytest.approx(SPEC["test_load"]["maximum_mass_kg"] * 9.80665, abs=1e-4)
    assert "ASSUMPTION" in m["status"] and m["source"]["url"] and m["anisotropy"]["flag"]


@pytest.mark.parametrize("mutate,message", [
    (lambda s: s.pop("material"), "missing fields"),
    (lambda s: s["load_cases"][0].update(magnitude_N=1000.0), "maximum test load"),
    (lambda s: s["load_cases"][0].update(direction=[0, 0, 2.0]), "unit vector"),
    (lambda s: s["parameters"]["rib_height"].update(min=9.0), "min must be below max"),
    (lambda s: [s["parameters"].pop(k) for k in list(s["parameters"])[:5]], "6 to 12"),
])
def test_bad_specs_are_refused(tmp_path, mutate, message):
    s = copy.deepcopy(SPEC)
    mutate(s)
    f = tmp_path / "bad.yaml"
    f.write_text(yaml.safe_dump(s), encoding="utf-8")
    with pytest.raises(ValueError, match=message):
        load_spec(f)


def test_every_text_file_carries_the_header():
    root = SPEC_PATH.parents[1]
    suffixes = {".py", ".yaml", ".md", ".toml", ".csv", ".json", ".step", ".ino", ".tex", ".bib"}
    skip = {".git", ".hypothesis", ".pytest_cache", "__pycache__"}
    files = [f for f in root.rglob("*") if f.is_file() and not skip & set(f.parts)
             and (f.suffix in suffixes or f.name in {"Makefile", ".gitignore"})]
    assert files
    missing = [str(f.relative_to(root)) for f in files if HEADER not in f.read_text(encoding="utf-8")[:400]]
    assert not missing
