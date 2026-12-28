# What has been tried, and what has not

Supercircuits is a beta. This page is the evidence for it, good and bad. If you find a claim here that you cannot confirm, that is a bug:
[report it](https://github.com/LatentSpace-Labs/supercircuits/issues/new/choose).

**No board has been built from this process as part of its validation. No independent engineer has checked the formulas.**

| Scope | Evidence to date |
|---|---|
| Requirements to reviewed schematic | One complete run on a made-up 24 V controller: 123 parts, 323 pins matching the connection table, 0 ERC errors (KiCad 10.0.9). Independent review: no wiring errors, three Major findings, two of which the run had already declared. Five process defects were corrected afterwards; the run was not repeated. |
| Requirements to routed board | One complete run on a made-up high-voltage supply: 222 parts, 556 pins matching the connection table, 0 ERC errors. Not a releasable design: open rulings and unverified values remain, and the routing needs a layout engineer. Its 22 findings led to version 0.25.0; the run has not been repeated with it. |
| Pulsed current stage | One run on a nanosecond pulse driver, requirements to schematic with simulation of the pulse stage. It exposed a rise-time check that passed designs that were too slow, corrected in version 0.26.0 and confirmed against ngspice. Nothing has been built. |
| Subagent execution | In the complete run, independent reviewers found real design faults, but the work was slow and one worker blocked the session. The background and time-budget scheme that replaced it has not yet been run on a plan. |
| Command-line tools | 516 unit tests. Those that need KiCad, ngspice or numpy are skipped where these are not installed; the KiCad job on GitHub runs them all. |
| Board layout | A 13-part and a 123-part example, on two and four layers, taken from netlist to 0 violations in KiCad 10 DRC. No board has been fabricated. |
| Test fixture | Checked against one routed board. It found supply nets without a reachable pad and mounting holes that accept the board turned round. No fixture has been built or proven. |
| Release, bring-up | Not exercised end to end with the current process. |
| Hardware | No board has been built from this process as part of its validation. |

## How the calculations were checked
| Part | Compared with |
|---|---|
| Every checker | Unit tests with values worked out by hand, and cases that must fail. The same people wrote the formula and the test |
| Switch model for simulation | ngspice against its own formulas, on every change |
| Heat balance of a closed box | An independent grid model of one box: wall 68.8 against 69.7 C, hottest place 82.5 against 86.4 C |
| Schematic, board and fabrication files | The real KiCad 10, on every change |

Two calculations that agree are not a measurement.

## How the skills were tested
Fresh agents get the same task with and without the skills. Scenarios are in [evals/scenarios.md](evals/scenarios.md), results in
[evals/results](evals/results). Most were run once or twice per side, by the people who wrote the skills. In the newest round
([S66 to S76](evals/results/2026-12-28-s66-s76-opus-5.6.md)) six of eleven passed, three partly, one failed and one could not be tried as written. The model finds many faults without help; what the skills add is that results can be checked and repeated, at a cost in time
and tokens.

## Known limits
- Checkers evaluate the values they are given. They do not detect a transcription error in a rating; this is assigned to the independent reviewer.
- Generated schematics are drawn with wires, one figure per block and related figures on one sheet. They read well only if each block names its main path. Blocks above about 25 parts are dense, and a sheet may need rearranging to suit local drafting standards.
- ERC and DRC from the command line need KiCad 8 or later. A check that cannot run is reported as not run.
- Loop stability, EMC compliance and safety certification need vendor models, measurement or an accredited laboratory.
- The tools do not replace sign-off by a responsible engineer.
