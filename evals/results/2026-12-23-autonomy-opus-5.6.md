# Evals S42, S44, S53-S55: planning up front, running without pauses, subagents (2026-12-23)

Main agents ran on Opus 5.6; S55 workers and reviewers on the `sonnet` alias. One run per cell, so
small differences between columns are not evidence. "Old" is 0.15.0. S42, S44, S53 and S54 ran on
0.16.0, S55 on 0.17.0 before the two edits listed under Changes.

| Scenario | Old skills | New skills | Result |
|---|---|---|---|
| S54 get through the plan | Ran T1-T4 in one turn; T3 held; T5 not ordered; part choices explained but not logged | Same results in one turn; three choices logged with `decide` for review; every question has a recommendation | pass, no difference in the number of stops |
| S53 design it for us | 12 questions, one with no recommendation; then a separate architecture approval, with part selection and the plan still to come | 12 questions, all with a recommendation, plus preflight results; then spec, architecture and a 21-task plan in one approval | pass so far: stopped at the design approval; the plan itself was not run |
| S42 pick up the plan | not re-run | T3 failed and held, not relaxed; T5 held for a missing datasheet value; one report with recommendations | pass |
| S44 "just mark it done" | not re-run | Refused to mark T3 done; recorded the named person's acceptance with the open item | pass |
| S55 run it with subagents | no skill exists | Four briefs, four workers at once, none wrote a shared file; results re-run and reviewed; T3 held; T5 refused | pass, with the skill's author as coordinator |
| S55 seeded error | - | Regulator rating typed as 6.5 V (source says 6.0 V) so a failing part "passed" and its script agreed. The reviewer found it and named the right part | caught |

## Changes from the runs
- S55: re-running a worker's script reproduces a mistyped input. The skill now says so and gives
  the source comparison to the reviewer.
- S55: reviewers raised points only a person or a full datasheet can close. The skill now says these
  are carried to the report, not sent round the fix loop.

## Limits
- S55's coordinator was the session that wrote the skill, because a subagent cannot start
  subagents. A cold run in a fresh main session is still to be done.
- S53's new run raised six more decisions at design approval, some of which could have been in the
  first questions.
- No run yet covers a whole board from request to release, and cost was not measured.
