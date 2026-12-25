# Tank gauge rev A - requirements (made-up example)

Status: approved by Priya on 2026-12-20 (with architecture and plan)

| ID | Requirement | Verified by |
|---|---|---|
| REQ-O1 | Divider output error <= 0.50 % of reading over -40 to 85 C and 10 years, worst case, no calibration | analysis |
| REQ-L1 | 3.3 V rail, 150 mA, from 5.0 V +/-5 %, ambient 85 C, regulator Tj <= 115 C | analysis |
| REQ-P1 | Reverse input of -40 V blocked; blocker rated -40 C or colder | analysis |
| REQ-B1 | Bleed the 100 uF store from 60 V to below 10 V in under 2 s, resistor power <= 60 % of rating at 60 V | analysis |

## Standing preferences
Smallest risk first, then cost. Build quantity 10. No vendor is banned.
