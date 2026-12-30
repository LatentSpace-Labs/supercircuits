# ESD at ports

## The threat
IEC 61000-4-2 contact discharge: sub-ns rise, first peak around 3.75 A per kV, about 2 A per
kV at 30 ns and 1 A per kV at 60 ns (check the edition's table). So an 8 kV contact test
drives about 16 A at 30 ns. The protected pin sees the clamp's voltage at that current plus
L di/dt of the path.

## Choosing the clamp
- Read the clamp voltage from the TLP curve (100 ns transmission-line pulse) at the 30 ns
  current, not the "IEC rating" headline: that says the TVS survives, not what the pin sees.
- Compare it against the protected IC's limit on that pin (absolute maximum, or its own
  TLP or system-level ESD data). A series resistor between clamp and IC shares the current.
- Capacitance per line within the interface budget (high-speed pairs often a few pF, matched).
- Standoff above the line's working range, including common-mode range (asymmetric parts
  exist for bus interfaces).

## Layout
- Clamp at the connector, before anything else; the trace runs through the clamp pads
  (flow-through), no stub.
- Clamp ground to the chassis-bonded I/O ground with short paths and several vias.
- Connector shells bonded to the enclosure at the panel; board ground to chassis at the I/O
  edge. A discharge to the shell should never cross the logic ground.
- Keep unprotected traces short and away from other signals.

## Evidence
Datasheet TLP data plus layout is design evidence. The gun test on the built product, at the
points and criteria the test plan names, is the evidence that counts.
