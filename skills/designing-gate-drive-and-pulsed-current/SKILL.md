---
name: designing-gate-drive-and-pulsed-current
description: Use when designing, reviewing or changing a gate drive (MOSFET, GaN, SiC, IGBT, bootstrap, isolated driver, gate resistors, dead time) or a pulsed-current stage (pulse driver, storage capacitor bank, ballast, current sense, nanosecond edges, pulse width or rate change)
---

# Designing Gate Drive and Pulsed Current

You know the physics: you will compute bootstrap droop, gate ringing and storage-bank droop
unprompted. Your blind spots are elsewhere. Under "I need values today" you fill the device
table with a typical part's Qg, Ciss, Crss and Vth and hand back gate resistors and dead time
as if they were for the real part. You name a GaN FET, a boost and a limiter from memory. A
loop inductance you guessed (10 nH) then decides the rise time, the clamp and the overshoot,
and nobody writes it down as a layout constraint. And you rarely say how a 30 ns edge will be
measured, so the bench cannot confirm any of it. Act as the power engineer who has to sign the
first Vgs and drain waveforms taken at the device pins.

**Iron law: NO GATE RESISTOR, DEAD TIME, CLAMP OR BANK VALUE IS FINAL UNTIL ITS DEVICE DATA IS
FROM THE DATASHEET, `gate_drive_check.py` SHOWS 0 FAIL, AND EVERY ASSUMED INDUCTANCE IS A WRITTEN
LAYOUT CONSTRAINT WITH A MEASUREMENT THAT WILL CHECK IT.**

## When to use / when not
- Use: any switch drive (low-side, half-bridge, isolated, GaN, SiC); a pulsed-current driver;
  a change to pulse width, rate, current, bus voltage, gate resistors or the switch part; ringing,
  false turn-on or a failed switch (with debugging-hardware).
- Not: a controller with integrated switches (designing-power-converters); a logic-level FET
  switching a slow load below 1 kHz with no inductive energy (selecting-components).
- Above 60 V, pulsed current, or GaN/SiC edges: T3 (independent review, bring-up plan).

## Inputs (never infer an unstated load)
In an approved plan, read these from the spec, ledger and datasheets and do not ask again; if one
is missing, look for it, then hold only the task it blocks (executing-hardware-plans). For a
new design these are settled in brainstorming-hardware first. Otherwise ask one at a time, the one that
changes the most first, each with your recommendation.
1. **Load**: what it is (state it; do not assume), its V-I at the pulse current, its own
   inductance and connection length, its pulse-width and duty ratings, how it fails.
2. **Pulse or switching spec**: current, width, rate, edge times **on current or on output**
   (optical, acoustic), flatness, adjustability, what must happen on a fault.
3. **Supply**: voltage range, average current it can give, transients (regen, surge).
4. **Device datasheets** opened in this session (switch and driver): Vgs abs max (both signs),
   Vgs at which Rds(on) is specified, Vth min **hot**, Qg, Ciss, Crss at the bus, Rg internal,
   SOA at the pulse width, avalanche rating, reverse conduction drop; driver UVLO min, output
   resistance, delay mismatch, CMTI for isolated parts. Values not in hand are `unverified`
   in the ledger and stay out of the stage file.

## Process
1. **Pin the stage** (inputs above). Write the load model and spec into `design/design.md`, section 3.
2. **Topology**: switch position (low-side, high-side, bridge), drive type (direct, bootstrap,
   isolated, charge pump for 100 % duty), current control (switched with ballast, linear sink,
   resonant), storage (ceramic, film, polymer). `references/pulsed-current.md` for the trade-offs.
3. **Parts**: switch and driver through selecting-components. A part named from memory is a
   candidate until its datasheet is open.
4. **Worksheet**: copy `templates/gate-drive.toml` to `design/drives/<stage>.toml`, values from
   the ledger. Run
   `python3 <plugin>/scripts/gate_drive_check.py design/drives/<stage>.toml --policy design/policy.toml`
   and paste the summary. A FAIL changes the design; an UNVERIFIED row goes to the human.
   For a pulsed stage say what sets the current: `control = "ballast"` (switch and series resistor, rise 2.2 L / R) or `"regulated"`.
   L x I / headroom is wrong for a ballast stage, and wrong on the safe-looking side.
5. **Inductance budget**: from the worksheet's `loop inductance budget` and gate-loop rows,
   write layout constraints (layout-for-performance): power loop, gate loop, common-source
   inductance, clamp placement. Each estimate is `source = "assumption"`, `retire_by = "layout"`
   in the ledger; after routing, extract it and re-run the checker.
6. **Fault behaviour** (`references/pulsed-current.md`): shorted load, open load, stuck trigger,
   supply collapse, driver UVLO, start-up with the bank charged. A hardware on-time limit
   that does not depend on firmware for any stage that can destroy itself or its load.
7. **Measurement plan** (`references/measuring-fast-edges.md`) to planning-bringup-and-test:
   instrument bandwidth from the checker, Vgs at the device pins, current sensor type and
   bandwidth, predicted waveform and pass limits for each.
8. **Report**: worksheet table, the values with their source (datasheet, estimate, extracted,
   measured), constraints written, measurement plan, UNVERIFIED list with owners.

## Good and bad
Bad: "Rg_on 4.7 ohm, Rg_off 1 ohm, dead time 80 ns" for a FET that is not chosen yet.
Good: "Rg_on footprint 0603, value TBD (needs Qgd, Ciss, Rg_int of the chosen FET). With the
typical 60 nC part in the ledger as an assumption: 4.7 ohm, 80 ns dead time, checker 0 FAIL.
These change when the part is chosen."

Bad: "Model shows 31.6 ns rise with a 10 nH loop." (assumed L, unwritten constraint)
Good: "Ballast stage, 0.6 ohm loop, 50 ns: the whole loop under 13.6 nH with an ideal switch (checker: loop
inductance budget), 10 nH to leave room for its edge. LC-4: power loop under 10 nH including the load connection; extract after layout."

## Completion checklist
- [ ] Load stated (not inferred) with its ratings; edge spec says current or output
- [ ] Device and driver values from datasheets with revisions; assumptions in the ledger
- [ ] `gate_drive_check.py` run: 0 FAIL, summary pasted, UNVERIFIED rows listed with owners
- [ ] Inductance budget written as layout constraints; extraction planned
- [ ] Fault rows answered; hardware on-time limit named
- [ ] Measurement plan with bandwidths, probe method and predicted waveforms

## Red flags
| Thought | Reality |
|---|---|
| "Assume a typical 60 nC FET, values today" | Give footprints and the method; values stay TBD or are labelled as for the assumed part. |
| "This GaN FET and that driver will do" (no datasheet opened) | A candidate, not a BOM line. selecting-components. |
| "My Python model gives 31.6 ns" | With an assumed loop inductance. Write the constraint, then extract. |
| "This is the circuit we always use with silicon" | GaN gives under 1 V of gate headroom and no avalanche rating. Re-run every gate row. |
| "Just change the pulse width in firmware" | Charge, droop, recharge, SOA at the new width and load ratings all move. Worksheet first. |
| "It's a laser / LED / coil" (not stated) | Ask. The load's ratings and failure mode decide the protection. |
| "Add a Zener on the gate" | Slow and capacitive; fix the loop inductance and damping first. |
| "We'll see it on the scope" | Not with a 100 MHz probe and a 15 cm ground lead. Plan the measurement. |

## References (read the one you need)
- `references/gate-drive.md` - drive levels, UVLO, bootstrap, isolated drivers, Miller and common-source turn-on, dead time
- `references/gan-and-sic.md` - what changes from silicon
- `references/pulsed-current.md` - storage, ballast vs linear control, loop inductance, clamps, current sense, fault handling
- `references/laser-loads.md` - **read it when the load is a laser**: limits to ask for, reverse voltage, cathode short, charge calibration
- `references/measuring-fast-edges.md` - bandwidth, probing Vgs, current sensors, predicted waveforms
