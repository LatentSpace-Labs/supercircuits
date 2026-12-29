# Capacitors in a PDN

## Effective capacitance
- Class II ceramics (X5R, X7R, X6S) lose capacitance with DC bias; smaller packages for the
  same value and voltage lose more. Read the maker's curve at the rail voltage (vendor tools
  publish them per MPN).
- Add tolerance, temperature coefficient over the range, and aging (per decade-hour).
- Class I (C0G) and polymer or tantalum parts barely change with bias.

## ESR
Ceramics have very low ESR, which makes sharp peaks. Polymer and tantalum bulk with a known
ESR damp them. Controlled-ESR ceramics exist for the same purpose.

## Mounted ESL
Mounted inductance = part ESL + pads + trace to the via + vias + spreading in the planes.
Mounting usually dominates: vias in or beside the pads, two or more vias per pad, short pad-
to-via distance, the capacitor on the side nearer the power-to-ground pair. Reverse-geometry
and multi-terminal parts lower part ESL. Each value you assume becomes a layout constraint.
