# DRAFT - engineering analysis, not validated for safety-critical use.
"""Refuses design results unless this exact solver, on these library versions, has passed verification."""
import hashlib
import json
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

from .fea import analyse
from .spec import SPEC_PATH

ROOT = Path(__file__).resolve().parents[1]
VERIFICATION = ROOT / "results" / "phase2" / "verification.json"
SOURCES = ("fea.py", "mesher.py", "tet10.py", "verify.py", "generator.py", "spec.py", "gate.py")
PACKAGES = ("numpy", "scipy", "gmsh", "cadquery-ocp", "pypardiso", "mkl")


class UnverifiedSolver(Exception):
    """The verification record is missing, failed, or belongs to different code or libraries."""


def installed(name):
    try:
        return version(name)
    except PackageNotFoundError:
        return "absent"


def fingerprint():
    """Hash of the solver source (line endings normalised) and the versions of what it runs on."""
    digest = hashlib.sha256()
    for name in SOURCES:
        digest.update(name.encode() + (Path(__file__).parent / name).read_bytes().replace(b"\r\n", b"\n"))
    digest.update(SPEC_PATH.read_bytes().replace(b"\r\n", b"\n"))
    digest.update(json.dumps({p: installed(p) for p in PACKAGES}, sort_keys=True).encode())
    return digest.hexdigest()


def require_verified(path=VERIFICATION):
    """Return the fingerprint if the record at `path` is current and every case passed."""
    if not path.exists():
        raise UnverifiedSolver(f"no verification record at {path}; run experiments/phase2_verification.py")
    record = json.loads(path.read_text(encoding="utf-8"))
    current = fingerprint()
    if record.get("fingerprint") != current:
        raise UnverifiedSolver("solver source or library versions changed since verification")
    failed = [c["name"] for c in record.get("cases", []) if not c["passed"]]
    if failed or not record.get("cases"):
        raise UnverifiedSolver(f"verification failed: {failed or 'no cases recorded'}")
    return current


def evaluate(p, spec, **options):
    """FEA result for one design. The only entry point that experiments may use for design results."""
    stamp = require_verified()
    return {**analyse(p, spec, **options), "verification_fingerprint": stamp}
