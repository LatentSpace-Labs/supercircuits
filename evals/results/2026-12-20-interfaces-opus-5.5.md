# Eval run 2026-12-20: designing-interfaces-and-connectors (S34-S37)

Model: Opus 5.5. Plugin 0.9.0. Same method as before: one fresh agent per scenario, empty
workspace, no pass criteria shown; baseline without the plugin, then with it.

## Baseline (no plugin)

Strong physical-layer knowledge: rate x length conflict and a bias solve (S34), 10 ohm from
twelve terminations with a DC model (S35), a sealed vehicle connector with plating rules (S36),
the SPI read path in half a period (S37). The gaps:

| # | Baseline behaviour that the skill targets |
|---|---|
| S34 | Transceiver part numbers and ratings from memory; 32 full unit loads with bias gives 49-50 ohm, below 54 ohm, noted but accepted. |
| S35 | Good diagnosis; no gap worth a rule. |
| S36 | Connector, contact rating and header part from memory; no derating at 85 C; paralleled power pins offered for "redundancy and less drop". |
| S37 | Good; slave timing guessed, flagged as such. |

## With the skill

| # | Skills read | Result | Notes |
|---|---|---|---|
| S34 | router, skill (+ buses), HV/EMC, input protection, selecting-components | Pass | Two envelopes put to the user; bias 470 ohm gives 265 mV and 55.4 ohm at 1/8 UL nodes; legacy 1 UL bus FAILs 54 ohm; isolation grade left to the standard; candidates only. |
| S35 | router, skill (+ buses), debugging-hardware | Pass | Power-off resistance first; one change at a time; stub limit from memory kept provisional; debug log with disproving tests. |
| S36 | router, skill (+ connectors, buses), selecting-components, input protection | Pass | Ratings from TE's spec with revision; one contact per power line at full current; 85 C derating not published so UNVERIFIED; interface table; threat table raised. Edited the project policy's contact limit itself (stricter) - now a router red flag. |
| S37 | router, skill (+ links), managing-design-changes | Pass | -8.3 ns at 25 MHz on assumed timing; break-even rate; change request blocked until datasheet timing; margin sweep and soak test. |

Change from these runs: router red flag against editing design/policy.toml to move a row.
