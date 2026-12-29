# Two-valve node: two 24 V valves and two pressure sensors on RS-485, made-up board

Status: approved by Jonas on 2026-12-02, revision A. Connection table checked pin by pin by Jonas 2026-12-10; the netlist matches it.
Tier: T2

| ID | Requirement | Limit |
|---|---|---|
| REQ-1 | Supply at J1 | 24 V DC, 18 to 28 V |
| REQ-2 | Two valves, current of each measured | 1 A each |
| REQ-3 | Two pressure inputs | 4 to 20 mA, 0.5 % |
| REQ-4 | RS-485 | 19200 baud |

24 V goes through the fuse and the reversed-polarity FET to the valves and the 5 V converter, then to the 3.3 V regulator. Each pressure
sensor returns its current through 150 ohm, a filter and a buffer to the processor. Each valve is switched on its minus side; the current is read across 50 mohm.
The parts list for the assembler is made from the schematic: tolerance and dielectric have to be in it.
