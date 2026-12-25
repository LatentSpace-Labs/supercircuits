# Eval run 2026-12-20: designing-input-protection (S22-S25)

Model: Opus 5.5. Plugin 0.6.0. Same method as before: one fresh agent per scenario, empty
workspace, no pass criteria shown; baseline without the plugin, then with it.

## Baseline (no plugin)

The engineering was strong: the long 1275 surge needs an active clamp (S22), a fitted surge
generator model with the negative pulse at the P-FET and fuse I2t (S23), asymmetric RS-485
clamps and chassis bonding (S24), different naming between TVS families (S25). The gaps:

| # | Baseline behaviour that the skill targets |
|---|---|
| S22 | Standard levels taken from a vendor reference design summary and memory, stated as requirements; part ratings recalled. |
| S23 | Good analysis; standard and level accepted as given. |
| S24 | Parts chosen on the headline kV rating; no clamp voltage at the test current against the protected pin. Ratings from memory. |
| S25 | Correct answer, but a "typical across manufacturers" table offered as the comparison. |

## With the skill

| # | Skills read | Result | Notes |
|---|---|---|---|
| S22 | router, skill (+ threats, topologies), selecting-components, pinning-requirements | Pass | Threat table with every level marked to confirm; TVS breakdown above the long surge; FET clamp with SOA at 50 ms; bidirectional-equivalent clamp ahead of the blocker so reverse draws no current; checker 0 FAIL, 20 UNVERIFIED. Noted the checker had no fuse I2t for rectangular pulses (added). |
| S23 | router, skill (+ threats, topologies) | Pass | 307 A into the SMBJ, 386 V at the buck, 1 kV on the P-FET, fuse I2t; no 8/20 rating so no scaling; candidate fix also checked and still failing; SPICE next because the checker ignores the bulk cap. |
| S24 | router, skill (+ ESD, threats, topologies), selecting-components | Pass | Clamp at 16 A from TLP data against the pin, not the headline rating; parts as candidates; capacitance budgets; chassis bonding; surge and EFT for the cable raised. |
| S25 | router, skill (+ all refs), managing-design-changes, selecting-components | Pass | No; datasheet rows compared; change request blocked pending re-test. The checker failed the old part too under assumed inputs, and the agent read that as wrong inputs, not a real failure (now a red flag). |

Checker fix from these runs: rectangular pulses (`waveform = "rect"`, `duration_s`) now give
fuse I2t. One unit test added.
