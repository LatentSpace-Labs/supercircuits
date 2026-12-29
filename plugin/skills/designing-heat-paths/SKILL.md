---
name: designing-heat-paths
description: Use when deciding whether a board or box runs too hot - heatsink or not, power in a sealed or sunlit enclosure, junction temperatures, derating of modules in warm air, hot surfaces people can touch, thermal vias and pads, baseplates and conduction cooling, fans, capacitor life
---

# Designing Heat Paths

You will write a small thermal model and trust its last digit. The model is usually decent. What goes wrong is around it: heat that is in
no part's row, a theta-JA from the maker's test board, an air temperature that belongs outside the box and not inside, and a
part that ends 1 K under its limit on a +/-10 K estimate and is reported as a pass. Act as the thermal engineer who follows each watt from the
junction to the outside air and says how good the number is.

**Iron law: NO PART PASSES ON A HAND CALCULATION WITHIN THE POLICY'S MARGIN OF ITS LIMIT, AND NO LAYOUT STARTS UNTIL EVERY WATT HAS A
PATH TO THE OUTSIDE IN `design/thermal.toml` AND `thermal_check.py` SHOWS 0 FAIL.**

## When to use / when not
- Use: any part above about 0.5 W, any sealed box, sun, a baseplate, ambient above about 50 C, a module or capacitor with a derating or
  life curve; when a box, a finish or a power changes.
- Not: a single part's quick estimate in a conversation (label it); pulses of a few ms, where Zth curves decide
  (designing-gate-drive-and-pulsed-current).
- Early. The answer changes the box, the outline and which edge the hot parts sit on. After layout it is expensive.

## Inputs
Losses at the worst case from worksheets and the power tree, not nameplate powers. Ambient at the box's own place. The box: outside
size, material, **finish**, what covers it, how it hangs (`design/enclosure.toml`). Touch limit from the safety standard: not from
memory. If one is missing, propose it, mark its source `PLACEHOLDER` and go on.

## Steps
1. **Balance first**: power in, minus power that leaves the box as something else than heat, equals the sum of all parts. What a supply
   delivers to a load **inside** the box is heat in the box. A gap is a part nobody listed. Take `in_w` from the power tree or the supply's input, not from adding
   up the same parts: then it checks nothing.
2. **One path per part**: into the air inside, into the wall, or into a plate. Copy `templates/thermal.toml` to `design/thermal.toml`.
   Several warm parts on one board share its rise: give the board once as `[[board]]`, its parts `path = "board"`, and equal parts one row with
   `count`. Do not add "junction to air" on top: that figure already contains a board.
   Every resistance in series, each with a source. `references/heat-paths.md` has pads, vias, walls, heatsinks and fans.
3. **Every limit, not only junctions**: air at a module's place against its derating curve, capacitor life, connector and wire rating,
   the surface a person can touch.
4. **Check**: `python3 <plugin>/scripts/thermal_check.py design/thermal.toml --policy design/policy.toml`. Paste the summary. Look at
   the `tightest margin` row: what happens when an input is wrong decides what to find out first. `--set PS1.power=0.7` tries a change without touching the file.
5. **Fix in this order**: less heat; a direct path to the wall or plate; more surface or a bigger box; a heatsink outside; moving air. Run
   the check again with the fix in it: a heatsink cures the parts on the wall and may do little for a module in the air.
6. **Close to a limit**: a simulation, or a measurement on a mock-up (the box, resistors for the heat, thermocouples: a day). Enter it as
   `evidence` with `t_found`. Never move the limit or trim an input until it passes.
7. **Hand over**: copper, vias, pad and screw torque, which edge, finish and free space around the box to layout-for-performance and
   designing-enclosures. Measuring points with predicted temperatures to planning-bringup-and-test. A processor's fan or
   shutdown temperature to defining-firmware-and-operation.

## Evidence levels
| Level | What it is | Counts as |
|---|---|---|
| 0 | This worksheet, or a script of your own | choosing a box and a path; a pass only with the policy's margin (15 K) left |
| 1 | Simulation with real geometry, checked against one hand calculation | design evidence |
| 2 | Mock-up or prototype, steady state, at the highest ambient or corrected to it | release evidence |

## "Just yes or no"
Start with the yes or no. Then the one or two rows that decide it, what to change, and the assumption that would turn the
answer around. Three lines are enough; the table is in the file.

## Good and bad
Bad: "U4: 45 + 0.6 x 60 = 81 C, fine." Good: "The air **in** the box is at 80 C, so U4 is at 116 C against 115."

Bad: "D2 109 C, limit 110 C: PASS." Good: "D2 109 C on a hand calculation, 1 K left: UNVERIFIED. The unknown is the wall contact, 0.5 to
1.5 K/W. Mock-up in T3, or move D2 to the baseplate."

## Completion checklist
- [ ] Balance closes; each watt has a path
- [ ] Every resistance and power has a source; estimates are marked
- [ ] `thermal_check.py`: 0 FAIL, summary pasted; UNVERIFIED rows with an owner and a way to settle them
- [ ] Module derating, capacitor life and touch temperature are among the rows
- [ ] Finish, covered faces and mounting are the real ones, and written into the box's file
- [ ] Constraints and measuring points handed over

## Red flags
| Thought | Reality |
|---|---|
| "It's aluminium, it is a heatsink itself" | Bare metal radiates about a tenth of what painted metal does. Which finish? |
| "RthJA says 60, so..." | From which board, into which air? In a box the air is hot. |
| "1.4 W of loss in the module" | And where do its 3.5 W of output end up? |
| "It passes by 2 K" | On an estimate that is off by 10. |
| "The heatsink solves it" | For the part on it. Run the air rows again. |
| "It never runs at full power that long" | Compare the time with the box's time constant, in the file. |

## References
- `references/heat-paths.md` - junction to board, pads, vias, the wall, the box, heatsinks, fans, sun, altitude, plates, measuring
