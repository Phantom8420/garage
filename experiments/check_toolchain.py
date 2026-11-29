# DRAFT - engineering analysis, not validated for safety-critical use.
"""Install check: CadQuery solid -> STEP -> Gmsh tetrahedra -> scikit-fem elasticity solve.

Proves the tools run together on this machine. It is NOT the FEA verification (that is Phase 2).
"""
import json
import platform
import sys
import tempfile
import time
from importlib.metadata import version
from pathlib import Path

import cadquery as cq
import gmsh
import numpy as np
import skfem
from skfem.models.elasticity import lame_parameters, linear_elasticity

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from garage import HEADER  # noqa: E402
from garage.spec import load_spec  # noqa: E402

OUT = Path(__file__).resolve().parents[1] / "results" / "phase1" / "toolchain.json"


def main():
    r = {"_header": HEADER, "python": platform.python_version(), "os": platform.platform(),
         "versions": {p: version(p) for p in ("cadquery", "cadquery-ocp", "gmsh", "scikit-fem", "meshio",
                                              "numpy", "scipy", "trimesh", "matplotlib", "pyyaml")}}
    with tempfile.TemporaryDirectory() as d:
        t = time.perf_counter()
        cq.exporters.export(cq.Workplane().box(50, 10, 5), f"{d}/b.step")
        r["cad_s"] = time.perf_counter() - t

        t = time.perf_counter()
        gmsh.initialize()
        gmsh.option.setNumber("General.Terminal", 0)
        gmsh.model.occ.importShapes(f"{d}/b.step")
        gmsh.model.occ.synchronize()
        gmsh.option.setNumber("Mesh.MeshSizeMax", 2.5)
        gmsh.model.mesh.generate(3)
        gmsh.write(f"{d}/b.msh")
        gmsh.finalize()
        mesh = skfem.MeshTet.load(f"{d}/b.msh")
        r["mesh_s"], r["tets"] = time.perf_counter() - t, int(mesh.nelements)

    t, mat = time.perf_counter(), load_spec()["material"]
    basis = skfem.Basis(mesh, skfem.ElementVector(skfem.ElementTetP2()))
    K = linear_elasticity(*lame_parameters(mat["youngs_modulus_MPa"], mat["poisson_ratio"])).assemble(basis)
    f = np.zeros(basis.N)
    tip = basis.get_dofs(lambda x: x[0] > 24.999)
    f[tip.all("u^3")] = -1.0 / len(tip.all("u^3"))
    u = skfem.solve(*skfem.condense(K, f, D=basis.get_dofs(lambda x: x[0] < -24.999)))
    r["solve_s"], r["dofs"], r["solution_finite"] = time.perf_counter() - t, int(basis.N), bool(np.isfinite(u).all())
    assert r["solution_finite"] and u.min() < 0
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(r, indent=2), encoding="utf-8")
    print(json.dumps(r, indent=2))


if __name__ == "__main__":
    main()
