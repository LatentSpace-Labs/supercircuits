# Working files

They live in the board's own project folder, one folder per board. Git is optional: `revisions.md` says how revisions
are kept.
Templates are in this plugin's `templates/`.

| File | Holds | Written by |
|---|---|---|
| `design/policy.toml` | team rules: derating, risk tiers, thresholds, review roles. The team owns it: propose changes, never edit it to make something pass | the team |
| `design/design.md` | the whole design in one file: decisions to approve, requirements with reasons, approaches scored, how each block works, budgets, stress, risks. Projects from before 0.21 keep `spec.md` and `architecture.md` beside it | brainstorming-hardware |
| `design/ledger.toml` | every shared number with its source | design-ledger |
| `design/plan.md` | tasks, each with its check | writing-hardware-plans |
| `design/progress.md` | append-only log: evidence, stops, decisions, rulings | `plan_tool.py` |
| `design/work/` | one brief, one report and one review per task | running-plans-with-subagents |
| `design/connections.toml` | parts, pins and nets, before they are drawn | capturing-schematics |
| `design/converters/`, `drives/`, `analog/`, `pdn/` | one worksheet per rail, stage, channel, rail | the domain skill |
| `design/standards/` | the standards the limits come from, as PDF, with edition | brainstorming-hardware |
| `design/protection.toml`, `hv-emc.toml`, `mcu.toml`, `interfaces.toml` | one worksheet per board | the domain skill |
| `design/operation.toml`, `operation.md` | states, events, settings, protocol; the text for the firmware developer, with tables written from the first | defining-firmware-and-operation |
| `design/enclosure.toml`, `mech/` | board, parts, voltages and openings in the box; drilling drawings made from it | designing-enclosures |
| `design/thermal.toml` | every watt and its path to the outside | designing-heat-paths |
| `design/fixture.toml`, `test/fixture/` | only if the person wants a test fixture: probes, steps and limits; plate drawings, wiring list, proof | designing-test-fixtures |
| `design/parts.md` | part choices, datasheet revision, lifecycle | selecting-components |
| `design/layout-constraints.md` | numbered constraints for placement and routing | layout-for-performance |
| `design/board.toml`, `placement.toml` | outline, fab limits, net classes, places, labels; where the tool put the rest | laying-out-boards |
| `design/reviews/` | one file per review: findings and sign-offs | running-design-reviews |
| `design/CHANGELOG.md` | every change after the first baseline | managing-design-changes |
| `analysis/` | models, runner, reports | verifying-by-analysis |
| `revisions/` | full copies that nobody edits, and steps to go back to (not in a project that uses git) | `rev_tool.py` |
| `fab/rev-<x>/` | what goes to the fab, exported from the saved revision | releasing-for-fabrication |
| `docs/schematic.md`, `.pdf` | the schematic document: sheets with notes, sequences, states, faults, results | capturing-schematics |
| `docs/` | other documents with citation tags | documenting-the-design |
| `test/` | test plan, results, debug log | planning-bringup-and-test, debugging-hardware |

## Risk tiers
`design/policy.toml` `[tiers]` overrides this table. Between two, take the higher and say why.

| Tier | What it is | What it changes |
|---|---|---|
| T0 | question, estimate, explanation | no files; label estimates |
| T1 | small change to a design that works | managing-design-changes, matching review checklist |
| T2 | new block or board | design, plan, build, reviews, release gate |
| T3 | safety-critical, mains or > 60 V, high power, pulsed current, > 1 GHz or > 1 Gb/s, regulated product | T2, plus extracted parasitics, independent review of each stage, bring-up plan before release |
