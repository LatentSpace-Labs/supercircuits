# Supercircuits

**An AI agent can design electronics that looks right and is wrong. This makes it show its work, and checks it.**

A made-up fan controller, in [`examples/fan-controller`](examples/fan-controller/README.md). The parts list, the calculation and the
notes were each fine when they were written. Then one command compares them:

```
$ python3 scripts/ledger_check.py --bom examples/fan-controller/bom.csv \
      --ledger examples/fan-controller/ledger.toml --policy examples/fan-controller/policy.toml
ERROR  [param] adc_codes: model.py uses 4096, ledger says 16384 (-75.0 %; source: datasheet: EXM3214 (U3), ADC resolution)
ERROR  [network] sense: BOM builds 0.025 ohm from R1,R2,R3,R4, ledger intends 0.02 (R_sense), +25.0 %
...
2 error(s), 4 warning(s)
```

The board would limit its current at 8 A, and its own calculation says 10 A. Nobody typed a wrong number. Two files drifted apart.

Supercircuits is a plugin for Claude Code and claude.ai: 34 skills that tell the agent how an engineer works, and plain Python scripts
that decide whether the work passes. A result is PASS, FAIL or UNVERIFIED, and a value without a source is never a PASS. You pick the
approach, approve the design and the plan, and decide on the order. The scripts also run on their own, without an AI.

> **Beta. Every design needs sign-off by a qualified engineer.** No board has been built from this process as part of its
> validation, and no independent engineer has reviewed the skills yet. A check that shows 0 FAIL has judged only the values it was given.
> Be especially careful with high voltage, stored energy, lasers and anything that can hurt someone. What has and has not been
> tried: [VALIDATION.md](VALIDATION.md).

**Are you an electrical engineer?** Try to make a checker pass something that cannot work, and
[tell us](https://github.com/LatentSpace-Labs/supercircuits/issues/new/choose). It is the most useful thing anyone can do here, and it needs no code.

## What to ask for
Say it in your own words. The agent picks the skills, and how much process the job gets depends on its risk.

| You say | What happens | You get |
|---|---|---|
| "Is a 10 uF output capacitor enough here?" | An answer, no files. Numbers that are not from a datasheet are marked | An estimate you can check |
| "Swap Q2 for a part that is in stock" | A small change: what it affects, then only those checks again | A change record and the checks that were run |
| "We need a board that switches a 24 V pump" | Questions, two or three approaches scored, a design and a plan for you to approve, then the build | KiCad schematic and board, calculations, a list of open points |
| "Review this schematic before we order" | A review against checklists, findings with their evidence | A findings list with severities |
| "It resets when the motor starts" | A root cause first, then a fix | The measurement that shows the cause |
| "Can we order it?" | Every release check is run again, now | READY, or the lines that hold it |

Mains, more than 60 V, high power, pulsed current and anything that can hurt someone get an independent review at every stage.

## What it does not do
- **Firmware is specified, not written.** You get the states, faults, settings, registers and timing for a firmware developer. There is no driver code.
- **Power converters: buck, boost and flyback**, at their worst corners. It does not compute phase margin; that has to come from a vendor model, a
  simulation or a measurement. Resonant, bridge and power-factor stages and motor drives have no checker.
- **Layout is a starting point.** Boards are placed, routed with an outside autorouter and checked. A layout engineer has to look at
  anything fast, hot or high voltage.
- **It cannot catch a misread datasheet.** A wrong rating with a page number still looks like a sourced value. That is what the reviewer is for.
- **It certifies nothing**: not safety, not EMC.

Guide to the process and every skill: [docs/PROCESS.md](docs/PROCESS.md). What comes next: [ROADMAP.md](ROADMAP.md). The method is modelled on
[obra/superpowers](https://github.com/obra/superpowers) by Jesse Vincent, which does the same for software.

## Flow

```mermaid
---
config:
  flowchart:
    wrappingWidth: 420
    rankSpacing: 32
---
flowchart TB
  idea([Your idea]) --> brain["<b>brainstorming-hardware</b><br/>One question at a time, then 2-3 approaches<br/>scored against the limits"]
  brain --> g1{{"<b>YOU</b> pick an approach"}}
  g1 --> design["<b>brainstorming-hardware</b><br/>Writes design.md"]
  design --> g2{{"<b>YOU</b> approve the design"}}
  g2 --> plan["<b>writing-hardware-plans</b><br/>Small tasks, riskiest first,<br/>each with a check that can fail"]
  plan --> g3{{"<b>YOU</b> approve the plan and how to run it"}}
  g3 --> start

  start["<b>starting-design-work</b><br/>Saves the state, records what already passes"]
  start --> sub
  start --> one

  subgraph build [" "]
    sub["<b>running-plans-with-subagents</b><br/>Background engineers, fresh reviews"]
    one["<b>executing-hardware-plans</b><br/>One session, straight through"]
    sub --> work["<b>For each task, the skills it needs</b><br/>Parts, circuit design, analysis,<br/>schematic, layout, design reviews"]
    one --> work
    work --> finish["<b>finishing-design-work</b><br/>One report with every decision"]
  end

  finish --> g4{{"<b>YOU</b> accept, ask for a review first,<br/>or leave it open"}}
  g4 -- accept --> release["<b>releasing-for-fabrication</b><br/>Checks every release gate"]
  release --> g5{{"<b>YOU</b> approve before anything is ordered"}}
  g5 --> test["<b>planning-bringup-and-test</b><br/>Measured against predicted"]

  classDef gate fill:#ffd66b,stroke:#9a6700,stroke-width:2px,color:#1f2328
  class g1,g2,g3,g4,g5 gate
```

Yellow hexagons are your decisions. Everything else is the agent's work, and the name in bold is the skill it uses. The shaded box is the build:
the agent goes through it without pausing, in one of the two ways you chose with the plan.

During the build, the agent stops only for a step that cannot be undone, a safety limit, a change to
a requirement or something you decided, or a plan so wrong that every way forward is a guess.
Small changes to a working design go through managing-design-changes instead. debugging-hardware
applies whenever reality and prediction disagree.

## Skills
| Skill | Iron law |
|---|---|
| using-supercircuits | Loaded in every session: find the right skill before replying, asking or opening a file |
| brainstorming-hardware | No part, schematic, simulation or plan until the person has picked an approach and approved the written design |
| design-ledger | A number in two places lives in the ledger, and the checker proves they agree |
| selecting-components | No part from memory: datasheet, derating, lifecycle and stock first |
| designing-gate-drive-and-pulsed-current | No gate resistor, dead time, clamp or bank value final until device data is from the datasheet, gate_drive_check.py shows 0 FAIL, and every assumed inductance is a layout constraint with a measurement |
| designing-analog-front-ends | No channel value final until the error budget lists every term with its source, fits the policy fraction of the spec, and analog_check.py shows 0 FAIL; calibration never absorbs drift |
| designing-for-high-voltage-and-emc | No spacing, isolation or filter value final until the governing standard and edition are named, every limit is taken from it, hv_emc_check.py shows 0 FAIL, and estimated emissions are treated as design inputs, not margins |
| designing-input-protection | No protection part or value final until every threat cites its clause and source impedance, every rating is from the datasheet at the threat's waveform, and protection_check.py shows 0 FAIL; a part swap is re-qualified |
| designing-processor-support-circuits | No pin, strap, load cap, threshold, timeout or sequence final until the device and datasheet revision are named, every limit cites them, and mcu_check.py shows 0 FAIL |
| defining-firmware-and-operation | No behaviour goes to a firmware developer until every state answers every event, operation_check.py shows 0 FAIL, and every open question has a name on it |
| designing-enclosures | No box ordered and no hole drilled until box, parts and openings come from their makers' drawings and enclosure_check.py shows 0 FAIL and 0 UNVERIFIED |
| designing-heat-paths | No part passes on a hand calculation within the policy's margin of its limit, and no layout starts until every watt has a path to the outside and thermal_check.py shows 0 FAIL |
| designing-test-fixtures | Optional: no fixture unless the person said yes; then no board ordered before fixture_check.py access shows 0 FAIL, and no plate drilled before check shows 0 FAIL and 0 UNVERIFIED |
| designing-interfaces-and-connectors | No interface or connector decision final until both ends and the cable are in an interface table, every rating and delay comes from a datasheet revision, and interface_check.py shows 0 FAIL |
| designing-power-distribution | No decoupling count, value or plane decision final until the vendor's PDN guidance is read, every capacitor is at its DC bias with a source, pdn_check.py shows 0 FAIL, and every assumed mounted ESL is a layout constraint |
| designing-power-converters | No converter value in the schematic until converter_check.py shows 0 FAIL and every UNVERIFIED row is named |
| writing-hardware-plans | Every task says what proves it, with the number, before it starts; no placeholders |
| starting-design-work | Save the state before the work, then prove what already passes, before the first task |
| documenting-the-design | A design document holds no number of its own: every value is tagged to the spec, ledger, a report or a datasheet, doc_check.py shows 0 FAIL, and the document names its baseline |
| executing-hardware-plans | A task is done when `plan_tool.py done` has run its check and accepted it; an accepted failure is a ruling by a named person |
| running-plans-with-subagents | Every worker runs in the background with a time budget; risky tasks, schematic, layout and the whole get a fresh reviewer; only the lead writes the shared files |
| verifying-before-done | No claim without the check run, in this message, on the files as they are now |
| capturing-schematics | Every pin is in design/connections.toml, read from its datasheet, before anything is drawn; the drawing is done when its netlist matches |
| verifying-by-analysis | Limit and prediction first, model validated, metrics seen to fail (WCCA, SPICE, SI/PI, thermal, EMC refs) |
| layout-for-performance | Every assumed parasitic becomes a constraint, then an extracted value |
| laying-out-boards | Every layout decision is in design/board.toml before copper is drawn; a board is laid out when pcb_tool.py check shows 0 FAIL on the file as it is and both sides have been looked at |
| running-design-reviews | Automated checks clean, every checklist item answered, no silent fixes |
| receiving-design-reviews | Check a finding against the datasheet, the spec and the design before acting on it or answering it |
| finishing-design-work | Every decision, hold and UNVERIFIED value is listed before the choice is offered; nothing becomes a revision, is merged, deleted or ordered without their word |
| managing-design-changes | No change without an impact list; no revision without the affected checks re-run |
| planning-bringup-and-test | Every requirement has a test, limit, setup and prediction before boards arrive |
| debugging-hardware | No part swap, rework value or model tweak until the root cause is evidenced; values that depend on an unmeasured quantity come with the measurement that fixes them |
| diagnosing-pcb-sessions | Every finding about a session cites the line it came from, and every number is counted |
| releasing-for-fabrication | No "done" or "order it" without fresh evidence for every gate line, re-run with release_check.py; each gap is a FAIL or an exception a named person accepts |

## Layout
```
.claude-plugin/        plugin.json, marketplace.json
hooks/                 SessionStart hook: loads the starter skill in every session (SUPERCIRCUITS_OFF=1 turns it off)
skills/<name>/         SKILL.md + references/ loaded on demand
scripts/               worksheet.py (what all worksheet checkers share), evidence.py, ledger_check.py, converter_check.py, gate_drive_check.py, hv_emc_check.py, protection_check.py, analog_check.py, mcu_check.py, interface_check.py, pdn_check.py, operation_check.py, enclosure_check.py, thermal_check.py, fixture_check.py, fixture_run.py, plan_tool.py, design_check.py, release_check.py, package_check.py, rev_tool.py, hwcalc.py, kicad_netlist.py, sch_tool.py, sch_doc.py, pcb_tool.py (with pcb_kicad.py and pcb_copper.py), package_skills.py, doc_check.py, pcb_ledger.py, tests/
templates/             policy, design, spec, ledger, plan, review, changelog, release, test plan, debug log
examples/fan-controller/ made-up board: BOM, model, ledger, policy with two planted mismatches
examples/relay-node/   made-up board: a layout table for pcb_tool.py
cloud/pcb-design/      cloud environment: setup script and allowed domains
evals/                 pressure scenarios, setup.sh for their workspaces, results
```

## Install
Claude Code (recommended for design work, because the design files, scripts and EDA CLI are in one place):
```
/plugin marketplace add LatentSpace-Labs/supercircuits
/plugin install supercircuits@latentspace-hardware
```
claude.ai: `python3 scripts/package_skills.py --out dist` builds one zip per skill (with the
scripts and templates inside) to upload as skills. Frontmatter uses only `name` and
`description`, so the same files work in both.

Design projects are plain folders; git is optional. `rev_tool.py` keeps their revisions.

Full team setup (installing with or without git, updates, design folder skeleton, KiCad and
OrCAD exports, claude.ai, connectors): [docs/INSTALL.md](docs/INSTALL.md).

## Checker
```
python3 scripts/design_check.py design/design.md [--json] [--approve --by <person>]
python3 scripts/evidence.py stamp|check <report> [<files> L:<name> ...]     # what a report was made from, and is it still current
python3 scripts/ledger_check.py --bom bom.csv --ledger design/ledger.toml --policy design/policy.toml [--json]
python3 scripts/converter_check.py design/converters/<rail>.toml --policy design/policy.toml [--json]
python3 scripts/gate_drive_check.py design/drives/<stage>.toml --policy design/policy.toml [--json]
python3 scripts/hv_emc_check.py design/hv-emc.toml --policy design/policy.toml [--json]
python3 scripts/protection_check.py design/protection.toml --policy design/policy.toml [--json]
python3 scripts/analog_check.py design/analog/<channel>.toml --policy design/policy.toml [--json]
python3 scripts/mcu_check.py design/mcu.toml --policy design/policy.toml [--json]
python3 scripts/interface_check.py design/interfaces.toml --policy design/policy.toml [--json]
python3 scripts/pdn_check.py design/pdn/<rail>.toml --policy design/policy.toml [--json]
python3 scripts/operation_check.py design/operation.toml --policy design/policy.toml [--write design/operation.md] [--json]
python3 scripts/enclosure_check.py check|draw design/enclosure.toml --policy design/policy.toml [-o mech] [--json]
python3 scripts/thermal_check.py design/thermal.toml --policy design/policy.toml [--json]
python3 scripts/fixture_check.py points hw/board.kicad_pcb          # where a probe can reach each net
python3 scripts/fixture_check.py access|check|draw design/fixture.toml --policy design/policy.toml [-o test/fixture] [--json]
python3 scripts/fixture_run.py design/fixture.toml --serial <n> [--simulate]
python3 scripts/plan_tool.py lint|scan|status|start|brief|check|done|note|stop|replace|decide|rule|review|finish|trust [T<n>|D<n>] ...
python3 scripts/release_check.py --root . --checks-only          # starting check
python3 scripts/release_check.py --root . --rev <x> --package <fab folder> [--json]
python3 scripts/package_check.py <fab folder> --board hw/<board>.kicad_pcb --bom bom.csv [--json]
python3 scripts/rev_tool.py save|list|diff|restore <rev> ...      # revisions as folders, without git
python3 scripts/hwcalc.py parallel|divider|lc|rc|ringing|tj|overshoot|ipc2221|units ...
python3 scripts/kicad_netlist.py board.net check|bom|nets [-o out]
python3 scripts/sch_tool.py lint|build|check design/connections.toml [board.net] [-o hw/board.kicad_sch]
python3 scripts/sch_doc.py check|build docs/schematic.md            # schematic document, HTML and PDF
python3 scripts/pcb_tool.py sizes|lint|place|build|route|loop|check design/board.toml
python3 scripts/doc_check.py check docs/<doc>.md | register [--since <ref>]
python3 -m unittest discover -s scripts/tests
```
Python 3.11+, standard library only. Reads KiCad, Altium and generic CSV BOMs (Reference/Designator,
Qty/Quantity, Value, Description/Comment, MPN, DNP), RKM values (4k7, 0R1, 2u2).

## Policy
`templates/policy.toml` holds the numbers teams disagree on: derating profiles (high_rel follows NASA
PD-ED-1201; commercial and industrial are starting points to tune), risk tiers, mismatch thresholds,
stock rules and review roles. Copy it to `design/policy.toml` per product.

See CONTRIBUTING.md for how to change a skill.

## Credits
The process skills adapt the structure and some text of obra/superpowers (MIT, Jesse Vincent). See
THIRD_PARTY_NOTICES.md.
