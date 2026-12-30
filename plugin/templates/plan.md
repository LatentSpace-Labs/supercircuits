# <Board name> - Design plan

Status: draft | approved by <name> on <date>, run with <subagents | this session>
<!-- Lint: plan_tool.py lint. Conflicts: plan_tool.py scan. Progress goes in design/progress.md through
plan_tool.py, never by editing this file. The release is not a task; if this plan has one all the same, it
says "Gate: release", and every other task must be done before the release check passes. -->

**Goal:** <one sentence, from the design's why>
**Approach:** <the picked approach, two or three sentences>
**Design:** design/design.md

## Global constraints
<Copied word for word from the spec and policy, with IDs. Every task respects all of them.>
- REQ-xx: "<text and limits>"

## Review focus
| # | How this board could fail that no single check would catch | Covered by |
|---|---|---|
| 1 | | T |

## Who does what
<!-- With subagents: the riskiest two or three tasks get an engineer and a fresh reviewer; the schematic, the layout and the whole get
     a fresh reviewer each. Time budget per task: 10 minutes, 20 for a hard model, unless a row says otherwise. -->
| Task | Who does it | Budget | Who checks it |
|---|---|---|---|

## Decisions ahead
| # | Decision | Recommendation and why | If wrong | Decided |
|---|----------|------------------------|----------|---------|

### T1 - <one decision or one artifact>
Spec: <requirement IDs>
Inputs: <documents and datasheets, with revision and what to read in them>
Consumes: <ledger names; separated by semicolons; or none>
Produces: <ledger names; or none>
Output: <files>
Skill: <skill that does it>
Verification: <number against a limit, or named sign-off>
Check: <one command that exits 0 only when it passes, a checker of the plugin if there is one; leave the line out for a sign-off or research>
Expect: <text the output must contain>
If it fails: <what to try, in order>
Blocks: <task IDs, or none>
