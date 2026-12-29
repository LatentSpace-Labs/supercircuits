# Start-up and protection rows

Answer each row in the worksheet report: value, source, OK or finding.

| Row | Check |
|---|---|
| Soft-start | t_ss from the datasheet (min/max); inrush = C_out_total x Vout / t_ss + load current at start; below I_lim(min) |
| Pre-bias | Output may hold charge (another rail, back-feed): does the part start monotonically into it? |
| Current-limit mode | Hiccup, latch or foldback; does the load's start-up current (motors, capacitive loads, LEDs) trip it? |
| Short circuit | Inductor not saturated at I_lim(max) (worksheet); boost: is there an output disconnect? |
| UVLO and EN | Divider from the datasheet EN threshold min/max and hysteresis; start and stop voltages at worst tolerance; unit test reproduces the datasheet example |
| Input hot-plug | Cable inductance with ceramic Cin rings toward 2 x Vin: damping bulk cap or TVS; Vin abs max |
| Input transients | Surge, load dump, ESD on the input connector (see the spec); TVS clamp below abs max at the surge current |
| Reverse polarity | If the connector allows it: FET, diode or ideal-diode controller, with its loss in the budget |
| Sequencing and PG | Order and delays against the power tree; PG threshold and delay; what a missing rail does |
| Thermal shutdown | Recovery behaviour, and whether the product can sit in a restart loop |
