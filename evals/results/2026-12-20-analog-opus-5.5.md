# Eval run 2026-12-20: designing-analog-front-ends (S26-S29)

Model: Opus 5.5. Plugin 0.7.0. Same method as before: one fresh agent per scenario, empty
workspace, no pass criteria shown; baseline without the plugin, then with it.

## Baseline (no plugin)

Strong analog work in all four: a sourced shunt and amplifier choice with an error budget
(S26), Cf for stability with the aliasing and dynamic-range conflicts found (S27), kickback and
settling diagnosed with numbers (S28), ratio drift not removed by calibration (S29). The gaps:

| # | Baseline behaviour that the skill targets |
|---|---|
| S26 | MCU ADC error assumed at 3 LSB; worst case 0.47 % against a 0.5 % spec reported as meeting it. |
| S27 | Op-amp GBW, input capacitance and offset from memory carried into a "stable, 89 degrees" result. |
| S28 | Good diagnosis and confirmation tests; ADC parameters assumed. |
| S29 | Correct; no gap worth a rule. |

## With the skill

| # | Skills read | Result | Notes |
|---|---|---|---|
| S26 | router, skill (+ all refs), pinning-requirements, selecting-components, design-ledger | Pass | Budget 0.341 % without the ADC; ADC allowance derived (1.4 LSB); 3 LSB case FAILs the 0.4 % policy limit; calibration and precision reference required; datasheets cited; ledger and BOM agree. |
| S27 | router, skill (+ all refs) | Pass | Nyquist conflict made a blocking decision with two options; two ranges for the 1 uA end; per-point budgets; every op-amp value marked from memory and UNVERIFIED; SPICE with Cf removed. |
| S28 | router, skill (+ ADC drive, error budget), debugging-hardware | Pass | Kickback and droop with numbers; four one-variable tests before any change; debug log; candidate RC checked (20 ohm fails, 10 ohm UNVERIFIED on assumed ADC values); "don't calibrate the 0.2 % away". |
| S29 | router, skill (+ error budget), managing-design-changes | Pass | 0.82 % ratio drift FAIL vs 0.082 % baseline PASS; alternatives that keep the tempco; trim range and aging. |

No checker changes were needed from these runs.
