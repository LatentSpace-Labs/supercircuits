---
name: running-plans-with-subagents
description: Use when an approved hardware plan (design/plan.md) is to be carried out or resumed and a subagent tool is available
---

# Running Plans with Subagents

Two ways to fail here. You do everything yourself, and by the tenth datasheet the early decisions are buried and
nobody checks the engineer. Or you send a worker off and sit waiting: after 25 silent minutes there is no result, and
the person's question went unanswered. Act as the lead: brief, dispatch, stay reachable, judge, record.

**Iron law: EVERY WORKER RUNS IN THE BACKGROUND WITH A TIME BUDGET. RISKY WORK GETS A SECOND PAIR OF EYES BEFORE
ANYTHING BUILDS ON IT. A TASK IS DONE WHEN `plan_tool.py done` SAYS SO. ONLY YOU WRITE THE LEDGER, `design/parts.md`,
`design/progress.md` AND THE PLAN.**

**Do not stop between tasks.** The decide / retry / hold table and the four stops in executing-hardware-plans apply here
word for word: read them before you start. If you are a subagent yourself, or have no subagent tool, use that skill.

## Before task 1
1. starting-design-work.
2. **Resuming?** `plan_tool.py status` is the recovery map, also after your context was compacted. Trust it over your
   memory: a `done` task is not dispatched again. `note --kind fix` lines say which round a task is in. List the
   workers that are still alive and pick up their reports before you start new ones.
3. **Conflict scan.** `plan_tool.py scan`, then read the plan once for tasks that contradict each other, the global
   constraints or the spec, and for a check that proves nothing. The spec wins over the plan; record it with `decide`.
   If a check is refused because the project is not trusted, show the person the list from `plan_tool.py trust`; only their yes is recorded.
4. **Decide who does what**, from the plan's "Who does what" table if it has one, and write it in `design/progress.md` as a note:

| Task | Who does it | Who checks it |
|---|---|---|
| The two or three with the highest risk: new topology, safety, a result everything hangs on | an engineer | a fresh reviewer, straight after |
| Other work that would fill your context: part searches, datasheets, long models | an engineer; several small ones of one kind in one brief | the task's Check, and your own look at the source of the deciding number |
| Short work tied to what you just did: a worksheet, a table, a fix of a few lines | you | the task's Check |
| The schematic, the layout, the whole change | | a fresh reviewer each time, whoever did the work |

A second reader for every task costs hours and finds little that these reviews do not.

## Each dispatched task
```
plan_tool.py start Tn; plan_tool.py brief Tn     -> design/work/Tn-brief.md; add what the plan cannot know, and the budget
dispatch in the background, with a name and a tier (references/worker-prompt.md)
  -> do other work; the result comes to you as a notification
  NEEDS CONTEXT -> answer from the spec, or decide; send it to the same worker
  BLOCKED       -> more context, a stronger model, a smaller task, or a ruling. Never the same thing again
  CONCERNS      -> settle any about correctness before you go on
  DONE          -> risky task: dispatch a reviewer (references/reviewer-prompt.md)
apply its ledger and parts rows, ledger_check.py, `decide` its choices, plan_tool.py done Tn, save a step -> next task
```
- **The brief is the requirement.** Point to spec, ledger and policy rows; say what is ruled out. Hand over files, not
  pasted results, and never the conversation. Do not steer the reviewer with "I think it's fine".
- `done` runs the task's check here, on your copy. The worker's "it passes" is a claim.
- **Save a step**: `rev_tool.py save Tn --step`, or a commit in a project that uses git.

## Time budgets
Tool names, and what to do where one is missing: `references/background-work.md`.
- **Give each brief a budget**: 10 minutes by default, 20 for a hard model. It asks for **a first number within 5
  minutes**, rough and written to the report file, then improves it. A draft that exists can be taken over.
- **At the budget, look at the files** the worker has written. A usable draft: finish it yourself or send one message
  with what is left. Moving and nearly there: extend once, by half. Nothing: stop it, and make the task smaller.
- **Long commands** (simulation sweeps, autorouting) run in the background with their output in a file, and a first
  short run to prove that the deck works. No single run over about 10 minutes without a partial result on disk.
- **Two tries per document.** A datasheet that two routes refuse is recorded as "listing values, to be read" and
  carried as UNVERIFIED. The search must not cost more than the task it serves.

## Stay reachable
- Never wait in one long silent call, and never check in a tight loop. Work on something else. When nothing else is
  ready, wait in stretches of 5 to 10 minutes, and after each say in one line what is running and since when.
- **The person writes while workers run: answer at once.** A change of theirs goes to the worker it touches as a
  message, or the worker is stopped.
- **One designer at a time.** Up to four workers may search parts or read datasheets side by side, each with its own report
  file. Tasks that settle values run one after another, since one engineer's frequency is another's ripple; the
  exception is a task marked "may run in parallel" with no shared row in the scan.

## Models: name a tier on every dispatch
With no model named, a subagent inherits yours, usually the most expensive. A cheap model that needs three times the turns
is not cheap.

| Job | Tier |
|---|---|
| Exact input, exact output: reformatting a BOM, collecting numbers, drawing from a checked connection table | fast |
| Finding parts, reading datasheets, filling a worksheet, most task reviews | standard |
| Control loops, high-voltage and pulsed stages, coupled trade-offs, review of T3 tasks, fix rounds 4 and 5, the final review | strongest |

Never send datasheet limits or safety numbers to the fast tier.

## Reviews of the schematic, the layout and the whole
One fresh reviewer each, 10 minutes, on the exports and the design file, never on your account of it. These find what scripts at
0 FAIL cannot: a latch that never resets, a sense line under a high-voltage pad. Then the fixes, then the same reviewer
looks at the findings only.

## Fix rounds (at most five)
- **Rounds 1 to 3**: the same worker, woken with a message holding the findings word for word. **Rounds 4 and 5**: a fresh
  engineer on a stronger tier, who reads the report of what was tried.
- Log each: `plan_tool.py note Tn --kind fix --text "round 2: 1 of 3 open: Cout at -40 C"`.
- **Minor** findings never enter the loop: `note --kind minor`. A finding against something the plan demands is yours to settle, by
  the spec. One nobody can fix from here (a missing datasheet) is carried as UNVERIFIED.
- **After round 5**, judge each open finding. Wrong or arguable: `note --kind parked`, with your reason. Real but nothing
  builds on it: park it, and say it is real. Real and something builds on it: hold the task, or go on at risk
  (executing-hardware-plans).

## When no task is ready
As in executing-hardware-plans: one final independent review on the strongest tier, with the notes from
`plan_tool.py finish`; one engineer for the whole list of findings; one re-review; then finishing-design-work. Stop workers that
are still running. Subagents never contact the person, and their approval is not a person's.

## Red flags
| Thought | Reality |
|---|---|
| "It will be done any minute" | Look at its files. No number after 5 minutes means the task is too big. |
| "I'll wait for it, then answer them" | They wrote now. The worker does not need you watching. |
| "The worker's check passed, skip the review" | On a risky task the check proves the arithmetic. The reviewer opens the source. |
| "Every task deserves a reviewer" | Two hours and a million tokens for sixteen tasks. Review where a mistake is expensive. |
| "Two stages at once is faster" | Until they pick different frequencies. |
| "One more site might have the PDF" | Two tries. Record it and go on. |
| "Round 6 will get it" | It will not. Judge it. |
