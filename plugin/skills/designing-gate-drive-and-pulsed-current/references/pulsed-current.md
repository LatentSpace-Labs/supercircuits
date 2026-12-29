# Pulsed-current stages

## Current control
| Method | Edges | Flatness | Loss | Notes |
|---|---|---|---|---|
| Switch + ballast, bank voltage trimmed by a slow loop | 2.2 L / R_loop | Droop and load Vf drift | Ballast I^2 R | Robust; current moves with load voltage |
| Linear current sink (FET in saturation, sense resistor feedback) | Slow (hundreds of ns) | Best | Full headroom x I in the FET | SOA at the pulse width is the limit; GaN rarely characterised for it |
| Resonant or inductor-charged | Very fast | Shape set by L-C | Low | Fixed pulse shape; complex fault cases |

## Storage
- Charge per pulse Q = I x t_pulse; droop = Q / C_effective (ceramic DC-bias retention at the
  bank voltage). End-of-pulse voltage must exceed load voltage plus I x R_loop, less the current droop that the flatness
  requirement allows (`i_droop_max`).
- Recharge: resistor RC against the period, or a current-limited charger. A plain boost charger
  has an input-to-output path: inrush at power-up hits the supply.
- Supply average: energy per pulse x rate / charger efficiency, against what the supply can give.
- A longer pulse at the same rate multiplies charge, droop, recharge current, switch energy and
  load energy by the same factor. Re-run every row.

## Loop inductance and edges
- **Ballast stage**: the current settles at (V_bank - V_load) / R_loop with tau = L / R_loop, so the 10-90 % rise is 2.2 L / R_loop.
  Example: 6 nH and 2 ohm at 40 V headroom and 20 A is 6.6 ns, not the 3 ns of L x I / headroom.
- **Regulated stage**: the full headroom drives the inductance until the loop takes over: about L x I / headroom at low loop
  resistance, plus the delay of the loop itself.
- The switch's own edge adds in quadrature (`t_switch`). Close to the limit, simulate with the real gate drive.
- The budget includes the load and its connection;
  a cable is usually the largest term. Put the switch at the load, bring only charge, trigger
  and sense over the cable.
- Power loop as a flat sheet with its return on the adjacent layer; storage ceramics and clamp
  within a few mm of the switch.

## Clamps and turn-off
- Energy 1/2 L I^2 at turn-off: clamp diode to the bank, RC snubber or TVS, rated for the
  peak current and energy at the repetition rate. Drain peak goes into the derating row.

## Current sense
- Sense resistor in the source path adds common-source inductance to the gate loop: route the
  gate return to the source side of the resistor, or sense elsewhere (high side, current
  transformer for AC, coaxial shunt for characterisation).
- Sample inside the flat part of the pulse; filter for the ADC without delaying fault response.

## Faults (answer each)
Shorted load (current = V_bank / R_loop: SOA for the hardware on-time limit), open load (drain
voltage, clamp), stuck trigger (hardware on-time limit independent of firmware), bank
overvoltage (charger stop), supply loss mid-pulse, start-up with the bank charged and the driver
unpowered (gate pull-down), and the load's own failure mode (what it does to the stage).
