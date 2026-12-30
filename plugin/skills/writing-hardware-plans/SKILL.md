---
name: writing-hardware-plans
description: Use when a hardware design has been approved and has no plan yet, or when a ruling, a failed check or a change request alters the remaining work
---

# Writing Hardware Plans

You write good project plans: work packages, owners, phases, a calendar. That is a different document.
This plan is for a competent engineer who was not in the room, has none of your context, and will take
one task at a time. Everything they need is in the task, and each task ends in a check that a script
can run. Where the plan is vague, they will guess, and you will not see the guess.

**Iron law: EVERY TASK SAYS WHAT PROVES IT, WITH THE NUMBER, BEFORE IT STARTS. NO PLACEHOLDERS.**

Needs an approved `design/design.md` (older projects: with `spec.md` and `architecture.md` beside it). If they do not
exist or are not approved, go back to brainstorming-hardware. The one exception is a design marked "picked by the agent" under its rule for
people who asked for all of it and left: the plan then says "draft, not yet approved" too, and ends before any order or release. Work that arrives part-way (a signed spec or
schematic, and the next stage is wanted) counts as approved for what it covers: check who signed it, plan the
remaining stages from it, and ask only about what it leaves open.

## Order of work
1. **Map the outputs first.** List every file the design will produce (worksheets, parts rows,
   connection table, schematic, constraints, reports) and which task makes each. One owner per file and
   per shared value. This is where the design is really divided; tasks follow from it.
2. **Write the header** (below), then the tasks, riskiest first.
3. **Self-review**, `lint`, `scan`. Fix what they show.
4. **Hand over** for approval, with a recommended way to run it.

## Header (`templates/plan.md`)
- **Goal**: one sentence, from the design's why.
- **Approach**: the picked approach in two or three sentences.
- **Global constraints**: the limits that bind more than one task, **copied word for word** from the spec
  and policy with their IDs. Every worker and reviewer sees this section and may see little else, so do
  not paste the whole spec: a limit that belongs to one task goes in that task.
- **Review focus**: the five most likely ways this board fails that the spec implies but no task's check
  would catch (start-up into a short, hot-plug overshoot, brown-out during a write, a connector
  mated off by one, a sensor left open). Pin each to the task that has to cover it.
- **Decisions ahead**: choices you can foresee, your recommendation, the cost if wrong.

## Task format
```
### T4 - Size the 28 V buck MOSFETs and check Tj at 85 C
Spec: REQ-P4 (8 A), REQ-E2 (85 C ambient, sealed)
Inputs: MOSFET datasheet (RDS(on) at 125 C, Qg, RthJC); policy tj_max_c
Consumes: Vin_max_v; Iout_a; fsw_buck28_hz (from T3)
Produces: Q1_mpn; Q2_mpn; P_buck28_w
Output: design/converters/buck28.toml; analysis/reports/T4.md
Skill: designing-power-converters
Verification: Tj <= policy tj_max_c at 85 C and 36 V in; 0 FAIL, 0 UNVERIFIED
Check: python3 <plugin>/scripts/converter_check.py design/converters/buck28.toml --policy design/policy.toml
Expect: 0 FAIL, 0 UNVERIFIED
If it fails: lower fsw to 250 kHz, then parallel Q2, then hold
Blocks: T9, T12
```
Replace `<plugin>` with the real path. `Consumes:` and `Produces:` use exact ledger names, separated by
semicolons: two tasks that spell a value differently have already disagreed. `Check:` is one
command run from the project root; `plan_tool.py done` runs it itself. Prefer the plugin's checkers: they run without a shell and without asking. A command
of your own, such as `python3 analysis/tj.py`, runs only once the person has trusted this project (see Approval). Put every limit in
`Verification:` that you can into that command: one it does not test has to be shown by hand. Only a sign-off or a research
task has no `Check:`. `Expect: 0 FAIL` alone says that rows left UNVERIFIED (a standard nobody can open yet) may close the
task, each named; write `0 FAIL, 0 UNVERIFIED` where that is not acceptable. Say in "Decisions ahead" which tasks need a
person's ruling, so that none of them stops the rest at night.

## Rules
- **A task is the smallest piece worth its own review**: it ends in something a reviewer could accept
  or send back alone. "Design the input stage" is four tasks. "Look up RDS(on)" is an input.
- **The check comes first.** For anything calculated or simulated, the first step is the limit, the
  hand prediction and a check that fails when it should (verifying-by-analysis).
- **Unambiguous, not exhaustive.** Give every limit, name, corner and source. Leave out how to do
  what the named skill already explains.
- **Risk first**: the task most likely to force another architecture runs before detail.
- **Choosing a part is a task** (selecting-components), with fallbacks named in `If it fails:`.
- **The board gets drawn.** Schematic capture, layout constraints, placement, routing and the
  reviews between them are tasks. Say who routes: the agent, or a person.
- **Values that affect each other are in order**, not side by side. Mark tasks that are pure research
  "may run in parallel".
- `references/task-kinds.md` has the usual tasks and checks per domain.

## Self-review (do it yourself, once, with fresh eyes)
- **Coverage**: `plan_tool.py lint` names every requirement ID that is in no `Spec:` line. Check the review-focus rows yourself.
- **Placeholders**: "TBD", "as appropriate", "similar to T3", "add protection", "verify thermals".
- **Consistency**: `plan_tool.py scan` compares names and files between tasks. 0 conflicts, and look at
  every LOOK row.
- **Proportion**: a small design with twenty tasks, or a hard stage with one, is wrong.
- `plan_tool.py lint`: 0 errors, and no WARN about a missing `Check:` or a requirement without a task.

## Approval and how to run it
Save the plan and send one message:
1. What gets built and in what order, in a few lines, with a link to the plan.
2. **Decisions ahead** they should look at, each with your recommendation and its cost if wrong. If the design says test fixture "later" or
   nothing, that is one of them: pads for it are free until placement. A yes adds its tasks; anything else adds none.
3. Anything the plan revealed that differs from the design they approved.
4. **Commands of the project's own**, if `plan_tool.py trust` lists any: say that they run on this computer. Their yes to the plan is
   the yes to these; then `plan_tool.py trust --by "<name>"`. Never record it without that yes.
5. How to run it, with your pick:
   - **With subagents** (running-plans-with-subagents): engineers in the background with a time budget, a fresh reviewer
     on the riskiest tasks and on the schematic, layout and whole. Best for a new board.
   - **In this session** (executing-hardware-plans): one engineer straight through and one fresh review
     at the end. Cheaper. Best for a short or tightly coupled plan, and the only choice without
     subagents.

End with what happens next: "Say go and I will work through it without stopping, except for an order
or power-up, a safety limit, something you decided, or a plan that turns out wrong. At the end you get
every decision I made."

Record name and date in the plan's Status line. If they told you beforehand to go ahead after the
design, state your pick and start. Next: starting-design-work.

## Red flags
| Thought | Reality |
|---|---|
| "A phased schedule is the plan" | It is the calendar. Write the tasks it schedules. |
| "Verification: review" | Review against what? A number, a script, a named sign-off. |
| "The worker will know what I mean" | They have the task and nothing else. |
| "I'll pick the parts now, it's quicker" | Then nobody planned the check. Part choice is a task. |
| "The schematic comes after the plan" | Then nothing builds it. It is in the plan. |
