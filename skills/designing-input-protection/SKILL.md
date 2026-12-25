---
name: designing-input-protection
description: Use when designing, reviewing or changing protection at a power input or external port - reverse polarity, surge, load dump, spikes, MIL-STD-1275 or 704, ISO 7637 or 16750, IEC 61000-4-2/4/5, ESD, TVS or varistor selection or replacement, fuses, surge stoppers
---

# Designing Input Protection

You know TVS families, surge stoppers and ESD arrays well, and you will name a full front end
in minutes. Your blind spot is the threat and the ratings. You size against a remembered test
level, read a 10/1000 rating as if it held at 8/20, quote clamp voltages "typical across
manufacturers", and stop at "the TVS clamps" without checking what the clamp voltage does to
the part behind it, what the negative pulse does to the reverse blocker, or how many pulses
the fuse sees. Those failures show up on the surge generator, after the board is built. Act as
the engineer who writes the threat table first and checks every part against it.

**Iron law: NO PROTECTION PART OR VALUE IS FINAL UNTIL EVERY THREAT IS WRITTEN WITH ITS SOURCE
(STANDARD, EDITION, CLAUSE, LEVEL, SOURCE IMPEDANCE), EVERY RATING COMES FROM THE PART'S
DATASHEET, AND `protection_check.py` SHOWS 0 FAIL. A PART SWAP IS A NEW DESIGN UNTIL RE-TESTED.**

## When to use / when not
- Use: any power input, any connector that leaves the enclosure, a change to a TVS, fuse,
  blocker or surge stopper, a new environment (vehicle, aircraft, industrial, outdoor cable).
- Not: on-board rails with no external exposure (designing-power-converters covers them).
- Tier: T2 for a new port; T3 for MIL, aerospace, automotive or safety-relevant inputs.

## Inputs
In an approved plan, read these from the spec, ledger and datasheets and do not ask again; if one
is missing, look for it, then hold only the task it blocks (executing-hardware-plans). For a
new design these are settled in brainstorming-hardware first. Otherwise ask one at a time, the one that
changes the most first, each with your recommendation.
1. **Environment and standard**: vehicle (MIL-STD-1275, ISO 16750 / 7637), aircraft
   (MIL-STD-704, DO-160), industrial or residential (IEC 61000-4-2/4/5 with the levels from the
   product or generic standard), or the customer's. Edition matters: test levels changed.
2. **Each threat**: waveform, open-circuit voltage, source impedance, coupling path (line-line,
   line-earth), polarity, number of pulses, and the pass criterion (A, B, C).
3. **The line**: normal range, cranking or dropout, highest continuous voltage, reverse
   connection voltage and duration, and whether reverse current is allowed.
4. **What is behind it**: absolute maximum of each protected part (converter input, bulk
   capacitor, FET, interface IC), from its datasheet.
5. **Load**: current and type (constant power, resistive), hold-up needs.

## Process
1. **Threat table** in `design/design.md`, section 3: one row per threat with its clause. If the standard
   or level is unknown, list candidates and do not finalise parts. `references/threats.md`.
2. **Architecture** (`references/topologies.md`): which threats a TVS can absorb, which need
   an active clamp (long surges from low impedance), where the reverse blocker goes relative to
   the clamp, series impedance between stages.
3. **Worksheet**: copy `templates/protection.toml` to `design/protection.toml`. Enter threats
   with `level_source`, clamps with `rating_source` (MPN and datasheet revision) and their rating
   at each waveform, downstream absolute maxima, fuses, active clamps, ESD lines. Run
   `python3 <plugin>/scripts/protection_check.py design/protection.toml --policy design/policy.toml`
   and paste the summary.
4. **Fix every FAIL** by changing the design, not the model. The checker's clamp is a straight
   line from the datasheet point and ignores wiring inductance and bulk capacitance: use
   verifying-by-analysis (SPICE with the generator model) when a margin is under about 20 %.
5. **Layout constraints** to layout-for-performance: clamp at the connector, short wide return,
   the protected trace after the clamp, ESD arrays flow-through, chassis bond at the I/O edge.
   `references/esd.md`.
6. **Test plan** to planning-bringup-and-test: each threat, both polarities, scope points
   (protected node, blocker Vds), pass criterion, at hot and cold where ratings derate.
7. **Report**: threat table, worksheet summary, the UNVERIFIED list with owners.

## Changes and swaps
A different TVS, fuse or blocker, even "same voltage", changes clamp voltage, pulse rating,
capacitance and layout inductance. Treat it through managing-design-changes: re-run the
worksheet with the new datasheet, and plan a confirmation test at the qualified level. Earlier
test results apply only to the part that was tested. Naming conventions differ by family (some
name breakdown, some standoff): compare datasheet rows, not part numbers.

## Good and bad
Bad: "SMBJ33A across the input, P-FET for reverse polarity, done."
Good: "Threat: 1 kV, 2 ohm, 8/20, both polarities, 5 pulses (clause to confirm). The checker
puts 307 A into the TVS against a 60 A rating, the buck sees 386 V, and on the negative pulse
the P-FET blocks 1 kV with nothing ahead of it. Move a bidirectional clamp rated for the
current ahead of the blocker and add series inductance; re-run."

Bad: "SM712 rated 30 kV, fine." Good: "Clamp at the 16 A, 30 ns current of an 8 kV contact
discharge, from the TLP curve, against the transceiver's bus-pin limit; rating_source entered."

## Completion checklist
- [ ] Every threat has its standard, edition, clause, level and source impedance
- [ ] Every clamp rating is at the threat's waveform, from the datasheet (no rule-of-thumb scaling)
- [ ] `protection_check.py`: 0 FAIL, summary pasted, UNVERIFIED rows listed with owners
- [ ] Negative pulses and reverse connection checked at the blocker
- [ ] Fuse pulse I2t over all pulses, and its DC breaking rating at the line voltage
- [ ] Layout constraints and test plan written

## Red flags
| Thought | Reality |
|---|---|
| "1275E is 100 V surge, 250 V spikes" (from memory) | Enter it with the clause; recalled levels are placeholders. |
| "600 W TVS, so about 3 kW at 8/20" | Use the datasheet's 8/20 rating or curve. No rule of thumb. |
| "Same 36 V, drop-in" | Families name different voltages. Compare datasheet rows; re-test. |
| "The TVS clamps it" | At what current? Against which absolute maximum? |
| "Reverse FET handles polarity" | On a negative surge it turns off and blocks the full pulse unless something clamps ahead of it. |
| "A bigger TVS will take the load-dump or 1275 surge" | Long, low-impedance surges need an active clamp; check its SOA at the pulse width. |
| "Typical clamp voltage" | A rating without MPN and revision stays UNVERIFIED. |
| The checker FAILs the part that passed the real test | The assumed threat, limit or linear model is wrong. Get the test report's level and the datasheet curve; never loosen the policy to match. |
| "It passed surge last time" | With a different part. A change voids that evidence. |

## References (read the one you need)
- `references/threats.md` - how to write a threat row, generator models, what to ask for
- `references/topologies.md` - TVS, varistor, active clamp, reverse blocking, staging, fuses
- `references/esd.md` - IEC 61000-4-2 currents, TLP, capacitance budgets, port layout
