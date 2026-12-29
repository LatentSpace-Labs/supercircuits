# Differential buses

## RS-485
- Termination: impedance-matched resistor at the two physical ends only (switchable on a node
  that may be at an end). Every receiver adds a unit load: 12 kohm per UL.
- Driver load: terminations, receivers and any bias in parallel must stay at or above the load
  the driver is specified into (54 ohm in the standard test).
- Fail-safe: receivers with built-in fail-safe handle idle and open buses. Otherwise one node
  biases the bus (pull-up on A, pull-down on B) so the idle differential with both
  terminations exceeds 200 mV at the minimum bias supply.
- Rate x length: about 1e8 bps m for 24 AWG twisted pair is a guideline; the cable's
  attenuation and the transceiver's edge rate decide. Slew-limited parts cap the rate.
- Ground: a signal common conductor keeps the common-mode voltage within -7 to +12 V;
  isolate the port when grounds can differ by more.

## CAN
- Two 120 ohm terminations at the trunk ends: 60 ohm across CANH-CANL with power off. Split
  termination with a capacitor to ground improves emissions.
- Stubs short; limits depend on bit rate and come from the physical-layer standard or the
  transceiver note. Daisy-chain where you can.
- Bit timing: sample point, synchronisation jump width, oscillator tolerance on every node.
- Ground offset and common-mode range of the transceiver.

## Isolation
Isolated transceivers or isolators plus isolated power when grounds differ or the standard
requires it. The barrier rating comes from the governing standard
(designing-for-high-voltage-and-emc). Bus-side protection references the isolated ground.

## Debug
Power-off resistance across the bus, far-end scope of the differential at temperature, error
counters, one change at a time (debugging-hardware).
