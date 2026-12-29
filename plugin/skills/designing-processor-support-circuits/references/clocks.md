# Clocks

## Crystal oscillators (Pierce)
- Load: CL = C1 C2 / (C1 + C2) + Cstray, so with C1 = C2: C = 2 (CL - Cstray). Cstray (pins,
  traces) is 2-7 pF typically; estimate it, then measure the frequency on the first board and
  adjust. Pulling in ppm per pF from the crystal datasheet tells you how much it matters.
- Start-up margin: gm_crit = 4 ESR (2 pi f)^2 (C0 + CL)^2 with ESR and C0 at their maxima.
  Vendors give either a maximum gm_crit the oscillator supports, or the oscillator's gm, in
  which case a gain margin gm / gm_crit of at least 5 is the usual rule. 32.768 kHz drive
  modes change the limit: say which mode firmware must select.
- Drive level: power in the crystal from the measured swing; over the crystal's maximum
  ages or cracks it. A series resistor on the output reduces it.
- Accuracy budget: tolerance + temperature + aging + load error. USB, CAN and UART have limits.

## Alternatives
Oscillator modules or MEMS oscillators remove the margin question at the cost of current and
price; check their start-up time and jitter if they clock converters or SerDes.

## Layout
Crystal and caps next to the pins, ground guard tied to the oscillator ground, no signals
underneath or alongside, no vias in the loop.

## Test
Frequency on a clock-out pin; margin by a series resistor test (start-up with added ESR) at
cold, which is where crystals fail to start.
