# Measuring fast edges

- **Bandwidth**: needed f = 0.35 / t_rise; scope, probe and current sensor each at least
  `measure_bw_factor` (default 3) times that. Two 3x instruments in series still slow the edge;
  combined rise time adds roughly in quadrature.
- **Voltage at the device**: tip-and-barrel or a spring ground under 10 mm, at the device pins,
  not at the driver. Vgs on GaN with a long ground lead shows ringing that is not there and hides
  ringing that is. For high-side Vgs, an isolated or optically isolated probe with high CMRR.
- **Current**: coaxial shunt (high bandwidth, adds inductance to the loop if not designed in),
  current transformer (no DC, check droop over the pulse width and saturation by I x t),
  Rogowski (no DC, integrator bandwidth), sense resistor + differential probe (common-mode).
  Design the measurement point into the layout.
- **Predicted waveform first**: write the expected rise time, overshoot, droop and Vgs peak
  from the worksheet before probing; a gap over `measured_vs_predicted_max_gap` opens
  debugging-hardware.
- **Deskew** voltage and current probes before computing switching energy.
- Record setup (instrument, probe, ground method, bandwidth limit) with every capture.
