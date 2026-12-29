# GaN and SiC: what changes from silicon

## Enhancement-mode GaN
- **Gate headroom under 1 V** on many parts (for example 5 V recommended, 6 V abs max).
  A silicon driver with a 10-12 V supply, or 5 V with ringing, destroys or ages the gate. Use a
  driver with a regulated or clamped output, check the supply tolerance, and keep the gate loop
  short (a few nH): first-order ringing on a 12 nH loop overshoots by about 40 %.
- **Low Vth** (around 1-1.5 V, lower hot): Miller and common-source turn-on margins are small.
  Kelvin source and the shortest return matter more than gate resistance.
- **No avalanche rating**: every turn-off must be clamped below Vds rating (diode to the bank,
  snubber, active clamp). Loop energy 1/2 L I^2 goes somewhere.
- **Reverse conduction** without a body diode at roughly Vth plus the off-state gate bias:
  several volts during dead time. Keep dead time short.
- **Packages**: chip-scale parts need the gate loop and the power loop routed on adjacent layers
  directly over each other; thermal path through the board.

## SiC MOSFETs
- Gate drive often +15 to +20 V on, -3 to -5 V off; asymmetric abs max; Vth drifts with
  temperature and gate stress. Follow the datasheet's recommended levels exactly.
- Body diode has a high forward drop; short-circuit withstand time is short (a few us):
  desaturation detection with fast turn-off is usual.
- Very high dv/dt: CMTI of isolated drivers and Miller clamping become the main checks.
