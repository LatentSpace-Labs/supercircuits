# EMC by design

## Sources and modes
- **Differential mode**: switching current in the input loop; set by input capacitance and the
  converter's ripple current. Dominates at the fundamental and low harmonics.
- **Common mode**: dv/dt of switch nodes through capacitance to chassis (heatsinks, transformer
  interwinding, cables). Dominates at higher frequencies; the most sensitive estimate.
- Light-load modes (pulse skipping, burst) move noise to lower frequencies.

## Input filter
- DM: LC sections with the converter's bulk; CM: choke plus Y-capacitors to chassis (Y limits
  from the safety standard and the platform).
- **Damping**: the filter's output impedance peak must stay below the converter's negative input
  impedance |Zin| = Vin_min^2 / Pin by the policy margin (Middlebrook). Damp with an R-C leg;
  check ESR at cold and hot. The LISN's own inductance can create another resonance.
- Choke: impedance at the frequencies that matter with DC bias and temperature, not the nominal
  inductance; winding capacitance limits high frequency.
- Capacitors: DC-bias derating, voltage rating for input transients, ESL.

## Layout
Smallest switching loops; quiet input side separated from the noisy side; filter at the
connector with its ground at the chassis entry; no traces crossing the filter; shielded
heatsink insulators or transformer shields where CM is the limit; cable shields bonded 360
degrees at entry.

## Evidence
Write each predicted emission with its evidence level (SKILL.md). Pre-scan with a LISN and a
spectrum analyser or EMI receiver before the formal test, at worst-case line and load,
including light load. Near-field probes find sources; they do not give compliance numbers.
