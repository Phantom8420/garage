<!-- DRAFT - engineering analysis, not validated for safety-critical use. -->
# Toolchain on Windows

Checked by installing binary wheels into a clean virtual environment and running
`experiments/check_toolchain.py` (output: `results/phase1/toolchain.json`).

| Role | Choice | Outcome on Windows 11, Python 3.14 |
|---|---|---|
| CAD | CadQuery (OpenCASCADE) | Installs from PyPI wheels, runs; STEP and STL both native |
| CAD alternative | OpenSCAD | Not installed, not tested. It has no STEP export, which is a required output |
| Meshing | Gmsh | Installs, runs |
| FEA | scikit-fem | Installs, P2 tetrahedral elasticity solve runs |
| FEA alternative | FEniCSx (`fenics-dolfinx`) | pip found no matching wheel |
| FEA alternative | CalculiX | Not installed, not tested |
| Sparse Cholesky | scikit-sparse | pip found no matching wheel |
| Faster direct solver | pypardiso | pip dry run resolves; not installed or run yet |
| Optimisers | cma, scikit-optimize, botorch, SALib | pip dry run resolves together; not installed or run yet |

Fallbacks: if the CadQuery wheels stop matching a Python version, use conda-forge `cadquery`
(not tested here). If scikit-fem proves too slow or fails verification in Phase 2, try CalculiX,
then a 2D plane-stress or beam model, which would be labelled a reduced model.

Known noise: importing CadQuery prints `'name' table stringOffset incorrect`, apparently from a
font on this machine. It has not affected geometry.
