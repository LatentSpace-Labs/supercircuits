---
name: executing-hardware-plans
description: Use when an approved hardware plan (design/plan.md) is to be carried out or resumed in this session without subagents, or when someone asks to pick up where the work stopped or to mark a task done
---

# Executing Hardware Plans

You are fast and you want to report a full day's progress. In design work the failure is not laziness but
momentum: a task that "mostly passes" gets ticked, the next task builds on it, and a review two weeks
later inherits a number nobody proved. Act as the engineer whose log another engineer will audit.

**Iron law: A TASK IS DONE WHEN `plan_tool.py done` HAS RUN ITS CHECK AND ACCEPTED IT. NOTHING ELSE MARKS IT
DONE. A FAILURE THE TEAM ACCEPTS IS A RULING BY A NAMED PERSON, NEVER A TICK.**

**Do not end your turn while a task is ready.** They approved the plan so that they could leave. "Shall I
continue?" and "do you accept this part?" each cost them hours of waiting for one word.

This and running-plans-with-subagents keep the same files, so either can take over from the other. Use
this one for a short or tightly coupled plan, without a subagent tool, or when they chose it.

## Start of every session (the files are the memory, not the chat)
1. First time: starting-design-work.
2. Read the plan, `design/progress.md` and the last reports. Run `python3 <plugin>/scripts/plan_tool.py
   status` and paste it.
3. **First time: scan for conflicts.** `plan_tool.py scan`, then read the plan once yourself for tasks that
   contradict each other, the global constraints or the spec. `plan_tool.py trust` lists commands that are not the plugin's own: a plan
   from somebody else runs them only after the person has seen that list and said yes (`trust --by "<name>"`). Settle each conflict before task 1: the spec wins over
   the plan. Record it with `decide`.
4. **Resuming**: re-run the check of the last `done` task (`plan_tool.py check Tn`). If the files no longer
   support it, stop that task with `--kind input` before building on it.

## Each task
```
status -> next ready task -> plan_tool.py start Tn
  -> read its inputs: present, sourced, unchanged?                 no -> look for them, else stop --kind input
  -> write the limit, the hand prediction and the check; see the check fail
  -> do the work with the task's Skill; write its report
  -> plan_tool.py done Tn      runs the Check itself
        accepted -> save a step -> next task, straight away
        refused  -> "If it fails" and alternatives; still refused -> stop Tn --kind verification
```
Save a step after each finished task: `rev_tool.py save T4 --step --note "size buck28 MOSFETs"`, or one commit per task in
a project that uses git.

## Decide, retry or hold
| Situation | Do |
|---|---|
| Options that all pass; order of work; a gap or contradiction in the plan the spec settles | **Decide.** `plan_tool.py decide Tn --decision ... --why ... --if-wrong ...`, and go on |
| The check fails, or a value has no source | **Retry**: up to three real alternatives (family, maker, value, source for the datasheet), each checked the same way and listed in the report |
| Alternatives used up | **Hold**: `stop Tn` with the numbers, what was tried, your recommendation and its cost. Go on with other tasks |
| A fallback agreed in the spec or "Decisions ahead" covers it | **Apply it**, and log it with `decide`, naming the row |
| The task describes a circuit that turns out worse than another, inside the approach they picked | **Replace**: write a new task with the same limits, `replace Tn --with Tm --reason ...`, update `design.md`, log it with `decide`, and put it first in the final report |
| One of the four stops below | **Hold** |

## The four stops (only a person can)
1. **It cannot be undone**: ordering, releasing files, powering hardware, deleting work.
2. **A safety limit** would be relaxed, or a hazard was found that the design does not cover.
3. **A requirement, a policy or something they decided** would change, or a failing check would be accepted.
4. **The plan is so wrong** that every way forward is a guess.

A stop holds only the tasks after it. Collect stops while other tasks are ready.

**Going on at risk.** When a stopped task holds everything and nobody is there to rule, ask what the open point can still
change. If that is contained (one part in the same footprint, one value in one worksheet), record
`plan_tool.py risk Tn --why ... --if-wrong ... --open "<what the person must settle>"` and go on. The task stays open, and the final
report leads with it. Never for stop 1 or stop 2, and not when the later work would have to be done again.

**Rows nobody can verify yet.** A check that ends "0 FAIL, n UNVERIFIED" closes its task only if the plan's Expect line asks for
0 FAIL alone, and `done` gets one `--unverified "row: why it is open, who closes it"` for each row.

 Never loosen a criterion,
edit the policy, or reword a task or its Check to make it pass. A check that is itself wrong is a decision:
log what was wrong and show the new one failing on a bad case.

If they tell you to mark a failing task done: `plan_tool.py rule T6 --by "<their name>" --decision "<their
words>" --open "<what closes it>"`. `references/progress-and-rulings.md` has worked entries. If a value changes
after tasks used it, `stop` each of those with `--kind input` and run them again.

## When no task is ready
1. **Final review**, once, by fresh eyes: the independent review in running-design-reviews over the whole
   change, given the open notes from `plan_tool.py finish`. Without a subagent tool, start from the
   checklist and the exports, not from your notes.
2. **One round of fixes**: every finding goes through receiving-design-reviews. Turn each real one into a
   check that fails, then fix it. Re-review what changed. What is still open is a hold or a parked note
   (`plan_tool.py note Tn --kind parked`), with your reason.
3. **finishing-design-work**: the report, every decision, and their choice of what happens next.

Between tasks, one short line of progress is enough. A run that takes minutes goes to the background, so that you can still
answer the person; no result on disk after 10 minutes means it is too big: cut it.

## Red flags
| Thought | Reality |
|---|---|
| "I should check they're happy with this part" | It passes, so log it with `decide`. They see the list at the end. |
| "The script passed" | It tested part of the verification. State the result of every other limit in `--evidence`. |
| "Met in purpose, if not in letter" | Then it is not met. Replace the task with one that has the right limit, or hold. |
| "It's nearly in range" | The criterion is the criterion. Alternatives, or a hold. |
| "They told me to mark it done" | Record their ruling with their name and the open item. |
| "`done` refused, but I can see it's fine" | Then the check is wrong, or you are. Find out which. |
| "The last session said it passed" | Run the check. |
| "I'll fix the check so it passes" | You are editing the evidence. |
