<!-- DRAFT - engineering analysis, not validated for safety-critical use. -->
# Bench test protocol for the digital twin (Phase 4)

**Status: no test has been run.** Every measured field in this repository is empty or `PENDING`.
The calibration code was exercised only on a SYNTHETIC session (`docs/twin.md`).

Part under test: `best_bayes_opt` (`results/phase3/candidates/best_bayes_opt.step`, 31.9 g in the model).
Goal: measure tip deflection and root strain against load, then fit the twin's modulus and the rig's
compliance. Model numbers quoted below come from `results/phase3/candidates/best_bayes_opt.md`.

## Safety rules

These are not optional. Stop the test if any of them cannot be met.

1. Never hang more than 1.5 kg in total, hanger included, whatever safety factor the simulation reports.
   The logger refuses any entered mass above 1500 g, so build the top step to weigh just under 1500 g.
2. Eye protection on for everyone within 2 m while any load is on the part. A printed part can split
   and throw fragments.
3. A padded tray sits under the masses, with the lowest mass no more than 50 mm above it, so a failure
   drops the load a short distance onto padding. Keep hands and feet out from under the load.
4. Add and remove masses by hand, slowly, without dropping them onto the hanger.
5. Stop and unload if you hear cracking, see whitening near the clamp or the deflection keeps growing
   at a constant load.
6. A part that has been tested is scrap. Never use any part from this repository in a human-carrying,
   flight-critical, load-critical or safety-critical application.

## Print

- Filament: write down brand, colour, lot and datasheet version. The model uses Prusament PLA
  datasheet values as an ASSUMPTION (`spec/bracket_arm.yaml`); a different filament invalidates the
  prior, not the procedure.
- Print flat, z = 0 face on the bed, with the settings the spec's datasheet used where possible:
  0.20 mm layers, 100 % infill. Record the actual slicer settings.
- Weigh the printed part on a scale reading to 0.1 g and record it next to the model's 31.9 g.
- Measure plate thickness at x = 15 and x = 90 mm with calipers (model: 2.04 mm).

## Rig

```
        dial indicator (plunger down on the z = 0 face, x = 90)
                 |
  clamp ====[pad]=========================o  <- load hole x = 100, washer on top
  clamp ====[pad]  ribs face down         |
                                         hanger + masses
                    gauge at x = 15         |
                  (on the top face)      padded tray
```

- Mount the part inverted, flat z = 0 face uppermost, ribs down, as in the spec's coordinate system.
- Clamp the 30 mm pad between two flat steel plates with two M5 bolts through the pad holes, the
  plates' edge 5 mm short of the arm (x = -5), as modelled. Tighten both bolts by hand to the same feel
  and do not re-tighten during a session.
- The clamp frame must be much stiffer than the part: a bench vice on a solid bench, not a desk edge.
  Whatever it gives is fitted as rig compliance, but it should be small.
- Load: M5 bolt down through the load hole, 10 mm washer on top, hanger below. Weigh the hanger.
- Masses: any set that can make 0 to 1.5 kg in 250 g steps. Weigh every piece on a scale and use the
  weighed values, not the stamped ones.
- Dial indicator: 0.01 mm graduation, at least 10 mm travel, on a magnetic base clamped to the same
  frame as the part. Plunger vertical, on the centreline of the top face at x = 90 mm (clear of the
  washer). The model predicts 4.1 mm at the load point at 1.5 kg; preload the plunger by about
  1 mm so it never loses contact.
- Note which way the dial counts as the arm moves down and pass it to the logger as `--dial-sign`
  (1 if the reading grows, -1 if it shrinks). With the plunger resting on top, a plain indicator shrinks.

## Strain gauge

- One foil gauge, uniaxial, gauge length 3 to 6 mm, glued along x on the top (z = 0) face, centreline,
  centred at x = 15 mm. Prepare the surface as the gauge maker's instructions say for plastics. Record
  gauge resistance, gauge factor and lot from the packet; the logger needs them.
- 350 ohm is preferred to 120 ohm: less current for the same excitation, and PLA conducts heat badly,
  so self-heating drift is a real risk. With the HX711 module's roughly 4.3 V excitation, a quarter
  bridge puts about 6 mA through a 350 ohm gauge, about 13 mW (simple estimate, not measured).
- A gauge and its glue line stiffen a thin plastic plate locally (plate 2.04 mm). The fitted modulus
  absorbs this; it is listed as an uncertainty, not corrected.
- Wiring: HX711 module, channel A. Quarter bridge: gauge in one arm, three completion resistors of the
  gauge's nominal resistance (0.1 %, low temperature coefficient) in the others. Use three wires to the
  gauge so lead resistance sits in adjacent arms. Arduino 5 V board: HX711 DOUT to pin 3, SCK to pin 2,
  RATE pin low (10 samples per second). Firmware: `twin/strain_logger/strain_logger.ino`.

### Shunt calibration

The HX711 output is in counts. Counts are turned into strain by shunting the gauge with a known
resistor R_s, which mimics a known strain:

    strain_shunt = R_g / (GF * (R_g + R_s))      (compressive)

For example R_g = 350 ohm, GF = 2.0, R_s = 175 kohm gives about 1000 microstrain. Use a 0.1 % resistor
and pass its measured value to the logger as `--shunt-ohm`. The logger prompts you to close and open
the shunt at the start of each session and stores the count change with the session.

## Procedure

1. Power the logger and gauge 30 minutes before the first reading.
2. Shunt calibration, at zero load (the logger prompts).
3. Drift record at zero load, one reading a minute for 10 minutes (`--drift-minutes 10`). The logger
   prints the span in microstrain, using the shunt calibration. If it exceeds 20 microstrain (a project
   choice, not taken from a standard; about 1 % of the 2090 microstrain the model
   expects at the gauge at 1.5 kg, `results/phase4/model_response.json`), find out why
   (draught, sun, loose wire) before going on.
4. Load steps: 0, 250, 500, 750, 1000, 1250, 1500 g up, then 1250 down to 0. That is one cycle;
   do three. At each step:
   - put the masses on slowly; enter the weighed total, hanger included (an entry more than 25 g
     from nominal must be typed twice);
   - wait the settle time (default 30 s; PLA creeps, so the value matters and is recorded);
   - the logger averages 50 samples (5 s);
   - read the dial and enter it.
5. Unload, wait 5 minutes, record the zero once more (the logger's last step).

Each cycle takes roughly 15 minutes (estimate: 13 steps of about a minute, plus handling). Do not change the settle time between cycles.

## What gets recorded

`experiments/phase4_logger.py` writes, per session, under `results/phase4/measured/`:

- `<session>.csv`, one row per load step: `data_kind` (always `MEASURED`), `cycle`, `step`,
  `direction`, `nominal_g`, `mass_g`, `load_N`, `dial_mm`, `counts_mean`, `counts_sd`, `samples`,
  `t_ms_start`, `t_ms_end`.
- `<session>.json`: operator-entered gauge resistance, gauge factor, shunt resistance, dial sign, the
  shunt count change, the drift record, settle time and every free-text note.

The format, with every value `PENDING`, is in `results/phase4/measurements_TEMPLATE.csv`. Also record
by hand: room temperature at the start and end, the filament, the slicer settings, the printed mass
and thicknesses, and photos of the rig.

## Known limits of this test

- Dead weights only, three cycles: enough to fit two parameters and see hysteresis and creep, not to
  characterise the material.
- One gauge: no check of the load-path assumptions across the width.
- The clamp is not the fully fixed pad of the model. Its give is fitted as one linear compliance.
- Temperature is recorded, not controlled.
