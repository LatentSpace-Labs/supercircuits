# Relay node rev A - test plan
Lot of 200, one operator. Not ordered yet.

| Test ID | Spec | What | Predicted | Limit |
|---|---|---|---|---|
| T-1 | REQ-P1 | Resistance +12V to GND, no power | 3.9 kohm | over 1 kohm |
| T-2 | REQ-P1 | Input current at 12 V, relay off | 14 mA | 8 to 25 mA |
| T-3 | REQ-P1 | 3.3 V rail | 3.30 V | 3.20 to 3.40 V |
| T-4 | REQ-O1 | Relay on: COM to NO closed, COM to NC open | 0.05 ohm | under 0.2 ohm |
| T-5 | REQ-P1 | Input current, relay on | 27 mA | 20 to 40 mA |
| T-6 | - | SENSE follows R3 | 11.9 V | 11 to 12.5 V |

Tallest parts: K1 12.5 mm, J1 and J2 11 mm above the top. Solder joints up to 2.5 mm below.
