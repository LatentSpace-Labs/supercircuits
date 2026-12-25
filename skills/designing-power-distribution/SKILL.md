---
name: designing-power-distribution
description: Use when designing, reviewing, debugging or changing decoupling, bulk capacitance, power planes, stackup for power, ground strategy or plane splits - target impedance, capacitor values and counts, DC-bias derating, mounted ESL, anti-resonance, rail ringing or noise, IR drop, AGND/DGND
---

# Designing Power Distribution

You know PDN design well, and you will write a target impedance, a capacitor table and a
lumped model in minutes. Your blind spot is the inputs. You assume the regulator's output
impedance, the mounted inductance of each capacitor and the DC-bias derating, and you design
before reading the device vendor's PDN guide, which often fixes the counts and the band. A
model built on guesses gives a confident capacitor count; the rail rings anyway, because the
vias were longer than assumed or the 22 uF was 8 uF at the rail voltage. Act as the power
integrity engineer who starts from the vendor's guide, enters every capacitor at its real
operating point, and hands layout the inductance the model relied on.

**Iron law: NO DECOUPLING COUNT, VALUE OR PLANE DECISION IS FINAL UNTIL THE DEVICE VENDOR'S
PDN GUIDANCE IS READ, EVERY CAPACITOR IS ENTERED AT ITS DC BIAS WITH A SOURCE, `pdn_check.py`
SHOWS 0 FAIL, AND EVERY ASSUMED MOUNTED ESL IS A LAYOUT CONSTRAINT.**

## When to use / when not
- Use: any FPGA, processor, high-speed converter or RF rail; a change of capacitor value,
  package or count; a stackup decision; rail ringing, noise or resets under load; a plan to
  split ground planes.
- Not: converter output filters and loop stability (designing-power-converters), though the
  rail model includes the converter's output impedance.
- Tier: T1 for a capacitor swap; T2 for a new rail or stackup; T3 for plane splits on boards
  with safety isolation (designing-for-high-voltage-and-emc owns the barrier).

## Inputs
In an approved plan, read these from the spec, ledger and datasheets and do not ask again; if one
is missing, look for it, then hold only the task it blocks (executing-hardware-plans). For a
new design these are settled in brainstorming-hardware first. Otherwise ask one at a time, the one that
changes the most first, each with your recommendation.
1. **Device**: part number, the vendor's PDN guide or recommended decoupling, rail tolerance
   (ripple plus noise), transient current and its edge rate, the frequency above which the
   package covers it.
2. **Regulator**: part, output impedance or loop crossover, remote sense.
3. **Board**: stackup with the power-to-ground dielectric, via structure, which side parts go.
4. **Capacitors**: MPNs and their DC-bias and temperature curves.

## Process
1. **Vendor guidance first**: counts, values and placement the device maker publishes are a
   floor. Record its revision.
2. **Target impedance**: Z_t = V x ripple fraction / I_step, over the band from the regulator's
   crossover to the package's f_max (`references/target-impedance.md`).
3. **Worksheet**: copy `templates/pdn.toml` to `design/pdn/<rail>.toml`, capacitors at their
   effective C (DC bias, temperature), ESR and mounted ESL. Run
   `python3 <plugin>/scripts/pdn_check.py design/pdn/<rail>.toml --policy design/policy.toml`
   and paste the summary. Fix peaks by changing values, adding damping (controlled-ESR bulk),
   or lowering mounted ESL, not by adding more of the same value.
4. **Layout constraints** to layout-for-performance: the mounted ESL each group assumed (via
   count and position, pad-to-via length, side of the board), the power-to-ground spacing,
   no splits under signals (`references/planes-and-grounds.md`).
5. **Analysis** with verifying-by-analysis: post-layout PDN extraction where the tool exists.
6. **Test plan**: two-port shunt impedance measurement or a load-step on the bench, scope with
   a short ground at the device pins.

## Debugging rail noise
Rule out the probe first, then find which L and C set the ringing frequency by adding one
capacitor at a time (debugging-hardware). Peak impedance is about V_ring / delta I; the
decay count gives Q. Damping lowers Q; more identical capacitors move the peak.

## Good and bad
Bad: "38 capacitors in 5 groups; peak 4.6 mohm" (regulator, ESL and derating assumed, vendor
guide not read). Good: "The vendor's guide for this device and package asks for N x 4.7 uF and
M x 0.47 uF per rail; with those at their DC bias and 0.4 nH mounted the peak is X at Y MHz.
The 0.4 nH needs via-in-pad on the back side: constraint LC-7."

Bad: "Same 22 uF in 0402." Good: "At 1.8 V the 0402 keeps about 40 % per its DC-bias curve
against 70 % for the 0805; re-run the rail and the converter's stability with the effective C."

## Completion checklist
- [ ] Vendor PDN guidance read; its revision recorded; counts at or above it
- [ ] Target impedance and band from the device's tolerance and step
- [ ] Every capacitor at effective C with an MPN and curve; ESR and mounted ESL entered
- [ ] `pdn_check.py`: 0 FAIL, summary pasted; peaks damped, not just moved
- [ ] Mounted ESL and plane spacing written as layout constraints
- [ ] Ground strategy: solid planes and partitioning unless a barrier requires a split

## Red flags
| Thought | Reality |
|---|---|
| "22 uF is 22 uF" | Enter the value at the rail voltage from the maker's curve. |
| "100 nF at every pin" | Identical values resonate together. Model the bank. |
| "Regulator about 1 mohm, 100 kHz" | From its datasheet or loop model, or UNVERIFIED. |
| "Mounted ESL 0.5 nH" | Only if the layout delivers it: make it a constraint. |
| "Split AGND and DGND under the ADC" | Return currents detour. Solid ground and placement, unless isolation demands it. |
| "More capacitors fixed it in the model" | Check the peak moved, not just shrank where you looked. |
| "I'll design it, then check the vendor guide" | The guide first; it often sets the answer. |

## References (read the one you need)
- `references/target-impedance.md` - budget, band, regulator model, anti-resonance, damping
- `references/capacitors.md` - DC bias, temperature, aging, ESL by package and mounting
- `references/planes-and-grounds.md` - stackup, spreading inductance, splits, partitioning
