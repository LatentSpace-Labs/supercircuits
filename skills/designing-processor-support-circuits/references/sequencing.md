# Sequencing, straps and debug

## Power sequencing
- Rules come from the device datasheet's power-on and power-off section: order, minimum gap,
  ramp time limits (monotonic), maximum difference between rails during ramp.
- Simultaneous enables give an order set by soft-start times and loads: not controlled.
- Power-good to enable chains order power-up. Power-down happens when the input collapses: all
  converters lose input together and rails decay at rates set by their load and capacitance.
  If the device needs a power-down order, use a sequencer with reverse-order shutdown and an
  input-fail detect with hold-up, or a PMIC that does it.
- Back-powering: another device driving pins of an unpowered bank pushes current through its
  ESD diodes and can partly power it. Same rail, buffers with power-off protection, or order.
- Release reset or configuration only when all rails are good.

## Straps and boot
Strap pins are sampled at reset: check their level with the pull resistor against the
leakage and against anything connected that drives them during reset. Boot source selection
for production programming and field recovery.

## Debug
Keyed header with a standard pinout, reference voltage pin, reset connected. Decide whether
debug stays enabled in production and how readout protection is set.
