# Ringing: measure L and C, then damp

A ring at f_r is an L-C pair: f_r = 1 / (2 pi sqrt(L C)).

## Find C and L on the bench (no assumed values)
1. Measure f_r with a good probe setup (measurement.md).
2. Add a known low-ESL C0G capacitor C_add directly across the ringing node (for a switch node,
   across the off device). Measure the new frequency f_2.
3. C_par = C_add / ((f_r / f_2)^2 - 1). If C_add was chosen so f_2 = f_r / 2, C_par = C_add / 3.
4. L = 1 / ((2 pi f_r)^2 C_par); Z0 = sqrt(L / C_par).

## RC snubber from the measured values
- R about Z0 (gives near-critical damping of that tank).
- C_snub 3-4 x C_par (enough that R dominates at f_r; more just adds loss).
- Loss: P = C_snub x V^2 x f_sw (both edges, hard switching). Size R's package for it, and
  check the pulse rating.
- Mount it across the device with the shortest loop; a snubber through vias or a long trace
  adds the inductance it is meant to damp.

## Before damping, ask whether the loop can be smaller
The cheapest fix is less L: a small high-frequency input capacitor next to the switching pair,
the hot loop on adjacent layers. Slowing the edge (gate resistance, a bootstrap resistor)
trades switching loss for overshoot. The device voltage rating with derating (policy) decides
whether any of this is enough, or the part must change.

## After the fix
Re-measure peak voltage at worst-case input and load; record it against the derated rating in
the converter or gate-drive worksheet and the ledger's [stress.*].
