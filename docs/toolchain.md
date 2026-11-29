<!-- DRAFT - engineering analysis, not validated for safety-critical use. -->
# Toolchain on Windows

Checked by installing binary wheels into a clean virtual environment and running
`experiments/check_toolchain.py` (output: `results/phase1/toolchain.json`).

| Role | Choice | Outcome on Windows 11, Python 3.14 |
|---|---|---|
| CAD | CadQuery (OpenCASCADE) | Installs from PyPI wheels, runs; STEP and STL both native |
| CAD alternative | OpenSCAD | Not installed, not tested. It has no STEP export, which is a required output |
| Meshing | Gmsh | Installs, runs |
| FEA | Own 10-node tetrahedral kernel (`garage/tet10.py`, `garage/fea.py`) | Runs; verified in `docs/verification.md` |
| FEA cross-check | scikit-fem | Installs, runs; used only to check displacements. P2 elasticity assembly was too slow for the loop: 19 s at the default rule and 6.7 s at second order for 8640 tetrahedra (one informal timing) |
| FEA alternative | FEniCSx (`fenics-dolfinx`) | pip found no matching wheel |
| FEA alternative | CalculiX | Not installed, not tested |
| Sparse Cholesky | scikit-sparse | pip found no matching wheel |
| Direct solver | pypardiso (Intel MKL) | Installs, runs: 3.0 s against 9.5 s for SciPy SuperLU on 42525 unknowns (one informal timing). SuperLU is the automatic fallback and a test checks that they agree |
| Optimisers | cma, scikit-optimize, botorch, SALib | pip dry run resolves together; not installed or run yet |

Fallbacks: if the CadQuery wheels stop matching a Python version, use conda-forge `cadquery`
(not tested here). If the kernel stops passing verification, try CalculiX,
then a 2D plane-stress or beam model, which would be labelled a reduced model.

Known noise: importing CadQuery prints `'name' table stringOffset incorrect`, apparently from a
font on this machine. It has not affected geometry.
