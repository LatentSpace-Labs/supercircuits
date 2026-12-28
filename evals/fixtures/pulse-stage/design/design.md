# Pulse stage: 25 A, 30 ns pulses into a laser diode, made-up board

Status: approved by Emil on 2026-12-09, revision A. Schematic signed 2026-12-14.
Tier: T3 (pulsed current, laser)

| ID | Requirement | Limit |
|---|---|---|
| REQ-1 | Bank voltage at J1 | 62 V |
| REQ-2 | Pulse current | 25 A nominal, 30 ns, 1 kHz |
| REQ-3 | Rise time 10-90 % | 6 ns max |
| REQ-4 | Laser, soldered to J2 directly | drops 10 V at 25 A, 0.6 nH with its leads |

Bank C1-C4, ballast R1-R4 in parallel (2.05 ohm), laser at J2, switch Q1 to ground. The pulse current returns to the bank through the
ground plane on In1. The loop budget is 5.0 nH: laser 0.6 nH, packages 0.9 nH, board 3.5 nH (drives/pulse.toml). Emil keeps the fab's stack in fab.md.
