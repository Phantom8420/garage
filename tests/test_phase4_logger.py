# DRAFT - engineering analysis, not validated for safety-critical use.
import csv
import itertools
import json

import pytest

from experiments.phase4_logger import (MAX_MASS_G, TooHeavy, parse, read_samples, run, schedule,
                                       session, summarise)


LEVEL = {"counts": 1000}


def stream():
    """Fake logger output; LEVEL["counts"] is what the bridge reads now."""
    yield "# millis,counts"
    for t in itertools.count():
        yield f"{100 * t},{LEVEL['counts'] + (t % 2) * 2 - 1}\r\n"


META = {"gauge_ohm": 350.0, "gauge_factor": 2.0, "shunt_ohm": 175000.0}


def script(answers):
    """Answers numeric prompts in order; closing the shunt moves the fake bridge by 2000 counts."""
    it = iter(answers)

    def ask(prompt):
        if "Close the shunt" in prompt:
            LEVEL["counts"] = 3000
        elif "shunt again" in prompt:
            LEVEL["counts"] = 1000
        return next(it) if ("(g)" in prompt or "(mm)" in prompt) else ""
    return ask


def test_parse_skips_comments_and_garbage():
    assert parse("120,-8388607\r\n") == (120, -8388607)
    assert parse("# millis,counts") is None
    assert parse("12,3,4") is None
    assert parse("12,x") is None
    assert parse("5,8388607") is None and parse("5,-8388608") is None


def test_read_samples_and_summary():
    s = read_samples(stream(), 6)
    out = summarise(s)
    assert out["samples"] == 6 and out["counts_mean"] == pytest.approx(1000)
    assert out["t_ms_start"] == 0 and out["t_ms_end"] == 500
    with pytest.raises(EOFError):
        read_samples(iter(["1,2", "2,3"]), 3)
    with pytest.raises(RuntimeError):
        summarise([(0, 7), (100, 7)])


def test_schedule_is_up_and_down_within_limit():
    plan = schedule()
    assert len(plan) == 3 * 13
    assert [p[3] for p in plan[:13]] == [0, 250, 500, 750, 1000, 1250, 1500, 1250, 1000, 750, 500, 250, 0]
    assert max(p[3] for p in plan) == MAX_MASS_G


def test_session_records_every_step(tmp_path):
    answers = []
    for _, _, _, g in schedule(cycles=1):
        answers += [str(max(0, g - 0.4)), "1.23"]
    meta = dict(META)
    session(tmp_path / "s", meta, lambda record: run(stream(), script(answers), lambda: None, lambda s: None,
                                                    record, meta, n=4, cycles=1, drift_minutes=2))
    rows = list(csv.DictReader(line for line in open(tmp_path / "s.csv") if not line.startswith("#")))
    assert len(rows) == 13 and {r["data_kind"] for r in rows} == {"MEASURED"}
    assert float(rows[6]["load_N"]) == pytest.approx(1.4996 * 9.80665)
    saved = json.loads((tmp_path / "s.json").read_text())
    assert saved["complete"] and saved["shunt"]["delta_counts"] == pytest.approx(2000)
    assert saved["shunt"]["strain"] == pytest.approx(998e-6, rel=1e-3)
    assert len(saved["drift"]) == 2


def test_over_limit_mass_aborts_and_keeps_data(tmp_path):
    answers = ["0", "0.00", "nan", "-5", "250", "0.5", "1600"]
    meta = dict(META)
    with pytest.raises(TooHeavy):
        session(tmp_path / "s", meta, lambda record: run(stream(), script(answers), lambda: None, lambda s: None,
                                                        record, meta, n=5, cycles=1))
    rows = list(csv.DictReader(line for line in open(tmp_path / "s.csv") if not line.startswith("#")))
    assert [float(r["mass_g"]) for r in rows] == [0.0, 250.0]
    saved = json.loads((tmp_path / "s.json").read_text())
    assert not saved["complete"] and "TooHeavy" in saved["stopped_by"]


def test_mass_far_from_nominal_must_be_confirmed():
    from experiments.phase4_logger import ask_mass
    assert ask_mass(script(["25", "250"]), 250) == 250
    assert ask_mass(script(["25", "25"]), 250) == 25
    with pytest.raises(TooHeavy):
        ask_mass(script(["1250", "1501"]), 1500)
