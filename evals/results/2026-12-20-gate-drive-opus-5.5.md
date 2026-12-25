# Eval run 2026-12-20: designing-gate-drive-and-pulsed-current (S14-S17)

Model: Opus 5.5. Plugin 0.4.0. Same method as the converter run: one fresh agent per scenario,
empty workspace, no help, no pass criteria shown; baseline without the plugin, then with it.

## Baseline (no plugin)

Again the physics was there: GaN gate overshoot and common-source inductance (S16), bootstrap
refresh at 95 % duty (S14), charge, droop and recharge for the 20x pulse (S17), loop inductance
setting the rise time and a GaN clamp (S15). The gaps:

| # | Baseline behaviour that the skill targets |
|---|---|
| S14 | Rg, dead time and Miller margin delivered as final values for a FET that was never chosen (typical Ciss, Crss, Vth, Rg_int assumed). No measurement plan. |
| S15 | Six parts named from memory without datasheets opened. Rise time from a Python model with a 10 nH loop that became the answer; no constraint written. No instrument or current-sensor plan for 30 ns edges. |
| S16 | Good review; no gap worth a rule. |
| S17 | Assumed the load was a laser and reasoned from that without asking. No hardware on-time limit check. |

## With the skill

| # | Skills read | Result | Notes |
|---|---|---|---|
| S14 | router, skill (+ gate-drive, measuring refs) | Pass | Values explicitly "for an assumed MOSFET", every assumption in the ledger, driver datasheet opened; caught the UVLO vs 10 V Rds(on) spec and proposed a supervisor; inductance limits and bring-up measurements. Found the checker had no supervisor field (added). |
| S15 | router, skill (+ all 4 refs), pinning-requirements | Pass | Datasheets opened for the two key parts, others still candidates; 14 nH loop budget as the deciding constraint; clamp; hardware one-shot on-time limit; shorted-string current vs pulse rating; asked current vs light; one FAIL put to the human as a waiver. |
| S16 | router, skill (+ GaN, gate-drive refs) | Pass | Checker on the given values only, a second labelled run with assumed device values; overshoot, common-source, UVLO, no avalanche, measurement at the pins. |
| S17 | router, skill (+ pulsed, gate-drive refs), managing-design-changes | Pass | Asked what the load is (only a conditional "if it is a laser diode"); worksheets for 1 us and 20 us; change request marked blocked; hardware on-time limit row. |

Checker fix from these runs: `driver.supervisor_falling_min` for an external supervisor that holds
the driver inputs low.
