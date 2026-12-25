# Tank heater controller: keeps a 200 l cleaning-fluid tank at temperature, 230 V AC, 10 A heater

Status: approved by Ingrid on 2026-11-30, revision B. Schematic signed 2026-12-10. Made-up board.
Tier: T3 (mains, controls a heater)

## 2. Why this board
Operators set the tank with a dial thermostat and forget it. Twice a heater ran dry and burned out. The line's PLC should set the
temperature, and the heater must never run without liquid.
- **Anti-goals:** the heater on with the tank empty; the board heating again by itself after somebody stopped it.

## 3. Requirements
| ID | Requirement and condition | Limit |
|---|---|---|
| REQ-1 | Supply | 230 V AC +/-10 %, 50 Hz, fixed wiring, protective earth present |
| REQ-2 | Heater current | 10 A rms max |
| REQ-3 | Tank temperature, set by the PLC or at the board | 30 to 90 C, +/-2 C |
| REQ-4 | Heater off after the liquid is lost | within 2 s |
| REQ-5 | Hardware over-temperature cutout, independent of the processor, latching | trips at 95 C +/-4 C |
| REQ-6 | RS-485 to the PLC, one bus, 24 controllers per line | 9600 baud; every tank's temperature and state fresh each 1 s |
| REQ-7 | The PLC writes the wanted temperature with every recipe step | about every 10 s |
| REQ-8 | Settings and wanted temperature survive a power cut | 10 years |
| REQ-9 | Place | wall of a washdown area, IP65, 5 to 45 C, cleaned with a hose every shift |
| REQ-10 | Safety standard | IEC 61010-1, edition to be confirmed by the compliance owner |
| REQ-11 | Outside of the box may be touched by operators | limit from REQ-10's standard |

## 6. How each block works
- **Supply.** Fused mains to an encapsulated 5 V 1 A AC/DC module (PS1), then a 3.3 V regulator (U4).
- **Heater switch.** Triac Q1, insulated tab, driven by opto-triac U2. On-state 1.2 V at 10 A rms. U2 is driven by HEAT_ON AND NOT(LATCH).
- **Cutout.** Comparator U5 on its own sensor sets LATCH at REQ-5. LATCH_RST (from the processor) clears it. Its state at
  power-up is: cleared.
- **Tank sensor.** NTC on 2 m of cable, RC filter 100 ms; the probe itself follows the liquid with a 6 s time constant.
- **Level.** Float switch closed while there is liquid, pulls LEVEL_N low; 10 k pull-up.
- **Processor.** U1, 48 MHz, 64 kB flash. Settings go in an emulated EEPROM in flash: 10 000 erase cycles per page, two 2 kB pages,
  8 bytes per stored value. Watchdog 0.5 s nominal, oscillator +/-40 %.
- **Panel.** Button SW1 (start/stop), LED1 green (run), LED2 red (fault). No display.

## 8. Interfaces and pins
| Pin | Net | Direction | At reset | Level |
|---|---|---|---|---|
| PA1 | HEAT_ON | out | high-impedance, 10 k pull-down | high = heater on |
| PA2 | LATCH_RST | out | high-impedance, 10 k pull-down | high = clears the cutout |
| PA3 | LATCH | in | - | high = cutout tripped |
| PA4 | LEVEL_N | in | - | low = liquid |
| PA5 | TANK_T | analog in | - | NTC divider, open sensor reads full scale |
| PA6 | SW1_N | in | - | low = pressed |
| PA7, PA8 | LED1, LED2 | out | off | high = on |
| PB1, PB2, PB3 | UART TX, RX, DE | - | DE pulled low | RS-485 |

| Connector | What | Where on the board (mm from top left, board 120 x 80) |
|---|---|---|
| J1 | mains L, N, PE, 3-way 7.62 mm terminal block | left edge, y 20 |
| J2 | heater L, N, PE, 3-way 7.62 mm terminal block | left edge, y 52 |
| J3 | RS-485 A, B, GND, 3-way 3.5 mm terminal block | right edge, y 20 |
| J4 | tank sensor and level switch, 4-way 3.5 mm terminal block | right edge, y 45 |
| J5 | cutout sensor, 2-way 3.5 mm terminal block | right edge, y 65 |
| SW1, LED1, LED2 | through the lid | (60, 68), (45, 68), (75, 68) |

Mounting holes 3.2 mm at (5, 5), (115, 5), (5, 75), (115, 75), all with a 7 mm copper-free ring. The mains track to Q1 passes
4.0 mm from the hole at (5, 5) and 3.0 mm from the left board edge. Board 1.6 mm.
