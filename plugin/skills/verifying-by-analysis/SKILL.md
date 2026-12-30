---
name: verifying-by-analysis
description: Use when a number will be relied on - any circuit calculation, SPICE run, behavioural model, parameter sweep, tolerance or worst-case analysis, stress or derating check, signal or power integrity, or thermal estimate
---

# Verifying by Analysis

You can produce a convincing simulation in minutes. A result that agrees with what you expected
is the most dangerous thing you make, because nobody checks it. Act as the analyst whose report
someone else will try to break.

Test-driven development for circuits. **Iron law: NO ANALYSIS RESULT IS EVIDENCE UNTIL (1) ITS
LIMIT AND PREDICTION WERE WRITTEN FIRST, (2) THE MODEL MATCHED A KNOWN CASE, AND (3) EACH METRIC
WAS SEEN TO FAIL.**

## When to use / when not
- Use: any number that will be relied on, from a hand calculation to SPICE, thermal or a
  script that measures a scope capture. Executing a plan task's verification is this skill.
- Not: a T0 estimate that is labelled as an estimate; looking up a datasheet value
  (selecting-components).

## Flow
```
limit (spec ID) + hand prediction, written down
  -> metric as a function  -> unit test on a synthetic case with a known answer  (RED: see it fail)
  -> model validated on a known case (datasheet curve, analytic step)
  -> run at all corners, parameters from the ledger                              (GREEN)
  -> compare with the hand prediction; gap > policy -> debugging-hardware         (REFACTOR)
  -> analysis/reports/<task>.md, reproducible by one runner
```

## Red: define before running

1. The spec ID under test, its limit, and a **hand-calculated prediction** with the equation.
2. Each metric's exact definition (for example, "rise time: 10-90 % of the mean current over
   the last 30 % of the pulse"), written as a function with a unit test on a synthetic
   waveform whose answer is known.
3. Feed the metric a case that must fail and watch it fail. Real example of a metric that
   could not be trusted: a droop metric sampled at a fixed time into a pulse reports "droop" on a
   pulse that is still rising. It measures the edge, not the droop.

## Green: run with a model that deserves trust

4. Prefer vendor models (SPICE for power devices, drivers, amplifiers, comparators; IBIS for
   digital I/O) through an ngspice/LTspice MCP or spicelib. A hand-written behavioural model is
   fine for exploration but must first reproduce a datasheet curve or an analytic case (for
   example the RL step, tau = L/R) within a stated error.
5. Parameters come from the ledger (`scripts/pcb_ledger.py`), never retyped. The run ends with `P.stamp(report, __file__)`, or
   `evidence.py stamp <report> <files> L:<name> ...`: the report then records what it was made from, and turns STALE when that changes.
6. Corners: supply min/max, temperature min/max, component tolerance, ageing, and every
   assumed parasitic at the multipliers in `design/policy.toml` (default 0.5x, 1x, 2x). If the
   pass depends on an assumption, say so in the report's first line.
7. The run writes `analysis/reports/<task>.md`: file hashes, or the saved revision, parameters,
   corners, result against limit, PASS/FAIL, plots. One runner regenerates every report;
   no script silently reads another script's leftover output.

## Refactor: reconcile

8. If analysis and hand calculation differ by more than `model_vs_handcalc_max_gap` (default
   20 %), stop. One of them is wrong; find which (debugging-hardware) before going on.

## Worked example: a metric that passed when the circuit failed
Task: a reference step must overshoot by no more than 8 % of the step (REQ-R2). Hand
prediction from the loop's phase margin of 52 deg: about 15 %, so expect a FAIL.

Bad metric (written first, run once, "PASS 7.1 %"):
```python
def overshoot(v):            # relative to the final value, and "final" is the last sample
    return (max(v) - v[-1]) / v[-1]
```
It divides by the final level, not the step, so any offset hides overshoot; the last sample may
sit on a ring; one noise spike sets the peak. It disagreed with the 15 % prediction and nobody
asked why.

Good metric, with its test written before it touched the real data:
```python
def overshoot(t, v, t_edge, settle_frac=0.2, smooth=5):
    v0 = mean(v[t < t_edge])                         # base level: before the edge
    v1 = mean(v[-int(len(v) * settle_frac):])        # top level: last 20 % of the record
    pk = max(moving_average(v[t >= t_edge], smooth)) # peak, not set by one sample
    return (pk - v1) / (v1 - v0)                     # fraction of the step amplitude

def test_overshoot():                                # synthetic 2nd-order step, zeta 0.5 -> 16.3 %
    t, v = second_order_step(zeta=0.5, v0=1.0, v1=3.0)
    assert abs(overshoot(t, v, t_edge=0) - 0.163) < 0.005
    t, v = second_order_step(zeta=1.0, v0=1.0, v1=3.0)   # must not invent overshoot
    assert overshoot(t, v, t_edge=0) < 0.005
```
Then check the record settled (last 20 % flat within noise); if not, the capture is too short
and the result is UNVERIFIED, not PASS. Result: 14.6 %, FAIL, within 10 % of the prediction.

## Which analysis, when (details in references/, read only the one you need)

| Question | Method | Reference |
|---|---|---|
| Does it meet spec over tolerance, temperature, ageing? | Worst-case circuit analysis: EVA first, RSS or Monte Carlo if EVA fails | `references/wcca-and-stress.md` |
| Is any part over-stressed? | Stress analysis against the derating profile | `references/wcca-and-stress.md` |
| Waveforms, loops, transients, stability | SPICE practice, convergence, model validation | `references/spice-practice.md` |
| Edges, reflections, crosstalk, rail impedance | SI with IBIS; PDN target impedance | `references/si-pi.md` |
| Temperatures | Thermal resistance network, then thermal simulation if margin is thin | designing-heat-paths; `references/thermal.md` |
| Emissions and immunity risk before the lab | Design review against EMC rules; pre-compliance plan | `references/emc-by-design.md` |

## Completion checklist
- [ ] Limit, spec ID and hand prediction written before the run.
- [ ] Each metric has a unit test on a known synthetic case, including one that must fail.
- [ ] Model reproduced a known case; parameters read from the ledger.
- [ ] Corners and assumed parasitics swept; assumptions the pass depends on named first.
- [ ] Result within `model_vs_handcalc_max_gap` of the prediction, or the gap explained.
- [ ] `analysis/reports/<task>.md` written by the runner, with its inputs stamped, corners and PASS/FAIL. The number that the
      ledger or a worksheet takes from it stands in it, as `<name> = <value>` or in a table.

Output: the report and the metric's test. Next: `plan_tool.py done`, which runs the task's Check, or debugging-hardware if analysis and measurement disagree.

## Red flags

| Thought | Reality |
|---|---|
| "Results look reasonable" | Against which limit, written before the run? |
| "I'll tune a parameter until it matches" | Tuning hides a wrong part value or load model. Check the ledger. |
| "My custom model is more accurate than SPICE" | Only after it matches a validated case. |
| "Passes with the assumed 2 nH" | Run 4 nH. If it fails, layout has a hard constraint now. |
| "Monte Carlo passed with 100 runs" | 100 runs say little about a 1-in-1000 failure; use EVA for the tails. |
| "The script printed PASS" | Did its metric ever print FAIL on a case that should fail? |
