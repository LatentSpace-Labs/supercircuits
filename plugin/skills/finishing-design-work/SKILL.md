---
name: finishing-design-work
description: Use when every task of a hardware plan is done or held and the final review is over, or when someone asks to wrap up, hand over, merge or make a revision of finished design work
---

# Finishing Design Work

The person approved a plan and left. While they were away you made choices for them. This is where they
get every one of those back, and where they, not you, decide what happens to the design.

**Iron law: EVERY DECISION, HOLD AND UNVERIFIED VALUE IS LISTED BEFORE THE CHOICE IS OFFERED. NOTHING
BECOMES A REVISION, IS MERGED, DELETED OR ORDERED WITHOUT THEIR WORD.**

## Steps
1. **Run it all again**, now, on the saved files: `release_check.py --root . --checks-only` (ledger,
   worksheets, schematic and board against their tables), the netlist check, ERC and DRC where the tools exist. Compare with the starting check. A new
   failure sends you back to the plan, not on to step 2.
2. **Collect.** `python3 <plugin>/scripts/plan_tool.py finish` prints what is unfinished, every decision with
   its cost if wrong, findings left as they are, minor points put off, and tasks done on stated evidence.
   Add every value still UNVERIFIED. If the circuit or a result changed since, build `docs/schematic.md` again. Do not trim the list: a choice missing from it was made in secret.
3. **Report**, in this order:
   - **What only they can settle**: each task that went on at risk, then each hold, with your recommendation and its cost if wrong.
   - **What was built**, against the spec's limits, with the number and the check for each.
   - **Decisions I made**: complete, most costly to undo first.
   - **Still unverified**, and **put off**.
   - **Test fixture**, one line, only if `design/design.md` says "later" or nothing: your recommendation for this quantity, and that pads for it can
     be added until the order (designing-test-fixtures).
4. **Offer exactly these**, with your pick:

   | | Folders (default) | Project in git |
   |---|---|---|
   | 1. Accept it | save it as revision `<x>`, the next free name in their scheme | merge into `<base>` here |
   | 2. Have it reviewed first | save `<x>-review`, and give that folder with the report to the reviewer | push and open a pull request |
   | 3. Leave it as it is | the work stays in the project folder, unfinished | keep the branch |

   Anything held or failing: recommend 3, or 2 marked as draft. If they want to throw the work away, show what
   would be lost and wait for them to say it again. Then `rev_tool.py restore before-<topic>`, which keeps a copy.
   Offer only the column that fits (`../using-supercircuits/references/revisions.md`), without naming the other.
5. **Do what they pick.** Record accepted and changed decisions (`plan_tool.py review D1 --by <name>
   --outcome accepted`) before you save the revision. In git: after a merge, re-run step 1 on the result; the report is
   the pull request's description; remove a worktree only if you made it, it is clean and its commits are merged
   or pushed.

**Accepted is not released.** Buying boards or parts goes through releasing-for-fabrication. Say so in the
last line, with what stands between this design and an order.

## Red flags
| Thought | Reality |
|---|---|
| "There were a lot of small choices, I'll summarise" | List them all. They skim; you do not get to choose what they miss. |
| "The checks passed when each task finished" | A later task may have moved a value. Run them again. |
| "It's obviously ready, I'll make it rev B" | They choose. |
| "One hold is minor, I'll leave it out" | It goes first. |
