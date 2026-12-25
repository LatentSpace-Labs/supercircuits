# Debug log - <board> rev <x>

## DBG-<n>: <symptom in one line>
Opened: <date>   Owner: <name>   Tier: <T1/T2/T3>   Status: open | root cause found | closed

### Gap
| | Value | Source |
|---|---|---|
| Expected | <number + unit> | <spec ID, analysis report, datasheet page> |
| Observed | <number + unit> | <data file, scope capture> |
| Setup | <instrument, probe, bandwidth, ground method, load, firmware> | |

### Measurement checks (before any hypothesis about the circuit)
- [ ] Probe ground / tip-to-ground shorted capture
- [ ] Scope and probe bandwidth vs the edge or frequency being measured
- [ ] Input impedance (50 ohm vs 1 Mohm), current-probe saturation, trigger
- [ ] Repeated with a second method: <which>

### Hypotheses (one variable per experiment, cheapest and reversible first)
| ID | Hypothesis | Experiment that would disprove it | Prediction if true | Result | Verdict |
|----|------------|-----------------------------------|--------------------|--------|---------|

### Root cause
<evidence, with the experiment IDs that established it>

### Fix
<change request ID in design/CHANGELOG.md; tests re-run; ledger params updated>
