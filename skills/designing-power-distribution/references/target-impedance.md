# Target impedance and the band

- Z_t = V_rail x allowed ripple-and-noise fraction / transient step. Split the allowance
  between steady ripple and transient droop if both are significant.
- Low end: below the regulator's loop crossover its closed-loop output resistance holds the
  rail; above it the regulator looks inductive and the bulk capacitors take over.
- High end: above a frequency set by the package and die capacitance, the board cannot help;
  the vendor's PDN guide gives it, and also gives recommended counts.
- Flat is not required; staying under Z_t across the band is. A narrow peak excited by a load
  that repeats at that frequency still rings.

## Anti-resonance and damping
Two groups resonate in parallel between their series resonances: the lower group's ESL
against the upper group's capacitance. The peak is about L / (C x R_total). Ways down:
- lower the inductance (fewer mounting nH, more vias, thinner power-to-ground spacing)
- fill the gap with intermediate values
- add damping: bulk capacitors with controlled ESR near sqrt(L/C), or a resistor in series
  with one capacitor group
More capacitors of the same value lower the impedance but move the peak; check the whole band.

## Bulk charge
C >= I_step x t_response / allowed droop, where t_response is the regulator's response time.
