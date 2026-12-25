# SPICE and behavioural-model practice

- **Models**: use the vendor's model and record its version and source URL. Read its header:
  some models omit temperature effects, gate charge, reverse recovery or package parasitics.
  Add package and layout parasitics explicitly (ledger values).
- **No maker's model to be had**: fit one, below. It is weaker evidence than the maker's, and the report says so.
- **Validate** each new model setup against one datasheet curve (for example, a switching
  waveform or gain-phase plot) before trusting results.
- **Measurements**: compute metrics with `.meas` statements or a tested Python function;
  never read numbers off a plot by eye for a pass/fail decision.
- **Time step**: maximum step at most one tenth of the fastest edge of interest; check that
  results do not change when the step halves.
- **Convergence**: avoid ideal switches with zero transition time and ideal voltage sources
  across capacitors; add small series resistance; use initial conditions; do not loosen
  tolerances to hide a non-physical circuit.
- **Stability of loops** (regulators, servo loops, amplifiers): measure loop gain by
  injection (Middlebrook or Tian method) or the vendor's tool; report phase and gain margin
  at load, line and temperature corners. A common team target is at least 45 degrees phase
  margin; put the team's number in policy.toml.
- **Monte Carlo and corners**: use `.step` or the MCP's sweep tools; drive values from the ledger.
- **Behavioural Python models** (ODE solvers): state the equations and their validity range;
  test against an analytic case; set solver tolerances and check results do not change when
  they tighten.
- **Report** what was not modelled (for example: "no load capacitance; no thermal
  derating of Rds(on)") in the report's first lines.

## Fitting a switch model to datasheet curves
For a MOSFET or GaN switch when the maker's model cannot be fetched. Start from `templates/spice/switch-model.cir`: a subcircuit and
the bench that checks it, in one file for ngspice.

1. **Read the points first**, into a table with figure and page: drain current at three or more gate voltages (at low, middle and high
   drain voltage), on-resistance at two gate voltages, Ciss, Coss and Crss at 0 V, at a quarter of the bus and at the bus, total gate charge and
   gate-drain charge with their test conditions, output charge, gate resistance. Set aside two points that you will not fit.
2. **Fit one thing at a time**, in the order given at the head of the file. Write capacitances as **charge** (`Q = ...`): a capacitance that
   depends on voltage and is entered as C makes or loses charge in the solver.
3. **Check on the datasheet's own conditions**: output curves, gate charge with a constant gate current at the stated bus and load, output charge
   from a voltage ramp. A model that fits the capacitance curves can still miss the gate charge. Work out the charges by hand from
   the fitted formulas too: this catches an error in the bench.
4. **Accept** within 10 % on resistance and charge and 20 % on saturation current, on the points set aside as well. Outside that, say which
   results it touches. Typical curves give a typical part: make corners from the datasheet's limits (threshold, on-resistance, charge) and the
   hot curves, and run them.
5. **Report** the table of datasheet, model and error, the file's hash, and what is not in it: package inductance, self-heating, reverse recovery,
   breakdown, dynamic on-resistance of GaN. It answers questions on edges and overshoot. It does not answer SOA, avalanche or EMC.
6. Replace it as soon as the maker's model can be had, and run the same bench on that one.
