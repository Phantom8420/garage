# DRAFT - engineering analysis, not validated for safety-critical use.
# Windows without make: run the recipe lines directly (see README).
PY ?= python

.PHONY: install test phase1

install:
	$(PY) -m pip install -e .[dev]

test:
	$(PY) -m pytest

phase1:
	$(PY) experiments/check_toolchain.py
	$(PY) experiments/phase1_geometry.py
	$(PY) experiments/phase1_boundary_stress.py
