---
name: designing-for-high-voltage-and-emc
description: Use when a board has voltages above about 60 V, an isolation barrier, creepage or clearance questions, HV dividers or resistor strings, conformal coating claims, altitude, or an EMC requirement (input filter, CE/RE/CS/RS, MIL-STD-461, CISPR, LISN, pre-compliance)
---

# Designing for High Voltage and EMC

You know insulation coordination and EMC well, and you will produce a confident spacing table
or a filter "passing CE102 by 12 dB" in minutes. Your blind spot is where the numbers come
from. You pick the governing standard yourself, then quote or interpolate its tables from
memory; and you compute emission margins from noise sources you estimated, to a tenth of a dB.
A spacing that is 1 mm short, or a margin that was never measured, is found at the test lab
or the certification body, after the board is built. Act as the compliance engineer who must
cite the clause for every number and who knows which numbers are still guesses.

**Iron law: NO SPACING, RATING OR EMC MARGIN IS STATED AS MET UNTIL ITS REQUIREMENT CITES THE
GOVERNING STANDARD (EDITION, TABLE OR FIGURE) AND `hv_emc_check.py` SHOWS 0 FAIL. ESTIMATED
EMISSIONS ARE DESIGN INPUTS, NOT MARGINS.**

## When to use / when not
- Use: any node above about 60 V DC or 30 V rms, any isolation barrier, HV sense dividers,
  creepage or coating questions, operation above 2000 m, any EMC requirement or test plan, an
  input or output filter, a change that moves copper near a barrier.
- Not: SELV-only boards with no EMC requirement beyond good practice (layout checklist covers it).
- Anything here is T3 (independent review, compliance owner signs).

## Inputs (never pick the standard silently)
In an approved plan, read these from the spec, ledger and datasheets and do not ask again; if one
is missing, look for it, then hold only the task it blocks (executing-hardware-plans). For a
new design these are settled in brainstorming-hardware first. Otherwise ask one at a time, the one that
changes the most first, each with your recommendation.
1. **Governing standards** and editions: product safety (for example IEC 62368-1, 61010-1,
   60601-1, or the customer's), EMC (CISPR class, MIL-STD-461 version and platform, DO-160,
   automotive), and any contract-mandated board standard (IPC-2221 spacing in some MIL work).
   If unknown, list the candidates and what each would change; do not compute final numbers.
2. **Electrical**: working voltage (DC, rms, peak with ripple and overshoot), source (mains-
   derived or not), overvoltage category or transient level, which side is accessible.
3. **Environment**: pollution degree, altitude, condensation, coating and potting options.
4. **Materials**: laminate CTI (material group), isolator and capacitor certifications.
5. **EMC**: required tests and limits (figure, curve), power-lead setup (LISN), the converter's
   switching frequencies, measured or estimated noise sources.

## Process
1. **Standards and inputs** above, written into `design/design.md`, sections 3 and 8, with their sources.
2. **Barriers**: list each insulation barrier with grade (functional, basic, supplementary,
   reinforced) and the parts that cross it. `references/insulation.md`.
3. **Required values from the standard in hand**: look up clearance, creepage, distance through
   insulation and test voltage in the standard (or the team's controlled spacing table) and enter
   each with `<key>_source = "<standard, edition, table, row>"`. A value from memory or a
   website summary is a placeholder: the checker keeps it UNVERIFIED.
4. **Worksheet**: copy `templates/hv-emc.toml` to `design/hv-emc.toml`. Run
   `python3 <plugin>/scripts/hv_emc_check.py design/hv-emc.toml --policy design/policy.toml`
   and paste the summary. It applies the altitude factor, refuses coating credit without a named
   qualification, checks crossing parts (VIORM, VIOTM, package creepage, grade) and resistor
   strings (voltage per part, one part shorted).
5. **Layout rules** to layout-for-performance: net classes and DRC rules for each barrier on
   every layer (`[[spacing]]` rows in `design/board.toml`, with the board edge and the layers above and below), slots, keep-outs under isolators, no vias or pours in the gap, HV strings in a
   straight line away from low-voltage copper.
6. **EMC design** (`references/emc.md`): noise sources by mode, filter topology, damping and
   the Middlebrook check, Y-capacitance limits, shielding and layout. Each emission row in the
   worksheet carries `source_evidence`: an estimate leaves it UNVERIFIED.
7. **Verification plan** to planning-bringup-and-test: hipot and partial discharge where
   required, LISN pre-scan before formal test, immunity pre-tests, and which results close
   which UNVERIFIED rows.
8. **Report**: barrier table, crossing parts, EMC predictions with their evidence level, the
   UNVERIFIED list (every placeholder source) with owners. The compliance owner signs.

## EMC evidence levels (say which one you have)
| Level | What it is | Counts as |
|---|---|---|
| 0 | Noise sources estimated from the operating point | Filter sizing input |
| 1 | Simulation with measured or vendor noise sources and parasitics | Design evidence |
| 2 | LISN or near-field pre-scan of the built board | Evidence for release to formal test |
| 3 | Accredited test report | Compliance |

## Good and bad
Bad: "Reinforced creepage 9 mm, clearance 4 mm" from an assumed standard and recalled tables.
Good: "If the product is certified to 62368-1 (to confirm), the inputs are: 450 V working,
OVC II, PD2, material group IIIb, 4000 m. Required values come from its tables; the worksheet
has placeholders and is UNVERIFIED until the compliance owner enters them with the table rows."

Bad: "Passes CE102 by 12.0 dB." Good: "Level 0: with estimated sources the filter gives about
12 dB of margin; the most sensitive term is switch-node capacitance to chassis. Pre-scan with a
LISN before freezing the filter."

## Completion checklist
- [ ] Governing standards and editions named by the human or the spec, not chosen by you
- [ ] Every required value has a source row; no placeholders left, or each listed with an owner
- [ ] `hv_emc_check.py`: 0 FAIL, summary pasted
- [ ] Crossing parts certified for the grade and working voltage
- [ ] Layout rules for every barrier on every layer; coating credit only with qualification
- [ ] EMC rows carry their evidence level; pre-scan planned before formal test

## Red flags
| Thought | Reality |
|---|---|
| "Assume 62368-1, OVC II, PD2" and give final mm | Give the method and the candidates; the standard is the human's call. |
| "From IEC 60664-1, interpolated" (no copy in hand) | A placeholder. Enter it with that label; the checker keeps it UNVERIFIED. |
| "The isolator datasheet says 8 mm" | Package creepage assumes its own material; the board path under and around it is separate. |
| "Conformal coat makes up for it" | Only a qualified coating system over the whole path, and not under a low-standoff package. |
| "Passes by 12 dB" (model, estimated sources) | Level 0. Say so; pre-scan decides. |
| "Each 0805 sees 250 V, they're fine" | Limiting element voltage per part, and one part shorted. |
| "Typical 0805 is 150 V" (no MPN) | Enter rating_source only from the part's datasheet; without it a pass stays UNVERIFIED. |
| A what-if worksheet with placeholders marked as sourced | Arithmetic check only. Never report its PASS rows; the real worksheet stays UNVERIFIED. |
| "Solder mask insulates" | Not for creepage or clearance. |
| "Mainly a DC bus, transients don't matter" | A mains-derived bus inherits the mains transient for clearance. |

## References (read the one you need)
- `references/insulation.md` - inputs, grades, clearance vs creepage vs DTI, altitude, coating, slots, HV parts
- `references/emc.md` - noise modes, input filters, damping and stability, LISN, layout, pre-compliance
- `references/mil-std-461.md` - how to scope a MIL-STD-461 programme and what the board design owns
