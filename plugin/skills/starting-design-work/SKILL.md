---
name: starting-design-work
description: Use when a hardware plan has been approved and its first task is about to start, or before any design work that changes a board someone may already have ordered or released
---

# Starting Design Work

Two things go wrong when work starts straight away: the last good state is overwritten, so a half-finished
design is all anyone can order from, and a check that was already failing looks like something you broke.

**Core rule: SAVE THE STATE BEFORE THE WORK, THEN PROVE WHAT ALREADY PASSES, BEFORE THE FIRST TASK.**

## Steps
1. **How does this project keep revisions?** `../using-supercircuits/references/revisions.md`. Folders are the
   default. Use git only if the project is already in git. Do not set it up, or ask about it.
   Either way the design lives in **the person's own project folder**: `design/`, `hw/`, `analysis/` beside each other. Never in the
   folder of this plugin, and never pushed to its repository: `design_check.py` fails a design it finds there.
2. **Save the state before the work.**
   - **Folders**: `python3 <plugin>/scripts/rev_tool.py list`. If the project differs from the last saved revision, or
     nothing is saved, `save before-<topic>`. An empty project has nothing to save. Then work in the project folder.
   - **Git**: on a branch made for this work, or in a worktree your tool made, stay there. Otherwise
     `git switch -c design/<board>-<topic>`; never build on `main` without the person's yes. Uncommitted changes that
     are not yours stay where they are: list them and work in a worktree.
3. **Is someone else working on it?** Schematic and board files cannot be merged. Look for KiCad lock files
   (`~*.lck`), or in git for other open work on the same files (`git log --all --oneline -- '*.kicad_*'`). Say so if
   you find any, and do not edit those files.
4. **Starting check.** Run everything that exists, and write the result down:
   ```
   python3 <plugin>/scripts/release_check.py --root . --checks-only
   python3 <plugin>/scripts/kicad_netlist.py <board>.net check                       # if there is a schematic
   kicad-cli sch erc --severity-error --exit-code-violations <board>.kicad_sch        # KiCad 8+
   ```
   Put the counts under `## Starting check` at the top of `design/progress.md`. A new board has nothing
   to check: write "new board, nothing to check".
5. **Something already fails?** Record it as existing. If the plan depends on it, add a task for it before
   the ones that need it. If not, go on. It is not yours to fix silently, or to be blamed for later.

Report one line: "Saved as `before-new-sensor`. Starting check: 2 passing, 1 already failing (ledger: R12)."
Then go on to the plan: running-plans-with-subagents or executing-hardware-plans, as approved.

## Red flags
| Thought | Reality |
|---|---|
| "There's no git, I'll set it up" | They did not ask for it. Save a revision folder. |
| "It's a small change, no need to save first" | Then nobody can get back to the board that worked. |
| "I'll tidy their unfinished files first" | They are not yours. Leave them. |
| "ERC was failing anyway" | Then write down which ones, now. |
