# DRAFT - engineering analysis, not validated for safety-critical use.
# Windows without make: run the recipe lines directly (see README).
PY ?= python

.PHONY: install test phase1 phase2 phase3 phase4

install:
	$(PY) -m pip install -e .[dev]

test:
	$(PY) -m pytest

phase1:
	$(PY) experiments/check_toolchain.py
	$(PY) experiments/phase1_geometry.py
	$(PY) experiments/phase1_boundary_stress.py

phase2:
	$(PY) experiments/phase2_verification.py
	$(PY) experiments/phase2_mesh_sensitivity.py
	$(PY) experiments/phase2_feasibility.py
	$(PY) experiments/phase2_timing.py

phase3:
	$(PY) experiments/phase3_search.py
	$(PY) experiments/phase3_sensitivity.py
	$(PY) experiments/phase3_candidates.py

phase4:
	$(PY) experiments/phase4_model_response.py
	$(PY) experiments/phase4_synthetic.py
	$(PY) experiments/phase4_calibrate.py
