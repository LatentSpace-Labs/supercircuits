# Compensation and stability

The checker places poles and zeros and checks crossover against fsw and the RHP zero. Phase and
gain margin come from a vendor tool, a loop-gain simulation or a measurement, at every corner.
Report the evidence level (SKILL.md).

## Current mode (peak or valley)
- Power stage looks like one pole, fp = 1 / (2 pi R_load C_out), plus the ESR zero, plus a
  sampling double pole at fsw/2. Type II compensation: zero near fp at the lightest load you care
  about, pole at the ESR zero or fsw/2.
- Crossover typically fsw/10 to fsw/5; boost and buck-boost also below 1/3 to 1/5 of the worst RHP zero.
- Slope compensation: needed above D = 0.5 in peak current mode; check the part's internal ramp
  covers your L at the lowest value (too little L for the ramp gives subharmonic oscillation).
- Values you need, from the datasheet: error amplifier gm, current-sense gain (A/V or R_sense x gain),
  FB reference. Without them, any computed margin is level 0.

## Voltage mode
- LC double pole f0 = 1 / (2 pi sqrt(L C_out)) with peaking set by damping; phase drops 180 degrees
  around it. Type III: two zeros near f0, one pole at the ESR zero, one at fsw/2; crossover above
  f0 and below fsw/5. Modulator gain = Vin / V_ramp: crossover moves with Vin, so check Vin min and max.

## When Cout changes (a common "small" change)
- Ceramic to polymer or electrolytic: f0 drops (more C), an ESR zero appears at tens of kHz, and
  ESR changes with temperature (polymer and electrolytic ESR rise when cold). Re-place the
  compensation; the old network can leave a conditionally stable loop.
- More capacitance on an internally compensated part can push it outside the allowed range.
- Soft-start current rises with C: I = C dV/dt plus the load. Check against the current limit.
- Hold-up: energy in a capacitor is 1/2 C V^2, so bulk on the higher-voltage side stores far more
  usable energy than the same capacitance on a low-voltage output.

## Corners for a level-2 simulation
Vin min and max; Iout min (but in CCM if the part has forced PWM) and max; Cout at minimum
effective (tolerance, DC bias, cold) and maximum; L min and max; temperature extremes for ESR.
Record phase margin, gain margin and crossover at each in `analysis/reports/<rail>-loop.md`, then
copy the worst into the rail file's [loop] with `margin_source` pointing at the report.
