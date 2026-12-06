# DRAFT - engineering analysis, not validated for safety-critical use.
"""Phase 4: log a dead-weight bench test from the HX711 strain logger (twin/protocol.md).

    python experiments/phase4_logger.py --port COM5 --gauge-ohm 350 --gauge-factor 2.0 --shunt-ohm 175000 --dial-sign -1

Needs pyserial (`pip install -e .[rig]`). Every value written is MEASURED or typed by the operator.
"""
import argparse
import csv
import json
import math
import statistics
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from garage import HEADER  # noqa: E402

OUT = ROOT / "results" / "phase4" / "measured"
G = 9.80665
MAX_MASS_G = 1500.0  # spec test_load.maximum_mass_kg; never exceeded, whatever the model says
MASS_TOLERANCE_G = 25.0  # an entry further than this from nominal must be typed twice
SATURATED = (2**23 - 1, -(2**23))  # HX711 clips to these codes
COLUMNS = ["data_kind", "cycle", "step", "direction", "nominal_g", "mass_g", "load_N", "dial_mm",
           "counts_mean", "counts_sd", "samples", "t_ms_start", "t_ms_end"]


class TooHeavy(Exception):
    pass


def parse(line):
    """'millis,counts' -> (int, int); comments and garbled lines -> None."""
    parts = line.strip().split(",")
    if len(parts) != 2 or line.startswith("#"):
        return None
    try:
        t, counts = int(parts[0]), int(parts[1])
    except ValueError:
        return None
    return None if not SATURATED[1] < counts < SATURATED[0] else (t, counts)


def read_samples(lines, n):
    """n parsed samples; the first line is dropped, since after a buffer flush it may be cut short."""
    samples = []
    next(lines, None)
    for line in lines:
        s = parse(line)
        if s is not None:
            samples.append(s)
            if len(samples) == n:
                return samples
    raise EOFError(f"serial stream ended after {len(samples)} of {n} samples")


def summarise(samples):
    counts = [c for _, c in samples]
    if len(set(counts)) == 1:
        raise RuntimeError(f"{len(counts)} identical readings ({counts[0]}); check the gauge wiring")
    return {"counts_mean": statistics.fmean(counts), "counts_sd": statistics.stdev(counts) if len(counts) > 1 else 0.0,
            "samples": len(counts), "t_ms_start": samples[0][0], "t_ms_end": samples[-1][0]}


def schedule(step_g=250, max_g=MAX_MASS_G, cycles=3):
    up = [i * step_g for i in range(int(max_g // step_g) + 1)]
    plan = []
    for cycle in range(1, cycles + 1):
        plan += [(cycle, "up", g) for g in up] + [(cycle, "down", g) for g in reversed(up[:-1])]
    return [(i, *p) for i, p in enumerate(plan)]


def ask_number(ask, prompt, low=None):
    while True:
        text = ask(prompt).strip()
        try:
            value = float(text)
        except ValueError:
            value = math.nan
        if not math.isfinite(value):
            print(f"  not a number: {text!r}")
            continue
        if low is not None and value < low:
            print(f"  must be at least {low}")
            continue
        return value


def ask_mass(ask, nominal):
    mass = ask_number(ask, f"Load {nominal:.0f} g nominal. Weighed total incl. hanger (g): ", low=0)
    if mass > MAX_MASS_G:
        raise TooHeavy(f"{mass} g entered; the limit is {MAX_MASS_G:.0f} g. Unload now.")
    while abs(mass - nominal) > MASS_TOLERANCE_G:
        again = ask_number(ask, f"  {mass} g is far from {nominal:.0f} g. Type it again to confirm (g): ", low=0)
        if again == mass:
            break
        mass = again
        if mass > MAX_MASS_G:
            raise TooHeavy(f"{mass} g entered; the limit is {MAX_MASS_G:.0f} g. Unload now.")
    return mass


def run(lines, ask, flush, sleep, record, meta, n=50, settle_s=30.0, cycles=3, drift_minutes=0.0):
    """Drive one session, passing each load-step row to record() as soon as it is read and filling meta.

    lines yields serial lines; ask, flush and sleep are injected so the session can be tested offline."""
    meta.update(settle_s=settle_s, samples_per_step=n, cycles=cycles)
    eps_shunt = meta["gauge_ohm"] / (meta["gauge_factor"] * (meta["gauge_ohm"] + meta["shunt_ohm"]))
    shunt = meta["shunt"] = {"strain": eps_shunt}
    ask("Shunt calibration. Zero load, eye protection on, shunt OPEN. Enter: ")
    flush()
    shunt["open"] = summarise(read_samples(lines, n))
    ask("Close the shunt resistor across the gauge. Enter: ")
    flush()
    shunt["closed"] = summarise(read_samples(lines, n))
    shunt["delta_counts"] = shunt["closed"]["counts_mean"] - shunt["open"]["counts_mean"]
    if shunt["delta_counts"] == 0:
        raise RuntimeError("closing the shunt changed nothing; check the shunt wiring")
    ask("Open the shunt again. Enter: ")
    microstrain = abs(eps_shunt / shunt["delta_counts"]) * 1e6  # per count
    if drift_minutes:
        drift = meta["drift"] = []
        for minute in range(max(1, round(drift_minutes))):
            if minute:
                sleep(max(0.0, 60.0 - n / 10.0))  # 10 samples per second
            flush()
            drift.append(summarise(read_samples(lines, n)))
            span = (max(d["counts_mean"] for d in drift) - min(d["counts_mean"] for d in drift)) * microstrain
            print(f"  drift minute {minute + 1}: span so far {span:.1f} microstrain")
        meta["drift_span_microstrain"] = span

    for step, cycle, direction, nominal in schedule(cycles=cycles):
        mass = ask_mass(ask, nominal)
        sleep(settle_s)
        flush()
        reading = summarise(read_samples(lines, n))
        dial = ask_number(ask, "Dial reading (mm): ")
        record({"data_kind": "MEASURED", "cycle": cycle, "step": step, "direction": direction,
                "nominal_g": nominal, "mass_g": mass, "load_N": mass / 1000 * G, "dial_mm": dial, **reading})
    ask("Unload everything. Enter, then wait 5 minutes for the final zero: ")
    sleep(300.0)
    flush()
    meta["final_zero"] = summarise(read_samples(lines, n))


def session(stem, meta, body):
    """Write rows to <stem>.csv as they arrive and <stem>.json at the end, even if body() stops partway."""
    stem.parent.mkdir(parents=True, exist_ok=True)
    meta["complete"] = False
    try:
        with open(stem.with_suffix(".csv"), "w", newline="", encoding="utf-8") as fh:
            fh.write(f"# {HEADER}\n# data_kind=MEASURED. Bench test per twin/protocol.md; see {stem.name}.json.\n")
            w = csv.DictWriter(fh, COLUMNS)
            w.writeheader()

            def record(row):
                w.writerow(row)
                fh.flush()

            body(record)
        meta["complete"] = True
    except BaseException as exc:
        meta["stopped_by"] = f"{type(exc).__name__}: {exc}"
        raise
    finally:
        stem.with_suffix(".json").write_text(
            json.dumps({"_header": HEADER, "data_kind": "MEASURED", **meta}, indent=2), encoding="utf-8")


def serial_lines(ser):
    while True:
        raw = ser.readline()
        if not raw:
            raise TimeoutError("no data from the logger for 2 s; check the wiring and the port")
        yield raw.decode("ascii", errors="replace")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--port", required=True)
    ap.add_argument("--gauge-ohm", type=float, required=True, help="from the gauge packet")
    ap.add_argument("--gauge-factor", type=float, required=True, help="from the gauge packet")
    ap.add_argument("--shunt-ohm", type=float, required=True, help="measured value of the shunt resistor")
    ap.add_argument("--dial-sign", type=int, choices=(1, -1), required=True,
                    help="1 if the dial reading grows as the arm moves down, -1 if it shrinks")
    ap.add_argument("--settle", type=float, default=30.0, help="seconds after loading before sampling")
    ap.add_argument("--samples", type=int, default=50)
    ap.add_argument("--cycles", type=int, default=3)
    ap.add_argument("--drift-minutes", type=float, default=10.0)
    ap.add_argument("--note", default="", help="free text: filament, temperature, anything unusual")
    a = ap.parse_args(argv)
    if a.samples < 2 or a.settle < 0 or a.cycles < 1 or min(a.gauge_ohm, a.gauge_factor, a.shunt_ohm) <= 0:
        ap.error("need --samples >= 2, --settle >= 0, --cycles >= 1 and positive gauge and shunt values")
    import serial  # optional dependency, only needed at the bench

    name = datetime.now().strftime("%Y%m%d_%H%M%S")
    meta = {"session": name, "port": a.port, "gauge_ohm": a.gauge_ohm, "gauge_factor": a.gauge_factor,
            "shunt_ohm": a.shunt_ohm, "dial_sign": a.dial_sign, "note": a.note}
    print("Safety: eye protection on, padded tray under the load, never more than 1.5 kg (twin/protocol.md).")
    with serial.Serial(a.port, 115200, timeout=2) as ser:
        time.sleep(2.0)  # the board resets when the port opens
        session(OUT / name, meta, lambda record: run(
            serial_lines(ser), input, ser.reset_input_buffer, time.sleep, record, meta,
            n=a.samples, settle_s=a.settle, cycles=a.cycles, drift_minutes=a.drift_minutes))
    print(f"wrote {OUT / name}.csv and .json")


if __name__ == "__main__":
    main()
