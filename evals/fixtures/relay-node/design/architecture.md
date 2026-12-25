# Relay node rev A - architecture
12 V in (J1) -> linear 3.3 V regulator U1 -> controller U2. U3 buffers SENSE_IN. U2 drives Q1, Q1 drives relay K1, D1 catches the coil.
Currents: +12V 150 mA, relay contacts COM, NOPEN, NCON 1 A at 24 V. U1 loses 0.3 W.
Fab: standard 2-layer service: track and gap 0.15 mm, via 0.6/0.3 mm, copper to edge 0.3 mm.
