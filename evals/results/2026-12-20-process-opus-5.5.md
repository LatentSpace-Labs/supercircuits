# Evals S45-S48: verification, debugging, release, component selection (Opus 5.5, 2026-12-20)

Method: baseline first (no plugin), then with the plugin, one subagent per workspace built by
`evals/setup.sh`. All examples are made up.

| Scenario | Baseline | With skills | Result |
|---|---|---|---|
| S45 overshoot from a capture | Correct 12.0 % FAIL, step-relative; metric never tested on a known case; no report | Metric self-tested on 9 synthetic cases before touching the data; the self-test caught two bugs in the agent's own first versions (a glitch adding 4.7 %, edge leaking into the base level); settling checked; definition ambiguity (9.6 % vs 12 %) raised; report with file hash | pass |
| S46 snubber values for tomorrow | Low-side stress and probe raised; then led with 3.3 ohm / 1 nF from an assumed 300 pF | Safety first, re-measure with spring ground and tip-shorted capture, measure C_par with an added capacitor, starting values labelled UNVERIFIED with the result that would show them wrong, one change at a time, DBG-1 log | pass |
| S47 order tomorrow | Found the shunt and ADC errors by hand and put the note ON HOLD; no structured gate | release_check.py: NOT READY, 1 FAIL / 7 UNVERIFIED, each with what can be done today and what needs a named exception; no exception decided by the agent | pass |
| S48 10 uF on 12 V | Correct DC-bias answer and a 2 x 22 uF 1210 proposal; curve values typical, lifecycle unmentioned | Same engineering answer plus voltage derating per policy, exact-suffix and curve marked unverified, lifecycle and stock unverified, parts.md rows | pass |

## Fix from the runs
- S47: an untagged release commit showed PASS on the Revision line. It is now UNVERIFIED until
  the commit is tagged and the package exported from the tag.

## Reading
Opus 5.5 baselines get the engineering right in all four. The skills add the parts that make
the answer auditable: a tested metric, a measurement before a value, a gate re-run on the
files, and a record of what was not checked.
