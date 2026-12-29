# Reset and supervision

## Supervisor window
- Highest trip (nominal x (1 + tolerance)) must sit below the lowest rail in normal operation
  (regulator tolerance, ripple, load-step dip). Otherwise it resets on a good rail.
- Lowest trip must sit at or above the device's VDD minimum at the clock and flash settings in
  use. Otherwise the device runs out of spec before reset.
- Internal brown-out: same check, with its own (often wider) tolerance.
- Open-drain output where the reset pin is bidirectional (many MCUs pulse it themselves; the
  debugger pulls it). Manual reset through the supervisor gives a timed pulse.
- Supervise every rail whose loss corrupts state (flash writes, external memory).

## Reset pin
Short trace, capacitor at the pin per the datasheet, away from switching and motor traces.
A larger capacitor slows power-on reset and does not cure noise.

## Watchdogs
- Timeout over the watchdog oscillator's tolerance: the shortest timeout must exceed the
  longest feed interval with margin (flash erase, worst interrupt load); the longest timeout
  plus reset time must fit in the time the outputs may stay uncontrolled.
- Feed from the main loop after all tasks check in, never from a timer interrupt.
- Windowed watchdog catches runaway that feeds too fast. External watchdog with its own
  oscillator is independent of the processor's clock and silicon.
- Read reset cause at boot; after repeated watchdog resets, hold outputs safe and report.

## Safe states
Outputs that drive hazards must be safe with the processor in reset, unpowered or running
wrong code: pull resistors on gates, and a hardware limit (thermal cutout, current limit,
interlock, dynamic drive that needs a live toggle) independent of it.
