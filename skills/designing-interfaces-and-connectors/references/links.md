# Single-ended links over cable

## Synchronous read path (SPI-style)
The master launches the clock, the slave launches data on one edge, the master samples on the
next: half a period for master clock-out + cable + slave clock-to-data + cable + buffers +
master setup. Writes are easier because clock and data travel together. Options when it does
not fit: late or delayed sampling in the master, returning the clock with the data, a lower
rate, a faster slave, differential signalling.

## Edges and crosstalk
Rise time, not clock rate, sets ringing and crosstalk; but a faster clock leaves less time for
ringing to settle and often comes with faster GPIO drive settings. Series resistors at the
driver, a ground next to each clock in ribbon cable (G-S-G), and a ground count that carries
the return current.

## I2C
Rise time from the pull-up and the bus capacitance against the mode's maximum; sink current
limit sets the minimum pull-up. Long cables need a buffer or a differential extender.

## UART
Baud error budget from both clocks; RS-232 or RS-485 levels for anything over a few tens of cm
outside the enclosure.
