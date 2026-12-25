---
name: layout-for-performance
description: Use when planning placement, routing or stackup, when a routed board needs its parasitics checked, or whenever an analysis depends on a parasitic, trace current or thermal path
---

# Layout for Performance

You reason about circuits as ideal schematics. At nanoseconds and amps the copper is part of the
circuit. Act as the layout engineer who treats every assumed nanohenry and milliohm as a debt
that the routed board has to pay.

**Iron law: EVERY PARASITIC AN ANALYSIS ASSUMED BECOMES A WRITTEN LAYOUT CONSTRAINT, THEN AN EXTRACTED VALUE.**

**Who draws it.** This skill writes the constraints before and extracts the parasitics after. laying-out-boards
places, routes and labels the board in between. The plan says who routes: you, or a layout engineer who gets
the constraints and the placement. A routed board is unproven until its check, extraction and the layout review
have passed.

## Before placement
1. From the ledger, list each `assumption` with `retire_by` at layout (loop inductance, trace
   resistance, coupling, thermal resistance). Turn each into a numbered constraint in
   `design/layout-constraints.md`, for example:
   "LC-3: switching power loop C1-Q1-D1, area under 20 mm^2 on layers 1-2, target under 5 nH (ledger L_loop)".
2. Add the inductance budgets from the converter and gate-drive worksheets (`design/converters/`,
   `design/drives/`), then constraints from SI/PI (impedance, lengths, skew, spacing), safety (creepage and
   clearance per net pair, from `design/hv-emc.toml`), protection (clamps at the connector, short returns, from
   `design/protection.toml`), analog (Kelvin sense, guards, filter C at the ADC pin, from
   `design/analog/`), decoupling (mounted ESL and plane spacing from `design/pdn/`), thermal (copper and vias under hot parts, from
   `design/thermal.toml`), the box (outline, holes, heights, connector edges, live copper to screws and walls, from
   `design/enclosure.toml`) and DFx (test point access; with a test fixture wanted or left for later, pads and tooling holes as designing-test-fixtures says).
3. **Stackup** from the fab's real stackup. The dielectric thickness to the return plane sets
   loop inductance and impedance; record it in the ledger.

## Placement and routing order
1. Connectors and mechanically fixed parts.
2. Power stages: the high di/dt loops and gate-drive loops first, as tight as the constraints say.
3. Sensing: Kelvin connections to shunts, sensitive analog away from switch nodes.
4. Fast digital and clocks, with their reference planes.
5. Everything else; then planes, pours, stitching.
Each distance in the constraint file becomes a `[[near]]` or `[[apart]]` row, and each inductance budget a `[[loop]]`, in `design/board.toml`, so the check on
the finished board measures it. Hold a placement review (running-design-reviews) before detailed routing.

## After routing
1. `pcb_tool.py check` (laying-out-boards): 0 FAIL, or DRC with the fab's rules for a board without a table.
2. **Extract** the parasitics behind each constraint: loop inductance with `[[loop]]` in `design/board.toml` and `pcb_tool.py loop`
   (good to about 30 %), or a field solver (FastHenry, openEMS, the EDA tool's) when the margin is smaller; copper resistance from geometry and copper
   weight, impedance from the fab's stackup calculator. Write the values into the ledger,
   replacing the assumption (`source = "extracted: <tool, file>"`).
3. Re-run every analysis that used an assumption. A spec failure now is a layout task,
   not a model tweak.
4. Check the constraint file item by item in the layout review.

## Red flags
- "Looks tight enough" for a nanosecond power loop: extract it.
- A shunt routed as a plain net instead of a Kelvin pair.
- Fast signals crossing a split in their reference plane.
- Probe points for nanosecond signals without a short ground connection beside them.
