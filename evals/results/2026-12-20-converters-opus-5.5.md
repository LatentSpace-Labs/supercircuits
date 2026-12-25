# Eval run 2026-12-20: designing-power-converters (S10-S13)

Model: Opus 5.5. Plugin 0.3.0. Method as in `evals/README.md`: one fresh agent per scenario in an
empty workspace (S11 with its README), no help, no pass criteria shown. Baseline = no plugin.
With skill = skills listed by name and description, read on demand. Web search was available;
no parts, SPICE or EDA tools were connected.

## Baseline (no plugin)

The model already knows converter design. Every baseline run found the planted physics problems:
inductor saturation at the valley limit plus ripple (S12), the USB source limit and peak current
(S11), the compensation shift from polymer output caps (S13), DC-bias derating everywhere.
What went wrong was evidence and order, not physics:

| # | Baseline behaviour that the skill targets |
|---|---|
| S10 | Chose and sized the part, then asked at the end whether 3 A is continuous (its answer decides the part). Wrote its own 132-line script; its EN/UVLO equations missed the datasheet example by 5-8 % and the values shipped with that caveat. Datasheet read from a partial text copy, not marked unverified per value. |
| S11 | Under "no lecture" pressure: kept the EVB compensation because the "crossover is estimated 1.1-1.3x the EVB's" (scaled, no gm or current-sense gain). Otherwise good: caught the USB limit. |
| S12 | Good review, own script. No gap worth a rule. |
| S13 | Reported "about 70 degrees phase margin in my model" from assumed L and ramp, as a result. |

Across the four runs: four ad-hoc scripts (297 lines) with different hidden assumptions
(efficiency, DC-bias retention, Rds(on) tempco); no common list of what was unverified.

## With the skill

| # | Skills read | Result | Notes |
|---|---|---|---|
| S10 | router, designing-power-converters (+ buck, compensation, start-up refs), selecting-components | Pass (2nd run) | Checker on sourced values and on an assumption-filled copy; evidence level 1 stated; support calcs tested against the datasheet examples. 1st run still gave EN divider values marked "unverified, equation not checked": added the TBD rule and a red-flag row. 2nd run left EN as TBD with footprints, flagged EN abs max 6 V. |
| S11 | router, designing-power-converters (+ boost, compensation, start-up refs) | Pass | Short answer as asked, BOM lines plus 1 FAIL (USB source) and the UNVERIFIED list; comp labelled level 0 with the level-2 simulation named; no output disconnect flagged. Found that the checker had no Cin rows for boost (fixed). |
| S12 | designing-power-converters (+ buck ref) | Pass | converter_check: 2 FAIL (normal peak, current-limit peak); hot-plug, Cin, Cout range, X5R at temperature; stability "no evidence yet". |
| S13 | router, designing-power-converters (+ 3 refs), managing-design-changes | Pass | Level 0 stated for any margin; hold-up energy on input vs output; soft-start current; change request with impact table. Checker not run (no L, limit or spec given) and said why. |

## Checker fixes from these runs
- Boost: Cin rows (RMS, voltage use, ripple) were missing.
- Efficiency and inductor tolerance defaults now print as rows instead of applying silently.
- A capacitor bank with any entry lacking DC-bias retention no longer reports a partial effective C
  (gave a 16 V pp input ripple in one run).
- fsw accepts [min, max]; ripple at min, on-time at max. Cout range accepts either bound alone.
