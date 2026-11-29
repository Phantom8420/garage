<!-- DRAFT - engineering analysis, not validated for safety-critical use. -->
# Human TODO

- [ ] Name the filament you will print with. If it is not Prusament PLA, replace every value under
      `material` in `spec/bracket_arm.yaml` from its datasheet.
- [ ] Find a source for the Poisson ratio (0.35 is an assumption).
- [ ] Set `build_volume_mm` to your printer (180 mm cube is an assumption).
- [ ] Confirm 2.0 kg is acceptable for your rig, and that M5 hardware suits the clamp and load holes.
- [ ] Read the full text of Gonabadi et al. 2020; only its abstract has been read.
- [ ] Decide the design load: no hand-picked design reaches safety factor 3.3 at 2 kg (see
      `results/phase2/feasibility.csv`). Lower it to 1.5 kg, widen the bounds, or lower the margin.
- [ ] Confirm or change the 30 g mass target.
- [ ] Physical build and measurements (Phase 4), rig safety review, recalibration with real data.
- [ ] Rewrite the report prose in your own words (Phase 5).
