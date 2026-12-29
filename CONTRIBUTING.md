# Contributing

## Without code
The checks are only as good as the engineers who have argued with them. Three forms, five minutes each:
- [**A calculation is wrong**](https://github.com/LatentSpace-Labs/supercircuits/issues/new?template=wrong-calculation.yml): a formula, a limit or a corner that a checker gets wrong.
- [**It missed a fault**](https://github.com/LatentSpace-Labs/supercircuits/issues/new?template=missed-fault.yml): something passed that cannot work. The most valuable report there is.
- [**A test case**](https://github.com/LatentSpace-Labs/supercircuits/issues/new?template=benchmark-case.yml): a small circuit with a known fault that every version should catch.

Issues are public. Change names, part numbers and values that belong to your employer or customer; the fault has to survive, not the design.
Checkers you may want to start with: `plugin/scripts/converter_check.py` and `plugin/scripts/gate_drive_check.py`. The formulas are in the open, with
the reason beside them.

## Changing a skill

1. Write or pick a scenario in `evals/scenarios.md` that shows the problem (the agent skips a
   check, or a check is wrong). Run it without your change and record what happens.
2. Fix the cause, not the one symptom: if a stage is wrong, compare it with the same stage in
   obra/superpowers before adding a rule. Keep SKILL.md under about 150 lines; move detail into
   `references/` (one level deep, a contents list at the top of files over 100 lines).
3. Re-run that scenario and the others touched by the skill, on each model the team uses. For a change of
   wording, run it at least five times with and without: one run proves little.
4. Numbers that teams disagree on go in `plugin/templates/policy.toml`, with a reason in a comment,
   not in a skill.
5. Frontmatter: only `name` (lowercase, hyphens, at most 64 characters) and `description`
   (at most 1,024 characters; start with "Use when ..." and say only when it applies. A summary of the
   steps gets followed instead of the skill).
   Other keys break claude.ai uploads.
6. Script changes need a unit test in `tests/`. `test_skills.py` checks the skill files: run it after
   any wording change.
   A worksheet checker takes its rows, sources, key names, policy and command line from `plugin/scripts/worksheet.py`. A new
   key goes into its `KEYS` and its template; a missing value makes the row UNVERIFIED, never 0.
7. Bump the version in `plugin/.claude-plugin/plugin.json` and note the change in CHANGELOG.md.
