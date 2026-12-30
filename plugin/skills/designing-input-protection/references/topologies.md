# Protection topologies

## Order at the connector
connector -> fuse -> main clamp -> reverse blocker -> series element -> second clamp -> bulk -> load

- The main clamp ahead of the reverse blocker protects the blocker on negative pulses. It must
  then be **bidirectional** (or have a breakdown above the reverse voltage) if reverse
  connection may not draw current; a unidirectional one conducts forward and opens the fuse.
- A clamp after the blocker leaves the blocker alone on negative pulses: it turns off and sees
  the open-circuit voltage.
- Series inductance or resistance between stages lets the first clamp take the energy and the
  second set the voltage. Size the inductor for DC current and for not saturating in the pulse.

## TVS diodes
- Rated by peak pulse watts or amperes **at a stated waveform**. Use the datasheet's rating
  or derating curve at the threat's waveform and temperature.
- Clamp voltage is specified at the rated current; at higher current it rises faster than the
  straight line the checker uses.
- Standoff must be at or above the highest continuous line voltage, including temperature
  (breakdown falls when cold for some families; check the datasheet coefficient).
- Families name different voltages: compare standoff, breakdown min and max, clamp at current.

## Varistors (MOV)
High energy, high clamp ratio, wear with each pulse, capacitance in nF. Good line-earth on AC
mains with a fuse or thermal disconnect; check the pulse-life curve for the number of pulses.

## Gas discharge tubes
For long external cables (telecom, outdoor). Need a follow-on clamp and a series element; on
DC lines check that the arc extinguishes (follow current).

## Active clamps and surge stoppers
A controller holds a series FET in its linear region to cap the output. The FET dissipates
(Vin - Vclamp) x Iload for the surge duration: check it against the SOA curve at that pulse
width and the hot case temperature, with the load type (constant power draws more current as
voltage falls). Set the fault timer longer than the surge if the load must ride through it,
and check that an output short for that time is also inside SOA. Two stages split the power.

## Reverse polarity
Series diode (simple, drop), P-FET (cheap, slow, gate clamp needed), N-FET ideal-diode
controller (low loss, fast reverse turn-off). Check Vds against the worst negative pulse the
blocker sees, and the body diode in forward surge current.

## Fuses
- Pulse I2t over all pulses of one polarity against the melting I2t, derated by the maker's
  pulse-cycle curve (the policy fraction is a starting point, not the curve).
- DC breaking rating at the highest line voltage, and the time-current curve for real faults.
