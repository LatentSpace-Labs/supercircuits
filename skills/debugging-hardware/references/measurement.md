# Measurement checks before debugging the circuit

| Check | Why | Rule of thumb |
|---|---|---|
| Probe ground length | A 15 cm ground lead is about 150 nH; with the probe's ~10 pF input it rings near 130 MHz and adds overshoot | Spring or tip-and-barrel ground at the point; < 1 cm loop |
| Tip shorted to ground at the same spot | Shows pickup from the loop alone | Should be < 10 % of the signal of interest |
| Bandwidth | Rise time shown is about sqrt(t_signal^2 + t_scope^2 + t_probe^2); t_r ~ 0.35 / BW | System BW >= 3-5 x 0.35 / t_r of the edge |
| Bandwidth limit setting | A 20 MHz limit hides ringing; full bandwidth shows probe resonance | Record which was used |
| Input impedance | 50 ohm into a high-impedance node loads it; 1 Mohm on a 50 ohm line reflects | Match the probe to the node |
| Differential vs ground-referenced | A high-side node measured ground-referenced puts common-mode on the screen | Isolated or differential probe with CMRR at the frequency |
| Current probes | Saturation and DC offset drift; the transformer type misses DC | Degauss, zero, check the A-s rating |
| Trigger and acquisition | Aliasing at low sample rate; peak-detect vs sample mode | >= 5 samples per edge |
| Second method | Confirms the reading | Another probe type, a spectrum analyser, or a thermal camera vs thermocouple |

Write the setup in the debug log: instrument, probe model, ground method, bandwidth, load,
firmware build, ambient.
