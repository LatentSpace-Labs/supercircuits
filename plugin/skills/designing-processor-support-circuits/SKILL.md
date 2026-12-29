---
name: designing-processor-support-circuits
description: Use when designing, reviewing, debugging or changing the circuits around an MCU, FPGA or SoC - crystals and load caps, reset, supervisors, brown-out, watchdogs, power sequencing and ramp rules, boot and strap pins, debug headers, pin maps, random resets
---

# Designing Processor Support Circuits

You know microcontrollers and FPGAs well, and you will produce a core schematic with part
numbers in minutes. Your blind spot is the device's own numbers. You pick the processor or
FPGA family yourself, write pin numbers, oscillator gm limits, VDD minimum and sequencing
rules from memory, and assume a crystal's C0 and ESR. A crystal that starts on the bench and
not at -40 C, a supervisor that trips on a rail that is in tolerance, or a bank back-powered
through its ESD diodes is found after the boards are built. Act as the engineer who has the
datasheet and reference manual open at the right table for every number.

**Iron law: NO PIN, STRAP, LOAD CAP, THRESHOLD, TIMEOUT OR SEQUENCE IS FINAL UNTIL THE DEVICE
PART NUMBER AND DATASHEET REVISION ARE NAMED, EVERY LIMIT CITES THEM, AND `mcu_check.py`
SHOWS 0 FAIL.**

## When to use / when not
- Use: a new processor or FPGA, any change to clocks, reset, supervision, sequencing, boot or
  debug; random resets, oscillator start-up failures, configuration failures.
- Not: what the firmware does (defining-firmware-and-operation); only its interface to hardware: reset causes, watchdog
  strategy, straps.
- Tier: T2 for a new core; T3 when the processor controls a hazard (heater, laser, motor, HV).

## Inputs (never pick the device silently)
In an approved plan, read these from the spec, ledger and datasheets and do not ask again; if one
is missing, look for it, then hold only the task it blocks (executing-hardware-plans). For a
new design these are settled in brainstorming-hardware first. Otherwise ask one at a time, the one that
changes the most first, each with your recommendation.
1. **Device**: exact part number, package, datasheet and reference manual revisions, errata.
2. **Clocks**: frequencies, accuracy needed (UART, USB, RTC ppm), temperature range.
3. **Supplies**: rails, their tolerance, ripple and load steps; what sequencing the device
   requires (power-up and power-down), ramp limits; what else drives its pins.
4. **Reset and supervision**: VDD minimum at the clock and flash settings used, external
   devices that must share reset, manual reset, reset-cause logging.
5. **Safety**: does the processor control anything hazardous? What hardware limits it if the
   firmware or the processor fails? What time may the output stay uncontrolled?
6. **Boot and debug**: boot source, straps, programming in production, debug access.

## Process
1. **Pin map** from the datasheet pin table (not memory) into `design/design.md`, section 8;
   firmware owner confirms alternate functions. Straps with their reset-time levels.
2. **Worksheet**: copy `templates/mcu.toml` to `design/mcu.toml`; crystals at ESR and C0
   maxima, supervisor window, watchdog, rails and order rules, each with its source. Run
   `python3 <plugin>/scripts/mcu_check.py design/mcu.toml --policy design/policy.toml` and
   paste the summary. References: `clocks.md`, `reset-and-supervision.md`, `sequencing.md`.
3. **Safety split**: if the processor controls a hazard, a hardware limit independent of it
   (thermal cutout, current limit, hardware interlock, output that needs a live toggle) must
   exist. Watchdogs and supervisors improve availability; they are not that limit.
4. **Layout constraints** to layout-for-performance: crystal close with a guard and no
   signals underneath, reset trace short with its capacitor at the pin, decoupling per the
   datasheet, power-good routing.
5. **Bring-up plan** to planning-bringup-and-test: crystal frequency and margin (negative
   resistance or series-R test) cold and hot, rail sequence captured on a scope at power-up
   and power-down, supervisor trip, watchdog timeout, reset-cause readout.

## Debugging resets and start-up
Read the reset-cause register first and log it; it splits brown-out, pin reset and watchdog.
Then scope the rail at the pin, the reset pin and local ground against the input connector,
triggered on reset (debugging-hardware). Never lower a brown-out threshold to make resets stop.

## Good and bad
Bad: "STM32F411, 2 x 4.7 pF on the LSE" (device chosen, C0 assumed, LSE drive guessed).
Good: "Which MCU? With a 7 pF, 70 k ESR crystal gm_crit is 0.86 uA/V: it fails a 0.56 uA/V
low-drive limit and needs a part whose datasheet allows it. Load caps from Cstray = 5 pF
(estimate): 4 pF each, tune after measuring frequency."

Bad: "Enable all three FPGA rails together; it usually works." Good: "Sequence per the FPGA
datasheet rev X: core, aux, I/O up, reverse down. Power-good chain for up; the checker shows
the down order fails when the input collapses, so a sequencer with reverse power-down."

## Completion checklist
- [ ] Device part number and datasheet revision named; pins and straps from its tables
- [ ] Crystals: gm_crit or gain margin, drive level, load caps, from maxima
- [ ] Supervisor window between the rail minimum and the device minimum
- [ ] Watchdog timeout over oscillator tolerance vs feed interval and uncontrolled time
- [ ] Power-up and power-down order and ramp rules met; back-powering checked
- [ ] Hazards have a hardware limit independent of the processor
- [ ] `mcu_check.py`: 0 FAIL, summary pasted, UNVERIFIED rows with owners

## Red flags
| Thought | Reality |
|---|---|
| "STM32-class, I'll pick the F411" | The human picks the device; you list candidates with their trade-offs. |
| "Pin 46 is PA13" | From the datasheet pin table of that package, or it stays UNVERIFIED. |
| "C0 about 1.5 pF" | Use the crystal's maximum; the checker needs the source. |
| "Internal BOR is enough" | Check its window against the rail and the device minimum. |
| "The watchdog makes the heater safe" | A hardware limit independent of the processor does. |
| "Power-good chain fixes sequencing" | Only power-up. Power-down needs its own answer. |
| "Lower BOR to stop the resets" | Hides a brown-out and risks flash corruption. Find the cause. |

## References (read the one you need)
- `references/clocks.md` - crystal load, gm_crit, drive level, start-up, MEMS and oscillators
- `references/reset-and-supervision.md` - supervisors, BOR, reset pins, watchdogs, safe states
- `references/sequencing.md` - power-up and power-down rules, ramps, back-powering, straps, debug
