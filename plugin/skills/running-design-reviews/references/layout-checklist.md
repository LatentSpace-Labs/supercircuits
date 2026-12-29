# Layout review checklist

Adapted and extended from Andrew Zonenberg's pcb-checklist (BSD 3-Clause,
https://github.com/azonenberg/pcb-checklist).

## Contents
General · Placement and mechanical · Power and high-current · Decoupling · Fast signals ·
Sensitive analog · Thermal · Footprints · Assembly features · Silkscreen and documentation · CAM

## General
- [ ] Schematic review signed off, including pin swaps made during layout
- [ ] `pcb_tool.py check` 0 FAIL on this board file, or DRC clean with the fab's rule set; every UNVERIFIED line answered
- [ ] Fab limits in the rules match the fab's page for the service being ordered
- [ ] Layout constraints file (layout-for-performance) met, item by item

## Placement and mechanical
- [ ] Outline, mounting holes and connector positions match the box (`enclosure_check.py check` with `[board] file`, or a STEP check)
- [ ] Height zones, keep-outs, card guides and enclosure ribs respected
- [ ] Clearance for mating connectors, screw heads and probe tips
- [ ] MLCCs away from board edges, V-scores and mouse bites; oriented to reduce bending stress
- [ ] User-facing parts (LEDs, buttons, connectors) on the correct side

## Power and high-current
- [ ] Copper width and via count sized for the current (IPC-2152) and voltage drop
- [ ] High di/dt loops (switching cells, gate drives, pulsed loads) as small as the analysis requires
- [ ] Switch nodes small and away from sensitive traces; Kelvin routing to sense resistors
- [ ] Creepage and clearance met where voltage requires (compliance checklist): between nets, between the pads of one part, to the board
      edge, and to copper on the layers above and below
- [ ] No low-level or feedback track under a high-voltage pad; each plane still in one piece where its return current runs

## Decoupling
- [ ] Capacitors at the pins they serve, smallest values closest; low-inductance via placement

## Fast signals
- [ ] Impedance targets match the fab stackup (solder mask included in the calculation)
- [ ] Continuous reference plane; no crossing of plane splits; stitching vias at layer changes
- [ ] Differential pairs routed together, skew and length within constraints
- [ ] Spacing to aggressors per constraints; stubs within limits
- [ ] Edge-launch connectors: fab can bring copper to the edge; plane cut-outs under wide pads where needed

## Sensitive analog
- [ ] Separated from switching and digital noise sources; guard rings or shields if the analysis calls for them

## Thermal
- [ ] Thermal vias and copper area under hot parts as the thermal analysis assumed
- [ ] Thermal reliefs on plane connections except where the plane is the heat sink
- [ ] Thermal balance on small two-terminal parts (tombstoning)

## Footprints
- [ ] Every footprint checked against the datasheet land pattern and the chosen package
- [ ] Pin 1 and top/bottom view orientation confirmed; 3D models checked for collisions
- [ ] (Recommended) 1:1 print checked against physical parts for new footprints

## Assembly features
- [ ] Fiducials (global and local for fine pitch), asymmetric
- [ ] Paste: segmented apertures on large exposed pads; no paste on test points or edge fingers
- [ ] Via-in-pad capped or filled where paste would wick

## Silkscreen and documentation
- [ ] Reference designators readable with parts fitted and not on pads or vias
- [ ] Polarity and pin-1 marks present, at the right pin, and visible after assembly
- [ ] Each connector pin labelled with its function, in the words of the person who wires it
- [ ] Ratings and warnings where they are needed: supply range, fuse value, contact rating, high voltage, hot parts
- [ ] Board name, revision (same as this release), date and a space for a serial number
- [ ] Text height and line width at or above the fab's limits

## CAM
- [ ] Zones refilled and DRC re-run immediately before export
- [ ] Gerbers, drill, pick-and-place and BOM exported together from the saved revision
- [ ] Gerbers inspected in a viewer (layer alignment, drill registration)
