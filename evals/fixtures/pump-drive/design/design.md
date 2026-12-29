# Pump drive: runs a 24 V transfer pump from a contact or RS-485, made-up board

Status: approved by Lena on 2026-12-08, revision A. Connection table reviewed and signed by Lena 2026-12-15. No drawing yet.
Tier: T2

## 2. Why this board
The pump is switched by a relay today. When the pump jams, the fuse in the cabinet blows and the line stands until an electrician comes.

## 3. Requirements
| ID | Requirement and condition | Limit |
|---|---|---|
| REQ-1 | Supply at J1 | 24 V DC, 20 to 28 V, reversed polarity survives |
| REQ-2 | Pump current, running | 5 A continuous, 7 A for 1 s at start |
| REQ-3 | Pump off on overload, by hardware, stays off until cleared | trips at 8 A +/-10 %, within 100 us |
| REQ-4 | Pump off when the dry-run float opens | within 0.5 s |
| REQ-5 | RS-485 to the line, state and pump current | 19200 baud |

## 5. How it behaves
| State | Pump | LEDs | Leaves it when |
|---|---|---|---|
| Off | off | both off | start contact closed, or start over RS-485, and the float is closed |
| Running | on | green on | start contact open or stop: Off. Float open for 0.3 s: Dry. Latch set: Tripped |
| Dry | off | green blinks | float closed for 5 s and the start is given again: Running |
| Tripped | off, by hardware | red on | start contact open, then closed: the processor pulses CLR_N, then Running |
After three trips in 60 s it stays Tripped until power is cycled or RS-485 clears it.

## 6. How each block works
- **Input and supplies.** F1 5 A slow, TVS D1, Q1 blocks reversed polarity, U1 makes 5 V (400 kHz), U2 makes 3.3 V.
- **Pump switch and overload latch.** Q2 switches the pump's minus side, D3 catches its turn-off current. R9 (10 mohm) senses it,
  U4A multiplies by 25: 0.25 V per A. U4B compares with 2.0 V from the 5 V rail: 8 A. It sets latch U5; its TRIP output holds driver U3 off.
- **Controller.** U6. PUMP_ON has a pull-down: the pump is off while the processor starts. IADC reads the pump current, 7 V would be over range.

## 8. Pins of U6
| Pin | Net | At reset | Level |
|---|---|---|---|
| PA0 | IADC | in | 0.161 V per A |
| PA1 | PUMP_ON | high-impedance, 10 k pull-down | high = pump on, if TRIP is low |
| PA2 | CLR_N | high-impedance, 10 k pull-up | low = clears the latch |
| PA3 | TRIP3 | in | high = tripped |
| PA4, PA5, PA6 | TX, RX, DE | DE pulled low | RS-485 |
| PA7, PA8 | LED_RUN, LED_TRIP | off | high = on |
| PA9, PA10 | START_N, DRY | in | low = start contact closed; low = float closed, liquid there |
