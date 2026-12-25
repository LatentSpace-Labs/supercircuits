# Parts that matter for heat and height (from the makers' datasheets, made-up part numbers)
| Ref | Part | Height above board | Power at worst case | Thermal data |
|---|---|---|---|---|
| Q1 | TRX16-600I triac, insulated tab TO-220, on the board's top edge, tab outwards, x 60 | 20 mm standing | 12 W at 10 A | RthJC 2.1 K/W; Tj max 125 C; tab insulated 2500 V rms |
| PS1 | ACM05-5 AC/DC module, 5 V 1 A | 21 mm | 1.4 W at 3.5 W out | full load to 50 C air, then derate 2.5 %/K to 85 C max air |
| C3 | 220 uF 25 V electrolytic | 32 mm (stands) | - | 105 C, 2000 h; 0.1 W ripple |
| U4 | LRG33 3.3 V regulator, SOT-223 | 1.8 mm | 0.6 W | RthJA 60 K/W on the maker's board; Tj max 125 C |
| U1 | processor | 1.4 mm | 0.1 W | RthJA 55 K/W; Tj max 105 C |
| J1, J2 | terminal blocks, wire entry from the side, body overhangs the board edge by 1.5 mm | 19 mm | 0.3 W each at 10 A | 105 C |
Leads and solder under the board: up to 2.5 mm.
