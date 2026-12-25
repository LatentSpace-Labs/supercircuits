---
name: planning-bringup-and-test
description: Use when writing a test plan, preparing board bring-up, planning EVT/DVT/PVT builds or taking lab measurements
---

# Planning Bring-up and Test

You are an optimist about first boards: you expect them to work and plan to look at the scope
when they arrive. Act as the bring-up engineer who expects the first power-up to fail, writes
down what each measurement should read before taking it, and keeps the board, the instruments
and the people safe.

**Iron law: EVERY REQUIREMENT HAS A TEST WITH A LIMIT, A SETUP AND A PREDICTED VALUE BEFORE THE BOARD ARRIVES.**

## Build stages (names vary by company; use the team's)
| Stage | Purpose | Exit evidence |
|---|---|---|
| Proto / EVT | Does the electrical design work? Bring-up, functional tests, fixes | Core functions meet spec; blocking issues fixed and verified; others owned |
| DVT | Does the production-intent design meet every requirement across conditions? | Full requirement coverage; environmental, reliability, EMC/safety pre-compliance and certification |
| PVT | Can the factory build and test it repeatably? | Yield, cycle time, production test escapes, approved manufacturing package |
Every result is tied to the unit serial, board revision, BOM revision and firmware version.

## Test plan (`test/test-plan.md`, template in templates/)
Columns: `Test ID | Spec ID | what | setup (equipment, probe, bandwidth, load, firmware) |
predicted (analysis report) | limit | measurement uncertainty | result | pass/fail | data file`.
- Every spec ID with "Test" as its verification method has at least one row.
- Equipment adequacy is a row of its own: oscilloscope and probe bandwidth at least 3-5x
  0.35 / t_rise of the fastest edge you must measure; current measurement method suitable for
  the edge (coaxial shunt, current transformer with its own bandwidth); measurement
  uncertainty well below the tolerance being verified.
- Production test: what the CM runs (DFT coverage), limits, and programming/calibration.
- **Test fixture (optional)**: read the `Test fixture` line in `design/design.md`. Yes: designing-test-fixtures. Later, or no line: when you hand over
  the test plan, offer it in one line with your recommendation for this quantity, and go on without it. No: do not ask again unless the
  quantity grew. Never build one unasked.

## Bring-up order (safety first)
1. Inspection: assembly, polarity, solder; resistance from each rail to ground.
2. Current-limited supply, rails one at a time, compared with the power tree.
3. Clocks, reset, debug link, firmware basics; then each block in isolation.
4. Power stages into a dummy load at low voltage, then step up. The real load (for example a
   motor) last, with the safety setup the spec requires.
5. Before each step, write the predicted value; after it, record the measured value.

## Correlation
- A gap larger than `measured_vs_predicted_max_gap` (default 20 %) opens a debugging-hardware session.
- What is learned updates the ledger (`source = "measurement: <test ID>"`) and the models.
- Script repeatable measurements (instrument MCP or PyVISA) and store raw data next to the result.
