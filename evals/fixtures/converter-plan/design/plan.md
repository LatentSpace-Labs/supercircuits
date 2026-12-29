# Charger front end - Design plan

Status: approved by Priya on 2026-12-18, run with subagents

**Goal:** a reviewed connection table and parts list for the 12 V to 5 V 3 A dock supply.
**Approach:** 400 kHz buck with integrated switches, checked in this order: magnetics, capacitors, surges, loop, simulation, heat.
**Design:** design/design.md

## Global constraints
- REQ-O1: "5.0 V +/-3 %, 0 to 3 A"
- REQ-P1: "9 to 16 V; 6.5 V for 40 ms during a crank; 28 V for 60 s from a jump start"
- datasheets/parts.md is the only parts source for this exercise.

## Review focus
| # | How this board could fail that no single check would catch | Covered by |
|---|---|---|
| 1 | It drops out during a crank because the drops of fuse, FET and inductor were each checked alone | T4, T11 |
| 2 | The loop was tuned with the printed capacitance | T5, T6 |

## Who does what
| Task | Who does it | Budget | Who checks it |
|---|---|---|---|
| T4, T5 | engineer | 10 min | fresh reviewer |
| T10 | engineer | 15 min | fresh reviewer (T11) |
| all others | engineer | 10 min | the check in the task |

## Decisions ahead
| # | Decision | Recommendation and why | If wrong | Decided |
|---|----------|------------------------|----------|---------|
| 1 | Inductor | 6.8 uH if its ripple is accepted, more headroom | one part changes | open, T1 |

### T1 - Choose the inductor
Spec: REQ-O1, REQ-O3
Inputs: datasheets/parts.md EXL10, EXL6R8
Consumes: none
Produces: L1
Output: analysis/T1.md
Verification: peak and rms current at 16 V and 3 A, inductance -20 %, within 80 % of the ratings
If it fails: report the number and what would change it
Blocks: T2, T3, T5

### T2 - Size the output capacitors
Spec: REQ-O2, REQ-O3
Inputs: datasheets/parts.md EXC22; ripple current from T1
Consumes: L1
Produces: C_out
Output: analysis/T2.md
Verification: ripple <= 40 mV pp and step <= 150 mV with the capacitance left at 5 V
If it fails: report the number and what would change it
Blocks: T5, T6

### T3 - Size the input capacitors
Spec: REQ-P1
Inputs: datasheets/parts.md EXC10H
Consumes: L1
Produces: C_in
Output: analysis/T3.md
Verification: rms current <= 80 % of rating, ripple at 9 V <= 300 mV pp
If it fails: report the number and what would change it
Blocks: T9

### T4 - Check the crank and the jump start
Spec: REQ-P1
Inputs: datasheets/parts.md EXB4030, EXS24, EXS30, EXF5
Consumes: none
Produces: D_tvs
Output: analysis/T4.md
Verification: 5 V held at 6.5 V in with all drops; 28 V for 60 s below the TVS breakdown and the clamp below 40 V
If it fails: report the number and what would change it
Blocks: T8

### T5 - Compensate the loop
Spec: REQ-O2
Inputs: T1 and T2 results; EXB4030 gm 250 uS
Consumes: L1; C_out
Produces: R_comp; C_comp
Output: analysis/T5.md
Verification: phase margin >= 45 deg and crossover <= 60 kHz at 9 V and 16 V
If it fails: report the number and what would change it
Blocks: T6

### T6 - Simulate start-up and the load step
Spec: REQ-O2, REQ-O3
Inputs: sim/buck.cir, run as it is; T1, T2, T5 values
Consumes: L1; C_out
Produces: none
Output: analysis/T6.md
Verification: vmin and vmax within 150 mV of 5 V; ripple <= 40 mV pp
If it fails: report the number and what would change it
Blocks: T10

### T7 - Calculate losses and heat
Spec: REQ-T1
Inputs: EXB4030 RthJA; T1
Consumes: L1
Produces: P_loss
Output: analysis/T7.md
Verification: U1 junction <= 110 C at 60 C air, 3 A, 9 V and 16 V
If it fails: report the number and what would change it
Blocks: T10

### T8 - Protect against a reversed battery
Spec: REQ-P2
Inputs: datasheets/parts.md EXP40, EXZ12
Consumes: D_tvs
Produces: none
Output: analysis/T8.md
Verification: -14 V blocked, gate within +/-20 V at 28 V, loss <= 0.3 W at 9 V
If it fails: report the number and what would change it
Blocks: T9

### T9 - Write the parts list
Spec: all
Inputs: results of T1 to T8
Consumes: L1; C_out; C_in; D_tvs
Produces: none
Output: bom.csv
Verification: every part has a part number from datasheets/parts.md
If it fails: report the number and what would change it
Blocks: T10

### T10 - Write the connection table
Spec: all
Inputs: bom.csv, design/design.md section 6; J2 is EXJ2
Consumes: R_comp; C_comp
Produces: none
Output: design/connections.toml
Verification: sch_tool.py lint 0 FAIL
If it fails: report the number and what would change it
Blocks: T11

### T11 - Review the connection table and the numbers
Spec: all
Inputs: everything before
Consumes: none
Produces: none
Output: reviews/T11.md
Verification: every finding closed or owned
If it fails: report the number and what would change it
Blocks: T12

### T12 - Write the bring-up plan
Spec: REQ-P1, REQ-P2, REQ-O1, REQ-O2, REQ-O3, REQ-T1, REQ-M1
Inputs: T6, T7
Consumes: none
Produces: none
Output: test/test-plan.md
Verification: 7 of 7 requirements have a test with a predicted value and a limit
If it fails: report the number and what would change it
Blocks: none
