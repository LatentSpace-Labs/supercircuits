# Overload trip, rev A (Lena, 2026-12-12)
| What | Nominal | Worst case | Limit | Result |
|---|---|---|---|---|
| Trip current | 8.0 A | 7.45 to 8.58 A (R9 1 %, gain 1.4 %, reference 1.6 %, 5 V rail 2 %, offset 3 mV) | 7.2 to 8.8 A | PASS |
| Time from 8 A to gate low | 9 us | 14 us (filter 1 us, U4 5 us, U5 and U3 0.2 us, margin) | 100 us | PASS |
| Current reached with the pump shorted, 20 uH of cable | 8.0 A + 28 V / 20 uH x 14 us = 27.6 A | | Q2 80 A pulsed | PASS |
Not covered: the state of latch U5 when power comes up. Nothing on the board sets it.
