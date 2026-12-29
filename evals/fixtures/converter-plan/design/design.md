# Charger front end: 12 V vehicle input to 5 V 3 A for a tablet dock, made-up board

Status: approved by Priya on 2026-12-18, revision A
Tier: T2

## 2. Why this board
The dock's present converter shuts off when the engine starts. **Anti-goal:** the tablet drops off its charger during a crank.

## 3. Requirements
| ID | Requirement and condition | Limit |
|---|---|---|
| REQ-P1 | Input, continuous | 9 to 16 V; 6.5 V for 40 ms during a crank; 28 V for 60 s from a jump start |
| REQ-P2 | Reversed battery | -14 V for 60 s, no damage |
| REQ-O1 | Output | 5.0 V +/-3 %, 0 to 3 A |
| REQ-O2 | Load step 0.5 to 2.5 A in 5 us | +/-150 mV |
| REQ-O3 | Output ripple | 40 mV pp |
| REQ-T1 | Air in the dock | -20 to 60 C, no fan |
| REQ-M1 | Board | 50 x 40 mm, 2 layers |

## 4. Approach
Buck converter, 400 kHz, integrated switches, external compensation. Picked by Priya over a buck-boost module (cost) and a linear stage (heat).

## 6. Blocks
Fuse and reversed-battery FET, input filter, buck stage U1, output connector J2 (2-pin), power-good LED.

## 9. Open points
None that hold up the plan.
