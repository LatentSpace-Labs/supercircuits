# Laser diodes and quantum cascade lasers as the load

A laser is destroyed in nanoseconds by things that a resistor or an LED survives. Every limit below comes from **its own datasheet and
the maker's manual**. Without the part number, enter assumed values as assumptions in the ledger, put "laser part number" first in the
design's open points, and do not call a protection level final.

## Ask for, or read
| From the laser's datasheet | Because |
|---|---|
| Voltage and slope resistance at the pulse current, lowest and highest part, over temperature | Bank voltage, headroom, and the current error of a ballast stage |
| Maximum current **at this pulse width and duty** | The hardware ceiling. Optical output of a diode laser and heating of a QCL set different limits |
| Shape of the V-I curve above the operating point | A QCL can enter **negative differential resistance** above its maximum current: its voltage falls as the current rises, so a voltage drive runs away. Keep the ceiling below it, also with overshoot |
| Reverse voltage limit, also for a few ns | Often only a volt or two. The turn-off of an inductive loop drives the laser in reverse |
| Which terminals are joined to the case or the mount | Decides low-side or high-side switching, and what a slipped wire does |
| Capacitance, package inductance, connection | Edge and overshoot; the package can be most of the loop |
| Static discharge rating, storage with terminals shorted | Handling, connector order, a bleed resistor across the laser |

Light is a separate hazard: interlock, emission indicator and safety class belong to a laser-safety review, not to this skill.

## Loop and edge
- The loop is bank, ballast, **laser, its package and its connection**, switch, sense resistor. With a ballast the rise is 2.2 L / R_loop
  (`control = "ballast"` in the worksheet), so a higher bank voltage at the same current buys speed only through a larger ballast.
- Compare the rise with the **shortest** pulse: with tau = L / R the current reaches 1 - exp(-t / tau) of its final value. A pulse of
  2.3 tau peaks at 90 %.
- Give the connection its share of the inductance budget in writing. Wires cost roughly 1 nH per mm for a single conductor, less as a
  close pair, and least as a wide strip above its return. Measure the mount with a short in place of the laser.

## Protection
- **Ceiling in hardware**: bank voltage limit or comparator that firmware cannot raise, set per laser before it is connected.
- **Width and duty in hardware**: a pulse limit at the longest allowed pulse and a trip on average duty. A stuck trigger must not reach the laser.
- **Overshoot counts as current**: simulate at the lowest load resistance and the highest inductance; the peak stays below the ceiling.
- **Reverse**: simulate the laser's own junction voltage at turn-off, inside the package inductance, not at the terminals. A fast diode across the
  laser clamps it, but adds capacitance and slows the fall; it must sit at the laser, because a diode behind a cable does not see the transient.
- **Order**: start disarmed, bank empty; connect the laser shorted; the bank discharges when the interlock opens.

Answer each fault for the laser and for the board:
| Fault | What to work out |
|---|---|
| Laser shorted | bank / R_loop for the hardware pulse limit; how it is noticed |
| Laser open | drain and terminal voltage; no pulse charge: trip |
| **Cathode to ground** (low-side switch) | The switch is bypassed: the whole bank empties through the laser, with only the ballast to limit it. No gate-side protection acts. Cover the connection, keep the bank small, add a high-side switch, or tell the person that it is not protected |
| Anode to ground, or case touching a grounded mount | bank shorted through the ballast |
| Laser connected the wrong way round | bank voltage in reverse: keyed connector, or accepted by name |

## Setting and measuring the current
- A ballast stage sets voltage, not current: laser voltage changes between parts and with temperature. Say how the current is known for each
  pulse, and what the first pulse does before any correction.
- For pulses too short for the ADC, integrate the sense voltage and read the **charge**. It includes a fixed part Q0 from the edges, the
  turn-off and the integrator, which depends on wiring and laser. **Calibrate at two widths**: Q1 = I t1 + Q0 and Q2 = I t2 + Q0, so
  I = (Q2 - Q1) / (t2 - t1) and Q0 follows. Do it at several currents, with the real laser and connection. Dividing the charge of one width by
  its time puts Q0 into the current, and the error grows as the pulse gets shorter.
- Check it against an independent current probe or coaxial shunt with enough bandwidth (`measuring-fast-edges.md`).
- First bring-up on a dummy: a resistor with a series diode in the laser's footprint, then an old or cheap laser, then the real one.
