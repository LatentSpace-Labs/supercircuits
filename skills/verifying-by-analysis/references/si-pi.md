# Signal integrity and power integrity

## When a trace is a transmission line
- Knee frequency of an edge is about 0.35 / t_rise (10-90 %). A 1 ns edge has significant
  content to about 350 MHz whatever the clock rate.
- Treat a trace as a transmission line when its delay exceeds roughly 1/6 of the rise time.
  Signals travel about 15 cm/ns in an FR-4 inner layer (stripline, Er about 4) and somewhat
  faster on outer layers (microstrip). Velocity = c / sqrt(effective Er); use the fab's stackup values.
  Then: controlled impedance, termination, and a continuous reference plane.

## Pre-layout SI
- Use IBIS models for the drivers and receivers; simulate the topology (point to point,
  fly-by, multi-drop) with estimated lengths; choose termination and drive strength.
- Write constraints from the results: impedance, length or skew limits, maximum stubs,
  spacing to aggressors. These go into the layout constraints and the ledger.

## Post-layout SI
- Re-simulate critical nets with extracted geometry; check eye or timing margins against
  the interface spec.

## Return paths and crosstalk
- Every fast signal needs a continuous return path in the adjacent plane; no routing across
  plane splits; stitching vias (or capacitors between different planes) at layer changes.
- Spacing of about 3x the trace width (3W) is a common starting rule for crosstalk; verify
  critical pairs by simulation.

## Power integrity (PDN)
- Target impedance: Z_target = (V_rail x allowed ripple fraction) / transient current step.
  The PDN impedance must stay below Z_target from DC up to the frequency where the IC's
  package takes over.
- The regulator covers low frequency, bulk capacitors the middle, MLCCs and plane
  capacitance the high end. Mounting inductance (pad, via, plane spreading) often dominates
  a capacitor's high-frequency behaviour: short wide connections, vias at the pad ends or via-in-pad.
- DC drop (IR drop) analysis for high-current rails: copper width, plane necks, via counts.
