# Standard task kinds and their verifications

Use these as starting points. Each row is usually one task; split further if one session
cannot finish it. `<plugin>` is the plugin root.

| Domain | Typical tasks | Skill | Usual verification |
|---|---|---|---|
| Standards | read the governing limits in the official copy, first task if any is UNVERIFIED | brainstorming-hardware `references/standards.md` | edition, notice, clause and page recorded; design.md limits agree |
| Requirements | pin an open spec number | brainstorming-hardware (`references/requirements.md`) | every affected REQ has a number, tolerance and method; signed by the lead |
| Budgets | refine a budget with real part values | brainstorming-hardware (`references/architecture-and-budgets.md`) | budget closes with margin >= policy at worst case |
| Ledger | create or update `design/ledger.toml` | design-ledger | `ledger_check.py` 0 errors |
| Parts | choose a part family; second source | selecting-components | parts.md row with datasheet rev, lifecycle, derated rating |
| Converters | power stage; magnetics; compensation; input filter | designing-power-converters | `converter_check.py` 0 FAIL, 0 UNVERIFIED; stability level per policy |
| Gate drive / pulsed | driver sizing; bootstrap; snubber; pulse energy | designing-gate-drive-and-pulsed-current | `gate_drive_check.py` 0 FAIL |
| HV / EMC | barrier creepage/clearance; HV strings; input filter attenuation | designing-for-high-voltage-and-emc | `hv_emc_check.py` 0 FAIL against the named standard and table |
| Protection | threat list; clamp; reverse blocker; fuse; ESD | designing-input-protection | `protection_check.py` 0 FAIL |
| Analog | error budget per channel; ADC drive; filter | designing-analog-front-ends | `analog_check.py` 0 FAIL; budget below spec |
| MCU support | clocks; supervisor; watchdog; sequencing | designing-processor-support-circuits | `mcu_check.py` 0 FAIL |
| Interfaces | bus loading; termination; connector contacts | designing-interfaces-and-connectors | `interface_check.py` 0 FAIL |
| PDN | rail decoupling; stackup for power | designing-power-distribution | `pdn_check.py` 0 FAIL over the band |
| Heat | balance and paths, before the box and the outline are settled; again with the real box and copper | designing-heat-paths | `thermal_check.py` 0 FAIL; rows inside the margin settled by simulation or mock-up |
| Enclosure | choose the box; board outline, holes, heights, connector edges; openings; drawings after layout | designing-enclosures | `enclosure_check.py check` 0 FAIL; 0 UNVERIFIED before anything is drilled |
| Operation | states and events; settings and memory; protocol; brief for the firmware developer | defining-firmware-and-operation | `operation_check.py` 0 FAIL; open questions each with a name |
| Analysis | worst-case, Monte Carlo | verifying-by-analysis | metric self-test passes; worst case inside spec |
| Schematic | connection table with block notes; capture, one task per sheet or block; whole-sheet ERC | capturing-schematics | `sch_tool.py check` 0 FAIL; every sheet looked at; `kicad_netlist.py check` 0 errors; ERC 0 violations (KiCad 8+) |
| Schematic document | sheets with notes, sequences, states, faults, results, bench list | capturing-schematics | `sch_doc.py check` 0 FAIL; the PDF read by a second reader |
| Layout constraints | constraints before placement; extraction after routing | layout-for-performance | every row of design/layout-constraints.md answered; analyses re-run with extracted values |
| Board | layout table with fab limits; placement; routing (say who: agent or layout engineer); silkscreen | laying-out-boards | `pcb_tool.py place` 0 FAIL and placement review; `pcb_tool.py check` 0 FAIL, both sides looked at |
| Test fixture (only if the person said yes) | steps and nets to reach, before placement; access on the finished layout, before the order; plates, wiring and dry run | designing-test-fixtures | `fixture_check.py access` 0 FAIL before release; `check` 0 FAIL, 0 UNVERIFIED before drilling |
| Reviews | schematic, layout, DFx | running-design-reviews | checklist complete; findings closed or ruled |
| Test | bring-up and verification plan | planning-bringup-and-test | each REQ has a test with a pass criterion |

## Sizing a task
- Too big: "Design the power supply", "Do the layout", "Thermal analysis". Each hides several
  decisions that can fail separately.
- Right: "Size Q1/Q2 and check Tj at 85 C, 36 V in", "Pick the clamp so V_clamp at 1 kV / 2 ohm
  stays under U1 abs-max x policy".
- Too small: "Look up RDS(on)". That is an input of a task, not a task.

## Ordering by risk
Rank by (chance the answer forces an architecture change) x (work it would throw away). Thermal
in sealed enclosures, surge clamps against controller abs-max, isolation distances, and loop
stability with real capacitors are usually first. Heat comes before the box, the box before the board's outline, and
operation before the schematic is signed: it finds missing inputs, sensors and independent cutouts. Schematic capture comes
after the values it draws are checked, block by block, so a late change redraws one block.

The release gate is not a plan task: the plan ends with a reviewed design
(finishing-design-work), and ordering is a person's step after it.
