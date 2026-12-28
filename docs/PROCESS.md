# Supercircuits process reference

Version 0.32.0 (beta), 2026-12-28. A formatted version of this document is in [process-guide.html](process-guide.html).

Supercircuits is a set of 34 agent skills and 24 command-line tools for electronics design. It applies a stage-gated process: an engineer approves the architecture, the design and the plan, the agent executes the plan against machine-run checks, and an engineer decides disposition and release.

```mermaid
flowchart LR
  S1[Requirements and concept] --> G1{{G1 Architecture}} --> S2[Design definition] --> G2{{G2 Design}} --> S3[Planning] --> G3{{G3 Plan}}
  G3 --> S4[Execution] --> G4{{G4 Disposition}} --> S5[Release] --> G5{{G5 Release}} --> S6[Bring-up and test]
```

Hexagons are approvals by an engineer. Between G3 and G4 the agent works without intervention unless an escalation condition applies.

## Process stages

| Stage | Skill | Input | Output | Exit criterion |
|---|---|---|---|---|
| 1. Requirements and concept | brainstorming-hardware | Request, existing designs, constraints | Candidate architectures scored against the driving requirements, with a recommendation | An architecture has been selected (G1) |
| 2. Design definition | brainstorming-hardware | Selected architecture | `design/design.md` | Every requirement has an ID, a limit, a rationale and a verification method; `design_check.py`: 0 FAIL; cold-read review closed (T2, T3); design approved (G2) |
| 3. Planning | writing-hardware-plans | Approved design | `design/plan.md` | `plan_tool.py lint`: 0 errors, no requirement without a task; `scan`: 0 conflicts; plan and execution mode approved (G3) |
| 4. Execution | starting-design-work, running-plans-with-subagents or executing-hardware-plans, domain skills | Approved plan | Parts, worksheets, analyses, schematic, layout constraints, board and review records | Every task done, ruled, replaced or held; final independent review closed; disposition chosen (G4) |
| 5. Release | releasing-for-fabrication | Saved revision, fabrication package | `design/release-<rev>.md` | `release_check.py`: 0 FAIL; each UNVERIFIED line evidenced or accepted by a named person (G5) |
| 6. Bring-up and test | planning-bringup-and-test | Assembled boards, test plan | `test/` records, measured against predicted | Every requirement verified by test has a recorded result |

## Approval gates

Approval covers only the material presented at the gate. No part is ordered before G5. If the engineer asked for a finished design and cannot be reached, the agent may select the architecture itself: the design stays marked as not approved, the selection heads the list of open decisions, and the release gate fails until G1 to G3 are given.

| Gate | Decision | Presented to the engineer | Recorded in |
|---|---|---|---|
| G1 | Architecture selection | Two or three alternatives, including buying or not building where credible, each scored against every requirement that separates them, with the basis of each value and every missed limit named; a recommendation | `design/design.md` |
| G2 | Design approval | One design document: the decisions to take with the consequence of each alternative, requirements with rationale and current estimate, operation of each block, budgets, stress; every assumption the agent made; items that could not be verified | Name and date in `design/design.md` |
| G3 | Plan approval | Task list in risk order; decisions foreseen, each with a recommendation and the cost of being wrong; proposed execution mode | Status line of `design/plan.md` |
| G4 | Disposition | Open holds, results against limits, the complete decision log, unverified values. Options: accept as a revision, send for review first, or leave open | `design/progress.md` |
| G5 | Release for fabrication | The release gate table and proposed exceptions | `design/release-<rev>.md` |

## Risk tiers

The agent states the tier before starting. Where two tiers apply, the higher one governs. `design/policy.toml` can override these definitions.

| Tier | Scope | Process applied |
|---|---|---|
| T0 | Question, estimate or explanation | None. Estimates are labelled; no files are written. |
| T1 | Minor change to a verified design | managing-design-changes: impact list, affected checks re-run, matching review checklist. |
| T2 | New circuit block or board | All stages and gates. |
| T3 | Safety-critical; mains or above 60 V; high power or pulsed current; above 1 GHz or 1 Gb/s; regulated product | T2, plus extracted layout parasitics, an independent review at each stage, and a bring-up plan before release. |

## Task execution

### Task definition

The plan is a set of tasks with explicit dependencies. Each task record contains the following fields.

| Field | Content | Use |
|---|---|---|
| Spec | Requirement IDs the task satisfies | Required |
| Inputs | Documents and datasheets needed | Required |
| Output | Files the task writes | Required |
| Verification | Pass criterion, stated as a limit, count or named sign-off | Required |
| Blocks | Dependent task IDs | Required |
| Check | One command, run by `plan_tool.py done`. The plugin's own checks run without a shell; any other command needs `trust` once | For any task that can be checked by script |
| Expect | Text the check output must contain | Optional |
| Consumes, Produces | Named ledger values passed between tasks; compared by `scan` | Recommended |
| Skill, If it fails | Governing skill; fallback options in order | Recommended |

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

### Task states

`plan_tool.py` is the only writer of task state. `done` executes the check command, stores its output in `design/work/`, and refuses to close the task on failure. A command that is not one of the plugin's own checks runs only after a named person has trusted the project folder on that computer (`plan_tool.py trust`), because a plan can come from somebody else.

| State | Condition | Successors |
|---|---|---|
| done | The check reports no FAIL or ERROR rows and contains the `Expect` text. Each UNVERIFIED row is named with its reason (`--unverified`) and stays open for release. Limits outside the check need stated evidence. | Released |
| at risk | Work continues on a stopped task while a ruling is open (`risk`), where nothing irreversible follows. Not accepted as done by the release check. | Released, marked at risk |
| stopped | A check fails after the permitted alternatives, an input is missing or has changed, the plan is wrong, or the next step is irreversible. | Held |
| ruled | A named person accepts a stopped task. Open items are recorded and must close before release. The tool rejects an agent as the approver. | Released |
| replaced | A different task takes over the same requirement IDs. | Wait for the replacement |

### Agent authority

| Action | Condition | Procedure |
|---|---|---|
| Decide | Several options satisfy the verification, or the specification settles an ambiguity | Select one, log the rationale and the cost of reversal with `plan_tool.py decide`, and continue |
| Retry | The check fails or a value has no source | Evaluate up to three alternatives against the same criterion |
| Hold | Alternatives are exhausted, or an escalation condition applies | Stop the task with a recommendation; continue with independent tasks |

### Escalation conditions

The agent holds the affected task and requests a decision only for:

1. An irreversible action: ordering, releasing files, applying power, deleting work.
2. Relaxing a safety limit, or a hazard the design does not address.
3. A change to a requirement, a policy or an engineer's earlier decision, or acceptance of a failed check.
4. A plan so deficient that no way forward is supported by the specification.

### Execution modes

| Mode | Skill | Suited to | Method |
|---|---|---|---|
| Subagents | running-plans-with-subagents | New boards and plans with separable tasks | Engineers run in the background with a time budget: 10 minutes by default, a first number within 5. Independent reviewers are assigned to the highest-risk tasks, the schematic, the layout and the complete change; other tasks close on their check. Up to five correction rounds, then the coordinator rules on each open finding. Research may run in parallel; tasks that set design values run in sequence. The coordinator remains available to the engineer throughout. |
| Single session | executing-hardware-plans | Short or tightly coupled plans, or no subagent support | Tasks run in sequence with one final independent review. |

### Model allocation

Tiers are relative to the models available in the environment.

| Tier | Assigned work |
|---|---|
| Strongest | Control loops, high-voltage and pulsed stages, T3 task reviews, correction rounds 4 and 5, final review |
| Standard | Part research, datasheet extraction, worksheets, most task reviews |
| Fast | Mechanical transformation of exact inputs. Not used for datasheet limits or safety values |

## Verification tools

Each domain worksheet is a TOML file evaluated by a dedicated checker at worst-case corners against `design/policy.toml`. Input values need a cited source. A missing value is never taken as zero: its row is UNVERIFIED, and so is a default used in its place. A key that the checker does not read is rejected with the nearest known name, so a misspelled value cannot drop out of a result. A value that is not possible, such as a negative current or an efficiency above 1, is rejected too. A project file named as a source has to exist, hold the value and be no older than its recorded inputs. The tools require Python 3.11 or later and no third-party packages.

| Result | Meaning |
|---|---|
| PASS | Every input is sourced and the limit is met at the worst corner. |
| FAIL | The limit is not met. The task cannot be completed. |
| UNVERIFIED | An input is missing or has no source, or the tool could not run. It is not a pass. |
| STALE | The report behind a value is older than its inputs. Run the analysis again. |
| WAIVED | A named person accepted this row at the value it has. It opens again when the value or limit changes. |
| NOT APPLICABLE | The design says why this area does not apply. |

| Tool | Input | Evaluates | Outside its scope |
|---|---|---|---|
| `converter_check.py` | `design/converters/<rail>.toml` | Whether the stage can make its output at all (input against output, duty and minimum times); then buck and boost stages in CCM and flyback stages at worst-case input, inductance and current limit; pole, zero and crossover placement | Phase and gain margin |
| `gate_drive_check.py` | `design/drives/<stage>.toml` | Gate loop, Miller-induced turn-on, bootstrap droop, pulsed-current stage by its type of current control | Vgs at the device pins |
| `hv_emc_check.py` | `design/hv-emc.toml` | Creepage and clearance against entered limits, altitude factor, resistor strings, input filter, emission estimates | Which standard applies |
| `protection_check.py` | `design/protection.toml` | Clamps, fuses, surge stoppers and ESD paths against each stated threat | Test levels |
| `analog_check.py` | `design/analog/<channel>.toml` | Error budget, SAR ADC drive, transimpedance stability, range | Sensor behaviour |
| `mcu_check.py` | `design/mcu.toml` | Crystal gain margin, supervisor window, watchdog timing, rail sequencing | Pin assignment |
| `interface_check.py` | `design/interfaces.toml` | RS-485 and CAN loading and bias, synchronous link timing, contact current | Compliance testing |
| `pdn_check.py` | `design/pdn/<rail>.toml` | Rail impedance against target, using effective capacitance and mounted ESL | Plane resonance |
| `operation_check.py` | `design/operation.toml` | Every state answers every event, hazardous outputs at reset and after uncommanded events, reaction times, setting ranges, memory wear, register map, bus time; writes the tables of `design/operation.md` | Whether the behaviour is the wanted one |
| `enclosure_check.py` | `design/enclosure.toml` | Fit with tolerances, live parts to metal, cable room, openings against parts, IP rating of each opening, bonding; draws SVG and DXF drilling sheets | Strength, required spacing |
| `thermal_check.py` | `design/thermal.toml` | Heat balance, sealed box, baseplate, shared board or open air; junction, module derating, capacitor life and touch temperature at the highest ambient | Local hot spots on the board |
| `fixture_check.py` | `design/fixture.toml`, KiCad board | Optional test fixture. Probe access per net and side, pad size against position errors, spacing, tooling holes and keying; stroke, clamp force, board bending estimate, probe current, safety provisions, step order and limits against measuring error; draws probe and press plates | Part heights; whether a limit catches its fault; measured strain |
| `fixture_run.py` | `design/fixture.toml` | Executes the test steps on one board through PyVISA, or simulated; switches supplies off however the run ends; one record per run | Correctness of instrument commands. Not a safety device |
| `design_check.py` | `design/design.md` | Completeness for approval: sections by tier, a limit, rationale and verification method per requirement, approaches scored against requirements, owner and consequence per decision, engineering areas settled, undefined IDs; ties an approval to what was approved | Whether a rationale or estimate is correct |
| `ledger_check.py` | `design/ledger.toml`, BOM | BOM consistency, networks, shared values, derating against policy | Whether a source was read correctly |
| `evidence.py` | Reports, ledger | Records what a report was made from; shows which reports are older than their inputs | Whether the analysis is right |
| `kicad_netlist.py` | KiCad netlist | Shorted and single-node nets, duplicate references, missing MPNs; exports the BOM | Circuit function |
| `sch_tool.py` | `design/connections.toml` | Generates the KiCad schematic, one wired sheet with notes per block; compares its netlist with the connection table pin by pin | Whether the table matches the datasheet |
| `sch_doc.py` | `docs/schematic.md` | Builds the schematic document (HTML and PDF): sheets with notes, sequences, timing diagrams, states, faults, results, bench list; checks sections, designators and the stated basis of each diagram | Whether an explanation is correct |
| `pcb_tool.py` | `design/board.toml` | Generates the KiCad board: outline, fab rules, placement, copper, silkscreen; runs an external autorouter; checks the finished board against KiCad DRC, the netlist, the distance constraints, the inductance of fast loops, track widths and the silkscreen rules | Footprint against the part drawing, connector orientation, placement quality, zone necks |
| `rev_tool.py` | Project folder | Saves revisions and steps as folders with checksums; compares and restores them. For projects without git | Merging two people's edits |
| `doc_check.py` | `docs/*.md` | Citation tags and values against the specification, ledger and reports | Prose |
| `release_check.py` | Whole project | Revision, design approval unchanged since, ledger, worksheets, engineering areas, schematic and board against their tables, KiCad's electrical rules check, plan, decisions, reviews, changes, parts, package, requirement IDs named in the test plan | Fab notes, stackup |
| `package_check.py` | Fabrication folder, KiCad board, BOM | Gerber, drill, parts and placement files are readable; layers, outline, hole count and parts equal the board and the BOM | Copper shapes; the fab's own rules |

## Skill reference

Skills load automatically when their conditions apply. The governing requirement is the rule the agent may not bypass.

### Process

| Skill | Applies to | Governing requirement |
|---|---|---|
| [using-supercircuits](../skills/using-supercircuits/SKILL.md) | Any electronics work; loaded at session start | Select the governing skill before replying, asking or reading files |
| [brainstorming-hardware](../skills/brainstorming-hardware/SKILL.md) | New board, block or feature | No part, schematic, simulation or plan before an architecture is selected and the written design is approved |
| [writing-hardware-plans](../skills/writing-hardware-plans/SKILL.md) | Approved design without a plan; remaining work altered | Every task states its proof, with the limit, before it starts |
| [starting-design-work](../skills/starting-design-work/SKILL.md) | Plan approved, first task about to start | Save the state before the work and record the starting check results |
| [running-plans-with-subagents](../skills/running-plans-with-subagents/SKILL.md) | Plan execution with subagents | Workers run in the background with a time budget; independent review of high-risk tasks, schematic, layout and the whole; only the coordinator writes shared records |
| [executing-hardware-plans](../skills/executing-hardware-plans/SKILL.md) | Plan execution or resumption in one session | A task closes only through `plan_tool.py done` |
| [verifying-before-done](../skills/verifying-before-done/SKILL.md) | Any claim of completion or correctness | No claim without a check run on the current files |
| [receiving-design-reviews](../skills/receiving-design-reviews/SKILL.md) | Review findings received | Verify each finding against datasheet, specification and design before acting |
| [finishing-design-work](../skills/finishing-design-work/SKILL.md) | All tasks done or held | List every decision, hold and unverified value before offering disposition |
| [diagnosing-pcb-sessions](../skills/diagnosing-pcb-sessions/SKILL.md) | A session needs a post-mortem | Every finding cites its source line; every number is counted |

### Design engineering

| Skill | Applies to | Governing requirement |
|---|---|---|
| [selecting-components](../skills/selecting-components/SKILL.md) | Part selection, substitution or second source | Datasheet, derating, lifecycle and stock checked before a part enters the BOM |
| [design-ledger](../skills/design-ledger/SKILL.md) | A value shared by two artifacts | Shared values live in the ledger; the checker proves agreement |
| [verifying-by-analysis](../skills/verifying-by-analysis/SKILL.md) | Any calculation or simulation that will be relied on | Limit and prediction written first; model validated on a known case; each metric shown to fail |
| [capturing-schematics](../skills/capturing-schematics/SKILL.md) | Schematic capture or comparison | Every pin tabulated from its datasheet before drawing; netlist must match the table |
| [layout-for-performance](../skills/layout-for-performance/SKILL.md) | Placement, routing, stackup, parasitic extraction | Every assumed parasitic becomes a constraint, then an extracted value |
| [laying-out-boards](../skills/laying-out-boards/SKILL.md) | Board placement, routing, silkscreen; checking a supplied board | Every layout decision tabulated before copper is drawn; board check at 0 FAIL and both sides inspected |
| [managing-design-changes](../skills/managing-design-changes/SKILL.md) | Any change after a baseline | Impact list first; affected checks re-run before a new revision |

### Circuit domains

| Skill | Applies to | Governing requirement |
|---|---|---|
| [designing-power-converters](../skills/designing-power-converters/SKILL.md) | DC-DC converter stages | No value in the schematic with a FAIL or an undeclared UNVERIFIED row |
| [designing-gate-drive-and-pulsed-current](../skills/designing-gate-drive-and-pulsed-current/SKILL.md) | Gate drives and pulsed-current stages | Device data from datasheets; every assumed inductance is a layout constraint with a measurement |
| [designing-for-high-voltage-and-emc](../skills/designing-for-high-voltage-and-emc/SKILL.md) | Above about 60 V, isolation, EMC requirements | Limits cite the standard, edition and table; estimated emissions are not margin |
| [designing-input-protection](../skills/designing-input-protection/SKILL.md) | Power inputs and external ports | Every threat cites clause, level and source impedance; a part substitution is requalified |
| [designing-analog-front-ends](../skills/designing-analog-front-ends/SKILL.md) | Sensing, amplification, references, ADC inputs | Every error term is sourced; calibration does not remove drift |
| [designing-processor-support-circuits](../skills/designing-processor-support-circuits/SKILL.md) | Clock, reset, sequencing, straps, pin map | Every limit cites the device part number and datasheet revision |
| [defining-firmware-and-operation](../skills/defining-firmware-and-operation/SKILL.md) | Operating states, faults, settings, protocol, firmware brief | Every state answers every event before the description leaves the project |
| [designing-enclosures](../skills/designing-enclosures/SKILL.md) | Box, cutouts, sealing, earthing, drilling drawings | No box ordered or hole drilled before the fit check has no open row |
| [designing-heat-paths](../skills/designing-heat-paths/SKILL.md) | Heatsink, sealed box, baseplate, touch temperature | A hand calculation passes only with the policy margin left; every watt has a path |
| [designing-test-fixtures](../skills/designing-test-fixtures/SKILL.md) | Optional, on the engineer's request: probes, plates, end-of-line test steps, proving the fixture | Offered with a recommendation, built only after a yes; probe access checked before the board is ordered |
| [designing-interfaces-and-connectors](../skills/designing-interfaces-and-connectors/SKILL.md) | Off-board and board-to-board links | Both ends and the cable are defined before a decision |
| [designing-power-distribution](../skills/designing-power-distribution/SKILL.md) | Decoupling, planes, grounding | Capacitance entered at DC bias; assumed mounted ESL is a layout constraint |

### Review, release and test

| Skill | Applies to | Governing requirement |
|---|---|---|
| [running-design-reviews](../skills/running-design-reviews/SKILL.md) | Architecture, schematic, layout, DFx or compliance review | Automated checks clean first; every checklist item answered with evidence |
| [documenting-the-design](../skills/documenting-the-design/SKILL.md) | ICD, design description, VCRM, CDRL deliverables | Every value carries a citation; the document names its baseline |
| [releasing-for-fabrication](../skills/releasing-for-fabrication/SKILL.md) | Order, release or hand-off | Fresh evidence for every gate line, or an exception by a named person |
| [planning-bringup-and-test](../skills/planning-bringup-and-test/SKILL.md) | Test planning, bring-up, EVT, DVT, PVT | Every requirement has a test, limit, setup and predicted value before boards arrive |
| [debugging-hardware](../skills/debugging-hardware/SKILL.md) | Measurement or analysis disagrees with prediction | No part swap, rework or model change before the root cause is evidenced |

## Design records

The project folder is the system of record. A new session resumes from these files, not from conversation history. Released states are full copies in `revisions/`, with a checksum per file. Git is optional: in a project that uses it, commits and tags take the place of `revisions/`.

| File | Content | Maintained by |
|---|---|---|
| `design/policy.toml` | Derating profile, thresholds, review roles, tier definitions | Engineering team; the agent proposes changes only |
| `design/design.md` | Purpose, goals, alternatives, selected architecture, decision ownership | brainstorming-hardware |
| `design/plan.md` | Tasks and dependencies | writing-hardware-plans |
| `design/progress.md` | Append-only record of evidence, stops, decisions and rulings | `plan_tool.py` |
| `design/ledger.toml` | Shared values with sources | design-ledger |
| `design/parts.md` | Selected parts, datasheet revision, lifecycle, alternates | selecting-components |
| `design/connections.toml` | Parts, pins and nets | capturing-schematics |
| `design/layout-constraints.md` | Numbered placement and routing constraints | layout-for-performance |
| `design/board.toml, placement.toml` | Outline, fab limits, net classes, placement, distances, labels | laying-out-boards |
| `design/fixture.toml, test/fixture/` | Optional: probes, steps and limits; plate drawings, wiring list, proof | designing-test-fixtures |
| `design/reviews/` | Findings, severities and sign-offs | running-design-reviews |
| `analysis/, test/, docs/` | Models and reports; test plan and results; controlled documents | Respective skills |

## Commands

Scripts are in `<plugin>/scripts/` and are run with `python3` from the project root. `--help` gives full usage.

### Plan

```
plan_tool.py lint                     # structure and pass criteria
plan_tool.py scan                     # file and value conflicts between tasks
plan_tool.py status                   # task states, open items, decisions awaiting review
plan_tool.py trust --by "J. Smith"    # this project's own commands may run on this computer
plan_tool.py start T4
plan_tool.py done T4 --evidence "footprint checked against drawing, p.12"
plan_tool.py stop T6 --kind verification --reason "margin 3 dB, limit 6 dB"
plan_tool.py rule T6 --by "J. Smith" --decision "accept for rev A" --open "CR-7 adds damping"
plan_tool.py replace T2 --with T15 --reason "switch moved to the high side"
plan_tool.py decide T4 --decision "Q1 = <MPN>" --why "..." --if-wrong "..."
plan_tool.py review D1 --by "J. Smith" --outcome accepted
plan_tool.py finish                   # closeout report
```

### Schematic

```
sch_tool.py lint  design/connections.toml
sch_tool.py build design/connections.toml -o hw/board.kicad_sch
kicad-cli sch export netlist --format kicadsexpr -o hw/board.net hw/board.kicad_sch
sch_tool.py check design/connections.toml hw/board.net
sch_doc.py check docs/schematic.md && sch_doc.py build docs/schematic.md
kicad-cli sch erc --severity-error --exit-code-violations hw/board.kicad_sch
```

### Board

```
pcb_tool.py sizes design/board.toml           # part sizes by region
pcb_tool.py lint  design/board.toml
pcb_tool.py place design/board.toml           # writes design/placement.toml
pcb_tool.py build design/board.toml           # board, rules, silkscreen
pcb_tool.py route design/board.toml           # autorouter, stitching, zone fill
pcb_tool.py loop  design/board.toml           # inductance of each fast loop, from the copper
pcb_tool.py check design/board.toml           # DRC, schematic match, constraints, silkscreen
```

### Revisions

```
rev_tool.py save T4 --step                          # undo point after a task
rev_tool.py save B --note "to the fab"              # revisions/B/
rev_tool.py list | diff B | restore T3
```

### Release

```
release_check.py --root . --checks-only            # ledger, worksheets, schematic, electrical rules, board
release_check.py --root . --rev B --package fab/rev-B
```

## Validation status

| Scope | Evidence to date |
|---|---|
| Requirements to reviewed schematic | One complete run on a made-up 24 V controller: 123 parts, 323 pins matching the connection table, 0 ERC errors (KiCad 10.0.9). Independent review: no wiring errors, three Major findings, two of which the run had already declared. Five process defects were corrected afterwards; the run was not repeated. |
| Requirements to routed board | One complete run on a made-up high-voltage supply: 222 parts, 556 pins matching the connection table, 0 ERC errors. Not a releasable design: open rulings and unverified values remain, and the routing needs a layout engineer. Its 22 findings led to version 0.25.0; the run has not been repeated with it. |
| Pulsed current stage | One run on a nanosecond pulse driver, requirements to schematic with simulation of the pulse stage. It exposed a rise-time check that passed designs that were too slow, corrected in version 0.26.0 and confirmed against ngspice. Nothing has been built. |
| Subagent execution | In the complete run, independent reviewers found real design faults, but the work was slow and one worker blocked the session. The background and time-budget scheme that replaced it has not yet been run on a plan. |
| Command-line tools | 511 unit tests. Those that need KiCad, ngspice or numpy are skipped where these are not installed; one of the two jobs on GitHub runs them all. |
| Board layout | A 13-part and a 123-part example, on two and four layers, taken from netlist to 0 violations in KiCad 10 DRC. No board has been fabricated. |
| Test fixture | Checked against one routed board. It found supply nets without a reachable pad and mounting holes that accept the board turned round. No fixture has been built or proven. |
| Release, bring-up | Not exercised end to end with the current process. |
| Hardware | No board has been built from this process as part of its validation. |

### Limitations

- Checkers evaluate the values they are given. They do not detect a transcription error in a rating; this is assigned to the independent reviewer.
- Generated schematics are drawn with wires, one figure per block and related figures on one sheet. They read well only if each block names its main path. Blocks above about 25 parts are dense, and a sheet may need rearranging to suit local drafting standards.
- ERC and DRC from the command line need KiCad 8 or later. A check that cannot run is reported as not run.
- Loop stability, EMC compliance and safety certification need vendor models, measurement or an accredited laboratory.
- The tools do not replace sign-off by a responsible engineer.
