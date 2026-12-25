# Front-end topologies

## Current sensing
- Shunt: value from full-scale sense voltage vs dissipation; TCR is often the deciding term
  (metal strip can be hundreds of ppm/C at low values; foil and some alloys far lower). Kelvin
  pads and symmetric sense routing; no series R on amplifier inputs that draw bias current.
- Amplifier: current-sense amp (common-mode range, survival range, CMRR at the switching
  edge), or difference amp. Output swing to the rails decides whether zero is readable: an
  offset on the reference pin keeps the output off the rail.
- Fast protection belongs in a comparator path, not the ADC path.

## Transimpedance (photodiode)
- Rf sets gain; Cf sets bandwidth and stability. Cf_min = sqrt(Cin / (2 pi Rf GBW)) for about
  45 degrees; use margin. Cin = diode at its bias + op-amp input + stray.
- Op-amp: low bias current (CMOS or JFET) when the minimum photocurrent is small; GBW enough
  for the bandwidth; voltage noise times (1 + Cin / Cf) dominates at high frequency.
- Dynamic range: one linear 12-bit range spans about 3 decades poorly at the bottom. Options:
  a parallel high-gain channel, switched Rf (switch R and C, glitches), log amp (bandwidth
  falls at low current).
- Offset: dark reading and subtraction; bias on the non-inverting input keeps the output off
  the rail.

## References
Initial accuracy, drift by the box method, long-term drift, thermal hysteresis, noise, load
regulation, output capacitor for stability. An LDO rail is not a reference.

## Anti-alias filtering
Bandwidth above fs/2 aliases. Filter before the ADC driver for low cut-offs; the RC at the
pin is for kickback, not for anti-aliasing at low frequencies.
