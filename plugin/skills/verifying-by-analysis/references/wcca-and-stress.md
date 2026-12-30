# Worst-case circuit analysis (WCCA) and stress analysis

Source for the method: NASA/SSRI worst-case analysis guidance and NASA Preferred Practice
PD-ED-1212; derating limits come from `design/policy.toml` (high_rel = NASA PD-ED-1201).

## Order of work
1. **Scope**: list the functions and parameters that must hold (from the requirements in design.md), and the
   environments and operating modes.
2. **Part parameter database**: for each part that matters, the nominal value and its
   variations, split into
   - initial tolerance (random)
   - temperature effect over the operating range (usually a bias, direction known)
   - ageing / end-of-life drift (random or bias, from the datasheet or vendor reliability data)
   - other: voltage coefficient (MLCC DC bias), humidity, radiation if relevant
   Bias terms add algebraically; random terms combine root-sum-square.
   Example: initial 20 % and ageing 10 % random give sqrt(20^2 + 10^2) = 22.4 % random,
   then add the temperature bias for the low and high extremes separately.
3. **Stress analysis first**: for each part, worst-case voltage, current, power and junction
   temperature against its rating x derating factor. Put each in the ledger `[stress.*]`;
   `ledger_check.py --policy` flags violations.
4. **Performance analysis**: push parameters to realisable extremes together and compare
   each output with its spec limit.
5. **Document**: equations, data sources, tool versions, results, margins, and proposed
   fixes, so another engineer can re-check it.

## Choosing the method
| Method | Use when | Note |
|---|---|---|
| Extreme value analysis (EVA) | First pass; critical functions | Most conservative. Pass = always works. Fail says nothing about how likely failure is. |
| Root-sum-square (RSS) | EVA fails and parameters are roughly normal and independent | Gives an approximate yield; assumes constant sensitivity. |
| Monte Carlo | Non-linear circuits, realistic yield estimate needed | Typically 1,000 to 50,000 runs; distributions must be known or stated. Rare tails need many runs or EVA. |

## Sensitivity
Before Monte Carlo, compute the sensitivity of each output to each parameter (one-at-a-time
perturbation). Spend effort on the few parameters that dominate.
