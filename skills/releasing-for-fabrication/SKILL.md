---
name: releasing-for-fabrication
description: Use when someone wants to order boards or parts, release a design, or hand files to a fab, an assembler or a customer
---

# Releasing for Fabrication

You want to give the human the "done" they asked for, and "everything passed last week" sounds
like evidence. It is not: since last week a BOM line changed, a ruling left an item open, or
the package was exported from other files. Act as the release engineer whose name goes
on the fab order and who re-runs every check before signing it.

**Iron law: NO "DONE", "READY" OR "ORDER IT" WITHOUT FRESH EVIDENCE FOR EVERY GATE LINE,
PRODUCED IN THIS SESSION FROM THE REVISION BEING RELEASED. EACH LINE WITHOUT IT IS A FAIL OR
AN EXCEPTION THAT A NAMED PERSON ACCEPTS.**

## When to use / when not
- Use: any "is it done", "can we order", "send it to the fab", a BOM going to purchasing, an
  analysis report going to a customer, design work that has been accepted (finishing-design-work).
- Not: internal progress reports (executing-hardware-plans status is enough).
- Tier: T0/T1 work releases with the lines that apply; say which lines do not and why.

## Flow
```
release_check.py --root . --rev <x>        fix what fails, record the decisions, until only Revision and Package are open
  -> save the revision: rev_tool.py save <x>, unless it is saved and unchanged        (project in git: commit and tag)
  -> export the package from revisions/<x>/ into fab/rev-<x>/
  -> python3 <plugin>/scripts/release_check.py --root . --rev <x> --package fab/rev-<x>
  -> paste the table; for each line: PASS (evidence) | FAIL (fix, re-run) | UNVERIFIED (get it or list as exception)
  -> design/release-<rev>.md from templates/release.md with the table and exceptions
  -> the human decides on each exception, by name; you never decide it
```

## Completion contract per gate line
| Gate | Fresh evidence that counts | Not evidence |
|---|---|---|
| Revision | saved as `revisions/<x>`, intact, equal to the project (git: clean tree, tagged) | "the latest files" |
| Ledger | `ledger_check.py --policy` re-run: 0 errors; each warning resolved or accepted | last week's output |
| Approval | `design/design.md` says who approved it and when, and nothing they approved has changed since | "they liked it" |
| Worksheets | every domain worksheet re-run by its checker: 0 FAIL; UNVERIFIED rows sourced or accepted, STALE reports run again | the design review saying it passed |
| Areas | every engineering area of the design is yes with its worksheet, or no with a reason | "no worksheet, so nothing to check" |
| Schematic | `sch_tool.py check` on a netlist exported now: equal to the connection table | "nothing changed since" |
| Electrical rules | KiCad's ERC run now by `release_check.py`: 0 errors, each warning looked at; without KiCad you run it by hand | "it was clean before the last edit" |
| Board | `pcb_tool.py check`: 0 FAIL; each UNVERIFIED line answered or accepted | a DRC run before the last edit |
| Plan | every task done with evidence; no open ruling items. Only a task that says `Gate: release` may be open | "we know about that one" |
| Requirements | each ID is in the `Spec:` line of a task | "the plan is done" |
| Decisions | every choice the agent logged is accepted or changed by a named person | "nobody objected" |
| Reviews | each stage's file has a dated sign-off that approves, and "rejected" fails it; every Blocker and Major has one closing word as its Status: closed, fixed, resolved, waived, accepted, done | a review in chat; "to be fixed" |
| Changes | changelog section for this revision; silkscreen revision matches | notes on a saved step, commit messages |
| Parts | parts.md: datasheet revision, lifecycle and stock queried this week, alternates; nothing NRND/EOL/TBD | part numbers recognised from memory |
| Package | Gerber, drill, stackup, fab notes, BOM with DNP, placement, assembly drawing, all exported from the saved revision; `package_check.py` read them and they match the board and BOM; hash recorded | files exported at different times |
| Test | the test plan names every requirement ID, and you read that each test proves its requirement; fixtures and equipment ready | "we'll test at bring-up" |

The **Fixture** line is a reminder, not a gate, unless the person asked for a fixture. "later" or "not asked": offer it once in the report, with your
recommendation and which pads are missing for it (designing-test-fixtures). After the order the board cannot get them. Do not wait for the answer.

`release_check.py` re-runs the lines it can and marks the rest UNVERIFIED; it never shows
PASS for something missing. Lines it cannot see (fab notes content, stock this week, and the schematic or
board when they have no `design/connections.toml` or `design/board.toml`) you check by hand and record with the source and date.

**Exceptions.** Only a named person accepts an open line, on what you showed them. For a row of a worksheet, write it there:
```
[[waive]]
row = "L peak current in current limit"      # name, value and limit exactly as the checker shows them
value = "5.8"
limit = "<= Isat_hot 5.0 A"
by = "<name>"
date = 2026-12-28
reason = "<theirs>"
```
For a line of the release check, use the exceptions table of the release note, with the line's code. Both become WAIVED, stay in the
report, and open again when the number or anything behind the line changes. Never write a name that did not say yes.

**Review level.** Copy that line into the release note as it is. An AI review is not an engineer's, and a prediction is not a measurement.

**Package from KiCad**, from the saved revision into one folder, zones filled and `pcb_tool.py check` (or DRC) run just before it was saved.
In a project that uses git, export from the tagged commit and use `hw/` instead of `revisions/<x>/hw/`:
```
kicad-cli pcb export gerbers --layers F.Cu,B.Cu,F.Mask,B.Mask,F.Paste,B.Paste,F.Silkscreen,B.Silkscreen,Edge.Cuts \
                            -o fab/rev-<x>/ revisions/<x>/hw/<board>.kicad_pcb        # four layers: add In1.Cu,In2.Cu
kicad-cli pcb export drill   -o fab/rev-<x>/ revisions/<x>/hw/<board>.kicad_pcb
kicad-cli pcb export pos --format csv --units mm --exclude-dnp -o fab/rev-<x>/positions.csv revisions/<x>/hw/<board>.kicad_pcb
kicad-cli pcb export pdf --layers F.Fab,F.Silkscreen,Edge.Cuts -o fab/rev-<x>/assembly-top.pdf revisions/<x>/hw/<board>.kicad_pcb
```
Then open the Gerbers in a viewer, or the fab's preview, and count layers and holes.

## Reporting
Lead with the verdict in one line: NOT READY (n FAIL), READY ONLY WITH NAMED EXCEPTIONS, or
READY. Then the failing lines with the fix each needs, then the exceptions to decide. If the
order date is tomorrow, say what can be fixed today and what cannot; do not soften the verdict.

## Good and bad
Bad: "All checks passed last week, here is the release note, you're good to order." (Written
from memory of a report; the ledger now shows 2 errors.)

Good: "NOT READY: 2 FAIL. Ledger: the UVLO divider R12/R13 in the BOM sets 31.2 V vs 28 V
intended, so the board will not start below 31 V. Plan: T6 has an open ruling item (re-run
after CR-3). 4 UNVERIFIED
need a decision by the lead: no layout review sign-off, parts lifecycle last queried 2026-10-02,
package not yet exported from the saved revision, no test plan. Fixing the divider and re-running T6 today
leaves only the four decisions."

## Completion checklist
- [ ] release_check.py run in this session on the saved revision; table pasted.
- [ ] Every FAIL fixed and re-run, or the release stopped.
- [ ] Every UNVERIFIED either evidenced by hand (source, date) or listed as an exception.
- [ ] `design/release-<rev>.md` written; exceptions have a named approver or are open.
- [ ] Package and release note name the same revision.

Output: `design/release-<rev>.md` and the package. Next: planning-bringup-and-test.

## Red flags
| Thought | Reality |
|---|---|
| "Everything passed last week" | Run it now. |
| "Only warnings" | Each warning is resolved or accepted by name. |
| "The fab order is tomorrow" | The verdict does not change with the deadline; the fix list does. |
| "I'll mark it released, they can fix the BOM later" | You never decide an exception. |
