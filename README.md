<!-- DRAFT - engineering analysis, not validated for safety-critical use. -->
# Garage: a verified generate-simulate-score loop for parametric parts

**Status: Phase 4 of 5. Geometry, verified FEA, design search and a twin calibrated on SYNTHETIC data only. No part has been printed or measured.**

Safety: parts from this repository are for low-load bench tests only (1.5 kg hanging mass at most,
eye protection on). Never use one in a human-carrying, flight-critical, load-critical or
safety-critical application.

## Install and run (Windows, Python 3.14)

Keep the virtual environment outside OneDrive. `make` is optional; these are the commands.

```powershell
py -3.14 -m venv $HOME\.venvs\garage
```
```powershell
& $HOME\.venvs\garage\Scripts\python.exe -m pip install -e ".[dev]"
```
```powershell
& $HOME\.venvs\garage\Scripts\python.exe -m pytest
```
```powershell
& $HOME\.venvs\garage\Scripts\python.exe experiments\phase1_geometry.py
```
```powershell
& $HOME\.venvs\garage\Scripts\python.exe experiments\phase2_verification.py
```

Run the last one again after any change to the solver or its libraries: `garage.gate` refuses design
results until it passes (see `docs/verification.md`).

## Where each number comes from

See `RESULTS.md`.

## Layout

`garage/` code, `spec/` part specification, `tests/`, `experiments/` scripts that write `results/`,
`docs/` notes. `twin/` bench protocol and logger firmware.

## Modelling simplifications so far

- Nominal CAD geometry: no layer lines, infill, seam or shrinkage; mass assumes a fully solid part.
- The clamp is idealised as fully fixed pad faces; the load as a uniform washer ring.
- One isotropic modulus and strength for a printed, anisotropic material; creep and temperature ignored.
- The rib run-out still meets the plate at a sharp re-entrant line (45 degrees); bending moment there is small,
  and its stress is averaged over 1 mm balls.
- Stress near the clamp edge is left out of the maximum; the production mesh reads about 2 % low.
- Small-displacement theory, although the reference design moves 6.7 % of its length at 1.5 kg.
