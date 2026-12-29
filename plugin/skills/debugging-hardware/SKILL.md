---
name: debugging-hardware
description: Use when a board, measurement, EMC scan or analysis does not match the prediction - ringing, overshoot, noise, resets, heat, failed parts, a failing test - before any part swap, rework value or model tweak
---

# Debugging Hardware

When a board misbehaves you know the textbook fix, and you will give values for it before
anyone has measured the thing the values depend on. A snubber sized from an assumed
capacitance, a bigger capacitor, a slower gate: each may hide the symptom, move it, or fix a
problem the board does not have, and the rework costs a day. On hardware the measurement is
wrong about as often as the circuit. Act as the engineer who suspects the probe first, changes
one thing at a time, and writes down what would prove each idea wrong.

**Iron law: NO PART SWAP, REWORK VALUE OR MODEL TWEAK UNTIL THE ROOT CAUSE IS EVIDENCED.
VALUES THAT DEPEND ON AN UNMEASURED QUANTITY ARE GIVEN ONLY WITH THE MEASUREMENT THAT FIXES
THEM, AND LABELLED UNVERIFIED.**

## When to use / when not
- Use: any gap between expected and observed: bench, EMC lab, field return, or analysis
  against hand calculation.
- Not: designing the first version of a circuit (the domain skills); planned tests with no
  failure yet (planning-bringup-and-test).

## Flow (four phases; do not skip ahead)
```
1 MEASUREMENT  is the observation real?      probe, bandwidth, ground, second method
2 EVIDENCE     where do prediction and reality first diverge?   expected vs observed, traced back
3 HYPOTHESES   one variable per experiment, cheapest and reversible first; each with a
               prediction and the result that would disprove it
4 FIX          change the cause, re-run the failing test and its neighbours, record the change
3 failed fixes in a row -> stop: question the measurement and the architecture, bring the human in
```

## Phase 1 - Measurement
Before any hypothesis about the circuit, in `test/debug-log.md` (template
`templates/debug-log.md`): probe ground (tip-and-barrel or spring, not the 15 cm lead), scope and
probe bandwidth against the edge, 50 ohm vs 1 Mohm, current-probe saturation, trigger. Capture
with the probe tip shorted to its ground at the same point: what remains is pickup.
`references/measurement.md` has the checks and the numbers.

## Phase 2 - Evidence
State the gap with sources on both sides (spec, analysis report, datasheet; data file and
setup). Trace back from the symptom to the first node where reality departs from prediction
(gate correct, drain wrong: look at the loop between them). Ask what changed since it last
worked: revision, part lot, firmware, fixture, operator.

## Phase 3 - Hypotheses
| ID | Hypothesis | Experiment | Prediction if true | Result | Verdict |
One variable per experiment. Removable before permanent (tape, a clip-on ferrite, a socketed
part, a resistor change before a respin). Quantities the fix depends on are measured, not
assumed: for ringing, the frequency shift with a known added capacitor gives the parasitic C
and L (`references/ringing.md`).

## Phase 4 - Fix and re-verify
Fix the cause, re-run the failing test and the tests the change could affect, and run it
through managing-design-changes. Update the ledger, models and analysis with what was learned:
the model that missed it is also a finding.

## Worked example (good)
Symptom: a 12 V motor driver's low-side gate shows 6 V spikes at 60 MHz when the high side
switches; the team asks for a gate capacitor value. Phase 1: re-measured with a spring ground
at the FET pins: spikes 3.8 V, still above the 2.1 V minimum threshold at 100 C. Phase 2: the
spike lines up with the switch-node dv/dt (Miller injection through Crss). Phase 3: H1 Miller
injection: the spike scales with dv/dt (slowed the high-side turn-on with 4.7 ohm: 2.0 V);
H2 common-source inductance: the spike unchanged when measured Kelvin at the die-side pins
(disproved). Phase 4: turn-off resistor halved and a driver with a Miller clamp chosen by
CR; no gate capacitor (it would have slowed every edge). Bad version: "add 2.2 nF gate-source"
sent before the re-measurement, which halved the spike on the bench and added 1.5 W of loss.

## When asked for values today
Give the procedure that measures the unknown first, then the formula, then a starting value
labelled UNVERIFIED with the assumption it rests on, and the result that would show it wrong.
Lead with any safety issue the symptom implies (a part at or over its absolute maximum).

## Completion checklist
- [ ] Measurement checks done and recorded before any circuit hypothesis.
- [ ] Gap stated with sources on both sides.
- [ ] Each hypothesis had a disproving experiment and a recorded result.
- [ ] Fix addresses an evidenced cause; failing and neighbouring tests re-run.
- [ ] Change recorded (managing-design-changes); ledger and models updated.

Output: `test/debug-log.md` entry DBG-<n>. Next: managing-design-changes for the fix.

## Red flags
| Thought | Reality |
|---|---|
| "Classic ringing, add a snubber" | With what C? Measure the parasitic first. |
| "Try a bigger capacitor" | Before knowing why, it moves the problem. |
| "The scope shows 40 V" | Through which ground lead? Short the tip and look again. |
| "Change two things to save a rework" | Then you will not know which one worked. |
| "Third fix didn't work either" | Stop. Question the measurement and the architecture. |
