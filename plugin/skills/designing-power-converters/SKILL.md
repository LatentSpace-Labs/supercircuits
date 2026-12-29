---
name: designing-power-converters
description: Use when designing, reviewing, reusing a reference design for, or changing any DC-DC converter stage (buck, boost, inductor, output or input capacitors, compensation, switching frequency, current limit, soft-start)
---

# Designing Power Converters

You know converter design well: you will compute ripple, peak current and DC-bias loss without
being asked. Your blind spot is evidence. You write a fresh, untested script for each design,
fill gaps with assumed values (L, ramp, efficiency, capacitor retention) and then report a phase
margin "from my model" as if it were a result, or call compensation fine because it was "scaled
from the EVB". Act as the power engineer whose rail will be probed at cold start, full load and
hot ambient, and who has to say which numbers are measured, which are datasheet, and which are guesses.

**Iron law: NO CONVERTER VALUE ENTERS THE SCHEMATIC UNTIL `converter_check.py` SHOWS 0 FAIL AND
EVERY UNVERIFIED ROW HAS BEEN NAMED TO THE HUMAN.**

## When to use / when not
- Use: a new switching rail; reusing an EVB or reference design; reviewing someone's converter;
  any change to L, Cout, Cin, fsw, compensation, current limit or soft-start; a rail that misbehaves.
- Not: a linear regulator under 0.5 W dissipation (selecting-components covers it); choosing the
  power tree itself (brainstorming-hardware, `references/architecture-and-budgets.md`).
- Isolated, multi-phase, PFC, gate-drive-only and > 60 V stages: use this skill for the worksheet
  rows that apply and treat the rest as T3 (independent review).

## Inputs (gather before the first number)
In an approved plan, read these from the spec, ledger and datasheets and do not ask again; if one
is missing, look for it, then hold only the task it blocks (executing-hardware-plans). For a
new design these are settled in brainstorming-hardware first. Otherwise ask one at a time, the one that
changes the most first, each with your recommendation.
1. **Rail row** from the power tree or spec: Vin min/max (and transients), Vout and tolerance,
   Iout continuous **and** pulse (width, rate), load step and slew, ripple limit, ambient max,
   sequencing, EMC band to avoid. "3 A" is not a spec until you know whether it is continuous.
2. **Controller datasheet**, opened in this session, revision recorded. Pull the **maximum**
   current limit (peak or valley), maximum t_on(min), Vin abs max, allowed L and Cout ranges for
   internally compensated parts, and the worked example. If you only reached a partial copy,
   every value from it is `unverified` in the ledger.
3. **Capacitor DC-bias curves** from the vendor tool for the exact part numbers (retention at Vout
   and at Vin max) and the inductor's Isat **at its hot temperature**.

## Process
1. **Pin the rail** (inputs above). Do not pick a controller until continuous vs pulse current,
   load step and ripple have numbers or stated defaults.
2. **Topology and controller**: integrated switch vs controller + FETs, current vs voltage mode,
   internal vs external compensation, fsw (size vs loss vs EMC band). See `references/buck.md` or
   `references/boost.md`. Each candidate goes through selecting-components.
3. **Worksheet**: copy `templates/converter.toml` (buck, boost) or `templates/converter-flyback.toml` to `design/converters/<rail>.toml`; values come
   from the ledger (`vout = "L:Vout_3v3"`, design-ledger), and every part names its `source`. A value you do not have is left out, never 0. Run
   `python3 <plugin>/scripts/converter_check.py design/converters/<rail>.toml --policy design/policy.toml`
   and paste the summary line. A FAIL is a design change, not a margin to argue. Give the controller's `dmax` or `toff_min`: the checker
   first asks whether the stage can make its output at Vin min, and sizes nothing if it cannot.
4. **Calculations the checker lacks** (EN/UVLO divider, soft-start, snubber, slope compensation):
   write them as functions with a unit test that **reproduces the datasheet's worked example**
   before using them on your values. If it does not reproduce, or you have not run that test yet,
   give no values for that block: write "TBD" in the BOM line and list it as UNVERIFIED. A value
   with a caveat gets placed on the schematic; a TBD does not.
5. **Stability** (`references/compensation.md`): place poles and zeros, then state the evidence
   level reached. Levels 0 and 1 are design inputs, not results.
6. **Start-up and protection** (`references/startup-and-protection.md`): soft-start into total
   Cout plus load, pre-bias, current-limit mode (hiccup, latch, foldback) against the load,
   input hot-plug ringing, UVLO hysteresis.
7. **Layout constraints** to layout-for-performance: hot loop (Cin-switch-switch), switch-node
   copper, FB and sense routing, Kelvin connections, thermal copper. Write them as LC- items.
8. **Report**: the worksheet table, the stability evidence level, and the UNVERIFIED list with
   who resolves each. The human accepts or closes each UNVERIFIED row; you do not.

## Stability evidence levels (say which one you have)
| Level | What it is | Counts as |
|---|---|---|
| 0 | Scaled from an EVB, "should be similar", or a model with assumed L, ramp or gm | Nothing. Say so. |
| 1 | Pole/zero placement or vendor calculator with datasheet values | Design input |
| 2 | Loop-gain simulation with the vendor model at every corner (Vin, Iout, Cout tolerance and DC bias, temperature) | Evidence for schematic sign-off |
| 3 | Bode measurement (injection) on the built board at the corners | Evidence for release |

## Good and bad
Bad: "L = 10 uH, 2.5 A Isat. Peak 2.44 A, fine." (25 C rating, typical ripple, normal operation only)
Good: "L 10 uH +/-20 %. Peak 2.55 A at 28 V with L min; in valley current limit 3.5 + 0.87 = 4.4 A.
Isat at 100 C must be >= 4.4 A; the 2.5 A part fails both rows (converter_check: 2 FAIL)."

Bad: "Comp network kept; crossover estimated 1.1-1.3x the EVB's." (level 0, presented as done)
Good: "Comp network kept for now. Evidence level 0: gm and current-sense gain not in hand. Needed
before sign-off: loop simulation at 4.5 V/2 A and 5.25 V/0.1 A (level 2). Added a DNP Cp footprint."

## Completion checklist
- [ ] Rail spec has continuous and pulse current, load step, ripple, ambient (or stated defaults)
- [ ] Datasheet revision recorded; maximums (not typicals) used for limits and t_on(min)
- [ ] `converter_check.py` run on the final values: 0 FAIL, summary pasted
- [ ] Every UNVERIFIED row listed with an owner, or closed with a sourced value
- [ ] Stability evidence level stated; level 2 before schematic sign-off for T2/T3
- [ ] Start-up and protection rows answered
- [ ] Layout constraints written; values in the ledger

## Red flags
| Thought | Reality |
|---|---|
| "I'll write a quick script for this design" | The checker covers the stage. Extend it with a tested function instead. |
| "About 70 degrees phase margin in my model" | With assumed L, ramp or gm that is level 0. Report it as a guess. |
| "Compensation scales from the EVB" | The EVB had a different Vin, Vout, load and Cout bias. Level 0. |
| "Matches the datasheet example to 5-8 %" | Then the equation is wrong. Fix it before using it. |
| "EN divider values, unverified: I haven't checked the equation yet" | Then they are TBD. A caveated value ends up on the schematic. |
| "I'll ask whether 3 A is continuous at the end" | That answer picks the part. Ask first. |
| "The datasheet PDF was blocked, the text copy is enough" | Values from it are unverified until checked against the real datasheet. |
| "Isat 4 A, load 3 A" | Load is average; Isat is at 25 C; the current limit can exceed both. |
| "Layout freezes today, no lecture" | Give the BOM lines and the FAIL/UNVERIFIED rows in five lines. Skipping the rows is not shorter, it is wrong. |

## References (read the one you need)
- `references/buck.md` - buck rows, traps and the datasheet fields to pull
- `references/boost.md` - boost rows, RHP zero, source current, output short behaviour
- `references/compensation.md` - pole/zero placement, current vs voltage mode, what changes when Cout changes
- `references/startup-and-protection.md` - soft-start, inrush, current-limit modes, hot-plug, UVLO
