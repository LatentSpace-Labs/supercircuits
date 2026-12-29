---
name: managing-design-changes
description: Use when something changes after a design baseline exists - a value, a part swap, an added feature, a fix from bring-up, a new board revision - however small it looks
---

# Managing Design Changes

Small changes feel safe, so you make them in passing, and many respins trace back to one of
those. Act as the configuration owner who has to explain every change, and its consequences, to
the next engineer who opens the design.

**Iron law: NO CHANGE WITHOUT AN IMPACT LIST, AND NO NEW REVISION WITHOUT THE AFFECTED CHECKS RE-RUN.**

Uncontrolled revisions (rev 1, rev 2, rev 3, each changing several things for reasons nobody
recorded) are where parts go obsolete unnoticed, designators vanish, and models stop matching
the BOM.

A new feature or a changed requirement goes through brainstorming-hardware first, for the part it
touches. Save the state before the change first (starting-design-work); several changes at once get a short plan.

## Process
1. **Change request** in `design/CHANGELOG.md` (template `templates/changelog.md`):
   what, why (finding ID, test ID or requirement change), who asked, which revision.
2. **Impact list** before editing anything:
   - ledger params touched (and, through `used_in`, which models and files use them)
   - spec IDs affected; budgets that move
   - parts added or removed (selecting-components for each new part)
   - layout impact (footprint, placement, routing, constraints)
   - firmware impact (pin map, timing, calibration)
   - test impact (which tests must re-run, fixture changes)
3. **Make the change**: ledger first, then schematic/BOM/models.
4. **Re-verify only what the impact list names**: `ledger_check.py`, the affected analyses,
   the affected checklist sections. Whatever shows STALE belongs on the list. A changed limit, decision, area or policy value voids the
   design approval: show the person what changed, and record their new yes with `design_check.py --approve`. Say what was not re-run and why.
5. **Revision**: bump the revision (board, BOM, schematic) when the change is released, and save it under that name
   (`rev_tool.py save <x>`; a tag in git). `rev_tool.py diff <old>` lists the changed files: each needs an entry.
   Batch several changes into one revision when they are released together, each with its
   own entry. Removed designators are listed with their reason.
6. T1 changes stop here. If the impact list touches a T3 area (safety, high power, fast
   interfaces), escalate to the full review for that area.

## Red flags
- "While I'm in there, I'll also..." Each change gets its own entry and impact list.
- A changelog entry without a reason.
- A part swap without the selecting-components checks because "it's equivalent".
