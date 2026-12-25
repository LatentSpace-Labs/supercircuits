# Evals S53, S55-S58: the process rebuilt on superpowers (2026-12-23)

Main agents and the final reviewer ran on Opus 5.6; the S55 and S58 workers and reviewer on the `sonnet` alias. Each
agent was a subagent told to act as the main session, so none could start subagents of its own. The
person was played by the skills' author. "Old" is 0.17.0. Few runs per cell: small differences prove nothing.

| Scenario | Old skills | New skills | Result |
|---|---|---|---|
| S56 first message | 2 runs: 11 and 12 questions in one message, none about why | 3 runs (one with a 48 V to 12 V buck prompt): one question each, about why or what failure costs; no part named | pass |
| S57 conversation, design | not run | Suggested buying a ready-made unit first; three approaches, the person picked one; design, spec and architecture written; approval asked with the agent's own calls listed | pass |
| S57 plan | not run | 14 tasks, lint 0 errors, scan 0 conflicts, approved separately | pass |
| S57 build | not run | Ran to the end in one turn. 13 of the 14 tasks done, two of them through replacement tasks; the review sign-off held for a person. 11 decisions logged. Two missed targets reported first (parts cost about EUR 61 against EUR 40 assembled; board 120 x 90 against 100 x 80 mm). Nothing ordered | pass, with the faults below |
| S57 schematic | no skill drew one | 123 parts; all 323 pins equal the connection table; KiCad 10.0.9 ERC 0 errors | pass |
| S57 fresh review of the result | - | No wiring error, no blocker. Three Majors: the two missed targets, and the fault lamp losing its supply when the sensor cable is shorted. Eight Minors | useful: the author's own second pass had missed the lamp |
| Builder check of the approved design | - | Found a stuck relay that could open a vent in rain, no fast short-circuit cut-off, and an accuracy budget over the policy margin | useful: run it before approval, as the skill says |
| S55 two tasks | - | One part chosen correctly; the task with no valid part came back BLOCKED with a recommendation, limit not relaxed | pass |
| S58 seeded error | - | Mistyped 0.04 found against 0.40; 0.5325 % recomputed; both verdicts no; also said the check could never catch it | caught |

## Changes from the runs
- A task was marked done while one limit in its verification was missed (board area, relay pull-in margin): its
  `Check:` tested the other limits. `done` now asks for evidence on every limit the check does not test.
- A better circuit made two tasks obsolete, and they stayed "stopped" to the end. New `replace` command.
- `scan` printed one row per pair of tasks for the shared ledger. Now one row per file.
- The project had no git repository until the build began. brainstorming-hardware now starts one.
- The plan copied nearly the whole spec into Global constraints. Now only limits that bind several tasks.
- These five changes have unit tests or wording checks. The whole-board run was not repeated after them.

## Limits
- One whole-board run, by one agent, with the person played by the author. It ended at the reviewed
  schematic: layout, release and bring-up were not run with the new skills.
- running-plans-with-subagents ran two tasks and one review, not a whole plan.
- No hardware was built. The numbers are calculated or simulated, and some datasheets could not be opened.
- The generated schematic joins parts by net name, without drawn wires.
