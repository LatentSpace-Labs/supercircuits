# Boost stage

## Worst corners
| Quantity | Worst at |
|---|---|
| Duty, input current, peak current, RHP zero | Vin min, Iout max (pulse), efficiency min |
| Ripple dI | Vin = Vout/2 if inside the range, else the end of the range nearest it |
| Output ripple, Cout RMS | Vin min, Iout max, Cout min (DC bias at Vout) |

## Traps
- **The source pays for the output.** Iin = Vout x Iout / (Vin x eff). Check it against the source
  limit (USB port, cable, upstream regulator, battery at end of life). A pulsed load at the output
  is a larger pulse at the input; the checker fails `source current` when `source.i_max` is given.
- **RHP zero** at Vout (1 - D)^2 / (2 pi L Iout) limits crossover; it is lowest at Vin min and
  full load. Changing Vout, L or load from a reference design moves it, so the reference
  compensation does not carry over by itself.
- **No output short protection** in a plain boost: the body diode or sync FET path connects input to
  output. If the output can be shorted, add a load switch or choose a part with output disconnect.
- **Output capacitor RMS** current is pulsed, Iout sqrt(D / (1 - D)): check ripple-current ratings
  for polymer and electrolytic parts.
- **Effective Cout at Vout**: a 25 V X7R 1206 at 12 V can keep a third of its nominal value.
- **Peak switch current limit** is usually the inductor's sizing rule: Isat_hot >= I_lim(max).
- **Startup**: the output charges through the body diode at power-up (Vin - Vf) before switching,
  inrush limited only by the source and cable.
- **Max duty**: very high step-up ratios (D > 0.8) hit the controller's max duty and amplify
  losses; consider a different topology.
