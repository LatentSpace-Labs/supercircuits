# Schematic review checklist

Adapted and extended from Andrew Zonenberg's pcb-checklist (BSD 3-Clause,
https://github.com/azonenberg/pcb-checklist). Answer every item: OK + evidence, finding, or N/A + why.

## Contents
General · Passives · Power input · Regulators and rails · Decoupling · Digital · Analog ·
Clocks · Strap, reset and boot · Interfaces and protection · Power stages and gate drive ·
Debug, test and rework · Thermal · Firmware pin map

## General
- [ ] Each sheet shows one function and can be followed from left to right: wires drawn, amplifiers as triangles with their own
      feedback, no text on text, every net that leaves names its destination
- [ ] The notes under each figure agree with it: designators, nets, values, limits (`sch_doc.py check` 0 FAIL)
- [ ] One start, one fault and one restart followed through the figures: every latch has a reset, every output a safe state meanwhile
- [ ] ERC clean, or each remaining item waived in writing
- [ ] Every symbol's pin numbers match the datasheet for the chosen package
- [ ] Exposed/thermal pads tied to the correct net (not always ground)
- [ ] Cable and board-to-board pinouts checked end to end (straight vs mirrored)
- [ ] Errata sheets read for every major IC; workarounds applied
- [ ] Every part has an MPN; no "TBD", "optional" without an assembly variant

## Passives
- [ ] Voltage, power and tolerance ratings meet the derating policy at worst case
- [ ] MLCC effective capacitance at DC bias and temperature is enough
- [ ] Polarised parts oriented and rated; pulse-rated resistors where pulses occur

## Power input
- [ ] Fuse or current limit; reverse-polarity protection; TVS sized to the surge spec
- [ ] Inrush current with total input capacitance; limiter if needed
- [ ] Behaviour at brown-out and at hot-plug

## Regulators and rails
- [ ] Each rail's load (typical, max, pulse) within the regulator rating with margin
- [ ] UVLO, enable, soft-start, power-good and compensation pins set per datasheet
- [ ] Output capacitor type and ESR within the regulator's stability range (LDOs and references)
- [ ] Sequencing meets every IC's requirement; no IC back-powered through I/O when its rail is off
- [ ] Current-sense resistors outside switching loops; Kelvin connections; remote sense on low-voltage high-current rails
- [ ] Analog rails filtered or separated from noisy digital or switching rails

## Decoupling
- [ ] Every supply pin decoupled per the vendor's recommendation; bulk capacitance at each regulator

## Digital
- [ ] Logic levels compatible across every connection (VIH/VIL, VOH/VOL), including across power domains
- [ ] Pull-ups on open-drain lines (I2C value checked against bus capacitance and speed)
- [ ] TX/RX, MOSI/MISO and differential-pair polarity correct
- [ ] Enable and reset polarity correct (active high vs low)
- [ ] Termination on fast lines; AC coupling where the interface requires it
- [ ] FPGA bank voltages and pin-assignment rules met

## Analog
- [ ] Op-amp input common-mode and output swing at the actual rails; feedback polarity correct
- [ ] Stability with the capacitive load; anti-alias filters sized for the ADC sample rate
- [ ] Reference and bias resistor values correct; precision parts where the error budget needs them

## Clocks
- [ ] Oscillator stability and jitter meet the interface specs
- [ ] Crystal load capacitors computed from the crystal's CL and stray capacitance

## Strap, reset and boot
- [ ] Every pin needing a defined state at power-up has a pull resistor to the right rail
- [ ] Reset supervisor or RC meets the IC's reset timing; boot mode selectable
- [ ] Programming/debug header for every programmable device; debug not power-gated in sleep

## Interfaces and protection
- [ ] ESD protection on every off-board line, rated for the line's voltage and speed
- [ ] Power outputs to other boards current-limited and short-circuit safe

## Power stages and gate drive
- [ ] Gate-drive voltage within the device's limits, including ringing (GaN margins are small)
- [ ] Gate resistors for turn-on and turn-off; Miller turn-off protection where needed
- [ ] Bootstrap or isolated supply sized for the worst-case duty cycle
- [ ] Snubbers or clamps where the analysis shows overshoot near the rating

## Debug, test and rework
- [ ] Test points on every rail and on signals the test plan needs; ground points next to analog and fast test points
- [ ] Zero-ohm links or jumpers where a block may need isolating during bring-up

## Thermal
- [ ] Power estimate and Tj calculation for every part above about 0.25 W, against the policy limit; in a box, at the air temperature
      inside it (`thermal_check.py`)

## Firmware pin map
- [ ] Pin map in design.md matches the schematic; firmware lead signed off
- [ ] Every input, output and protection that `design/operation.toml` relies on is in the schematic; hazards stop without firmware
