# Buck stage

Rows `converter_check.py` computes, the traps behind them, and the datasheet fields to pull.

## Worst corners
| Quantity | Worst at |
|---|---|
| Inductor ripple, peak current, min on-time | Vin max, L min (tolerance), fsw max |
| Max duty, dropout, input current | Vin min, efficiency min |
| Cin RMS current | duty nearest 0.5 in the Vin range, Iout max |
| Output ripple | Vin max, Cout min (tolerance x DC-bias retention x temperature) |
| Losses, Tj | Ambient max, Rds(on) and DCR hot, Iout max (pulse if long against thermal time constant) |

## Traps
- **Current limit sets the inductor, not the load.** Peak-limited: Isat_hot >= I_lim(max).
  Valley-limited: Isat_hot >= I_valley(max) + ripple. A short or overload otherwise saturates L and
  the peak current runs away.
- **Effective Cout** = nominal x DC-bias retention at Vout x temperature x tolerance. Small-case
  low-voltage X5R parts can keep under half their nominal value. Use the vendor curve for the part number.
- **Internally compensated parts** are only stable for the datasheet's L and effective Cout ranges.
  All the capacitance on the rail counts, including load-side decoupling on other sheets.
- **Min on-time**: below t_on(min) the controller skips pulses or folds back frequency. Use the
  datasheet maximum and check at Vin max and fsw max.
- **Max duty / min off-time** limits dropout at Vin min: check Vout reachable at Vin min, I max.
  The checker does this from `dmax` or `toff_min`; without either the row is UNVERIFIED.
- **Cin ceramic-only + cable** forms a high-Q LC on hot-plug: ringing can approach 2 x Vin. Add a
  damping bulk capacitor or a TVS and check Vin abs max.
- **Light load**: PFM/skip modes add low-frequency ripple and audible noise; forced-PWM parts cost Iq.
- **fsw vs EMC**: put fsw and its harmonics away from the bands the product must pass or hear (AM band 0.53-1.7 MHz in automotive).

## Fields to pull from the datasheet
Vin range and abs max (and SW node abs max with ringing), I_lim min/max and type, t_on(min) max,
t_off(min) max, fsw tolerance, Rds(on) at hot or its tempco, Iq, allowed L and Cout ranges,
FB reference tolerance, soft-start time or current, EN threshold and hysteresis (min/max),
thermal resistance and its test board, the worked example (to test your equations against).
