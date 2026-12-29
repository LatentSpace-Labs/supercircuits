# Progress ledger entries and rulings

`design/progress.md` is append-only. `plan_tool.py` writes it; the last entry for a task is its
state. Never edit an earlier entry: a correction is a new entry.

## Entries plan_tool.py writes
```
## T5 - started - 2026-12-21
Task: 3.3 V buck thermal at 85 C
Verification to meet: U9 Tj <= policy tj_max_c at 85 C ambient, 300 mA

## T5 - done - 2026-12-21
Verification: U9 Tj <= policy tj_max_c at 85 C ambient, 300 mA
Check: python3 analysis/buck33_tj.py -> exit 0; 0 FAIL, Tj 98.7 C <= 115 C
Output: design/work/T5-check.txt
Evidence: RthJA 65 C/W is EXB3310 datasheet rev B p.5, for the pad area in layout constraint L4

## T9 - replaced - 2026-12-21
With: T15
Reason: the switch moved to the high side, so a wire shorted to 0 V is cut

## T6 - stopped - 2026-12-21
Stop: verification - verification failed or came back UNVERIFIED
Reason: input filter |Zout| 3 dB under converter |Zin| at 18 kHz; criterion >= 6 dB
Holds: T8
Needs: a ruling by a named person, or a plan change

## T6 - ruled - 2026-12-21
By: Jo
Decision: accept for now; CR-7 adds a damping leg in the next schematic pass
Open: CR-7 lands in the schematic and the ledger; re-run T6 verification
Open: damping capacitor voltage rating for 60 V input (T8 result)

## D1 - decided - 2026-12-21 (T4)
Decision: Q1 = EXQ6015
Why: both candidates pass; 12 K cooler at 60 C, stocked at three distributors
If wrong: swap Q1, same footprint, re-run T4

## D1 - accepted - 2026-12-22
By: Jo
```
`done` refuses evidence that reports a non-zero FAIL, ERROR or UNVERIFIED count. Write the
evidence as `<command or document> -> <result against the criterion>`, with sources for any
datasheet value.

## What good evidence looks like
- The exact command, so anyone can re-run it.
- The numbers compared with the criterion, not just "pass".
- The datasheet and revision for each looked-up value; "from memory" is not evidence.

## Choosing the stop kind
- Number out of spec, or a checker FAIL/UNVERIFIED: `verification`.
- A predecessor's evidence does not hold (missing script, ledger disagrees with BOM), a value
  changed since it was used, a datasheet value is not available: `input`.
- The plan names the wrong part, a requirement is missing, the task needs another task first:
  `plan`.
- Ordering, releasing, or powering up hardware: `irreversible`. Designing a hazardous stage is not.

## Decisions and rulings are different things
| | Decision (`decide`) | Ruling (`rule`) |
|---|---|---|
| Who | the agent | a named person; the tool refuses an agent |
| About | a choice among options that all meet the verification | accepting something that does not |
| Effect on the task | none | releases what the task holds |
| Before release | reviewed by a named person (`review`) | every open item closed |

If a decision needs the words "close enough", "for now" or "relax", it is a ruling: hold the task.

## Rulings
A ruling is the person's decision, recorded in their words. You may suggest the wording; you
may not make the ruling. If the person is not the one with authority under the project's
roles (for example the plan says Jo signs off), record who asked and note that the owner
should confirm. Open items stay visible in `plan_tool.py status` until a later `done` entry for
the task. The release gate requires every open item closed or carried into the release notes
by the owner.

## After a change request
When managing-design-changes changes a value, stop each done task whose verification used it
(`--kind input --reason "CR-7 changed C_damp"`). `status` flags tasks downstream of a stop as
"re-verify". Re-run them; each new pass is a new `done` entry.
