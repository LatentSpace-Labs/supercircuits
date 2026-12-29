---
name: running-design-reviews
description: Use when a schematic, placement, layout, DFM/DFA/DFT, compliance or firmware pin map review is due or asked for, and before work moves from one design stage to the next
---

# Running Design Reviews

You are the worst reviewer of a design you helped make: you read what you meant rather than what
is there, and you remember why each choice was right. Act as a reviewer who did not design it,
has the datasheets open, and is measured by what they find, not by how fast they sign.

**Iron law: AUTOMATED CHECKS CLEAN FIRST, THEN EVERY CHECKLIST ITEM ANSWERED WITH EVIDENCE, AND NO SILENT FIXES.**

## Review stages

| Review | When | Checklist | Typical roles (`design/policy.toml` [review.roles]) |
|---|---|---|---|
| Architecture | Before part selection | requirements, approach, blocks, budgets, stress, risk list (`design/design.md`, `design_check.py`) | design EE, system owner, firmware, mechanical |
| Schematic | Before layout starts | `references/schematic-checklist.md` | design EE, second EE, firmware (pin map) |
| Placement | After placement, before routing | `references/layout-checklist.md` (placement, mechanical, thermal) | PCB designer, design EE, mechanical |
| Layout | Before release | `references/layout-checklist.md` | PCB designer, design EE, SI/PI or power owner for T3 |
| DFx | Before release, with the fab and assembler | `references/dfx-checklist.md` | PCB designer, CM/fab DFM contact, test engineer |
| Compliance | Schematic and layout stages | `references/compliance-checklist.md` | compliance owner |

## Process

1. **Baseline.** Review a saved state, not moving files: a saved revision or step, or a tag in a project that
   uses git. Note its name in the review file `design/reviews/<stage>-<rev>.md` (template `templates/review.md`).
2. **Automated checks first**, and paste their summaries:
   - ERC (`kicad-cli sch erc --severity-error --exit-code-violations`, KiCad 8 or newer, or the EDA/MCP equivalent) for schematic reviews
   - DRC with the fab's rule set (`kicad-cli pcb drc --schematic-parity --exit-code-violations`)
     for layout reviews
   - `kicad_netlist.py <board>.net check` on the exported netlist (one-node nets, duplicate
     references, parts with no MPN, power nets that reach one part), and `sch_tool.py check` against `design/connections.toml` if
     that table exists, then
     `kicad_netlist.py <board>.net bom -o bom.csv` so the ledger is checked against the
     schematic, not a hand-kept BOM (see using-supercircuits `references/environments.md` for the
     export commands and the OrCAD path)
   - `ledger_check.py --bom ... --ledger ... --policy ...`
   A check that could not run (no KiCad, or one too old) is reported as not run, never as clean.
   Without `--exit-code-violations` KiCad exits 0 even when it finds errors.
   Each remaining violation is fixed or waived in the review file with a reason and a name.
3. **Checklist.** Work through the stage checklist. Every item is answered: OK (with what was
   checked), finding, or N/A (with why). For each IC, compare every pin against the datasheet;
   do not skim.
4. **Findings** are recorded, not fixed silently:
   `ID | severity (Blocker / Major / Minor / Question) | ref or net | evidence (datasheet page,
   analysis report, screenshot) | proposed fix | owner | status`. The status is one word: open, or closed, fixed,
   resolved, waived, accepted, done. The release check counts anything else, such as "to be fixed", as open.
   Blockers stop the next stage. Fix what has one clear fix that stays inside the spec (as a
   recorded finding), and re-review it. Every finding goes through receiving-design-reviews before
   anything changes. Bring the human the Majors that need a trade-off, all
   together, each with your recommendation.
5. **Independent review** (T3, or when policy says so): in Claude Code, dispatch a fresh
   subagent, in the background with 10 minutes, with `references/reviewer-prompt.md`, the exports and the spec, but not your own
   conclusions. In chat, do a second pass that starts from the checklist, not from your notes.
   Missing exports (no netlist, no layout) do not cancel it: run it on what exists (BOM, ledger,
   models, spec) and record in the review file what it could not cover. Re-run it when the
   missing exports arrive. If no subagent can be dispatched, do the checklist-first second pass
   now rather than leaving the independent review open.
6. **Sign-off.** The roles in the table sign in the review file. Findings closed or accepted.
   `Kind` says who looked: author, AI or engineer. Your own review is AI, whatever role you played. The release note repeats it.
   Re-review only what changed after a fix, and say so.

## Red flags

- Reviewing your own design and finding nothing: re-run step 5.
- "ERC errors are just noise": each one is fixed or waived in writing.
- Reviewing from memory of the design instead of the exported netlist, BOM and layout.
- A fix applied during review without a finding: the next reviewer cannot see why it changed.
