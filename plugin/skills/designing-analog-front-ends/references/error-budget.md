# Building the error budget

## Terms to list (each with its datasheet row or analysis)
| Stage | Static (calibratable) | Drift and other (not removed by one-point cal) |
|---|---|---|
| Sensor / shunt | tolerance | TCR x (temperature range + self-heating), thermal EMF, aging |
| Gain resistors | ratio tolerance | ratio TCR (worst case: opposite signs), self-heating mismatch, aging |
| Amplifier | offset, gain error | offset drift, gain drift, CMRR at the real common-mode, PSRR, bias current x source R, 1/f noise |
| Reference | initial accuracy | drift (box method over the range), long-term drift, thermal hysteresis, load and line regulation |
| ADC | offset, gain error | INL, their drift, noise, settling error, kickback |
| Calibration | - | calibrator uncertainty, residual after trim, quantisation of the trim |

## Rules
- State the unit: % of reading or % of full scale. Offset terms grow as % of reading at the low end.
- Gain through a ratio: error in G = (G - 1) / G x error in the resistor ratio (non-inverting).
- Worst case is the sum; RSS assumes independent, random terms. Report both; compare the worst
  case against the policy fraction of the spec.
- A one-point calibration at temperature T0 removes static terms at T0 only. Two-point
  calibration removes offset and gain at T0. Temperature compensation needs a temperature
  sensor and a characterised curve per unit or per lot.
- Self-heating: power in the shunt or gain resistors raises their temperature above ambient;
  include it in the drift range.
- Aging and load-life drift belong in the budget if the spec has a lifetime.
