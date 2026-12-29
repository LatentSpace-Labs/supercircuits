# Insulation coordination

Required values come from the governing standard's tables. This file says what to look up and
what changes the answer; it gives no table values.

## Inputs that select the table row
| Input | Notes |
|---|---|
| Governing standard and edition | Product standards reference IEC 60664-1 differently, and some add their own tables (medical is much larger). Contracts may also call IPC-2221 spacing. |
| Insulation grade | Functional, basic, supplementary, reinforced (often twice basic for creepage, a higher row for clearance), double. |
| Working voltage | rms for creepage, peak and recurring peak for clearance; include ripple, overshoot and high line. |
| Transient | Overvoltage category of the supply. A DC bus derived from mains inherits the mains transient. |
| Pollution degree | 2 for most indoor electronics; 3 where condensation or conductive dust is possible; 1 only inside a qualified coating or potting. |
| Material group | From the laminate CTI. Unknown CTI is treated as the lowest group. |
| Altitude | Clearance multiplied by the altitude factor above 2000 m (the checker applies IEC 60664-1 Table A.2); creepage is not. |

## Clearance, creepage, distance through insulation
- **Clearance** (through air) is set by the transient; **creepage** (along surfaces) by the
  working voltage, pollution and material. The layout must meet both on every path.
- **Inner layers**: insulation between layers is distance through insulation or a cemented
  joint, with its own rules and fab capability; check what the standard allows for laminate.
- **Slots** interrupt creepage only above a minimum width in the standard; the path goes
  around the slot ends.
- **Under parts**: the shortest path may run pad to pad under a package body.

## Coating and potting
A coating counts only as a qualified system (for example IEC 60664-3 type 1 or 2, or the
product standard's clause) applied over the whole path, with a controlled process. It does not
reach reliably under low-standoff packages or along routed slot edges.

## Parts across the barrier
Isolators, transformers and Y-capacitors need certification for the grade at the working
voltage: VIORM (working), VIOTM (transient), surge rating, package creepage and clearance,
the certificate standard. Y1 for reinforced where the standard asks for it.

## High-voltage parts on one side
- Resistor strings: limiting element voltage per part with derating, and the voltage when one
  part shorts; pulse rating for surges; voltage coefficient for dividers; spacing across each part.
- Capacitors in series: balancing resistors, and voltage on each after a short.
- Partial discharge above roughly 700 V peak in air, worse at altitude and in voids: test
  where the standard requires it.
- Measurement from HV: isolated amplifier or isolated ADC when the low side is accessible;
  a divider failing open must not read as "safe".
