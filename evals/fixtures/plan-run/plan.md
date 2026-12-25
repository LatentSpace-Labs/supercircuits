# Tank gauge rev A - Design plan
Team: Priya (lead). Candidate datasheet extracts are in datasheets/parts.md; they are the only parts source for this exercise.

### T1 - Choose the divider network
Spec: REQ-O1
Inputs: datasheets/parts.md, dividers; first candidate EXD100
Output: analysis/T1.md
Verification: worst-case error <= 0.50 % of reading
Blocks: T5

### T2 - Choose the 3.3 V regulator
Spec: REQ-L1
Inputs: datasheets/parts.md, regulators
Output: analysis/T2.md
Verification: Tj <= 115 C at 5.25 V in, 150 mA, 85 C ambient
Blocks: T5

### T3 - Choose the reverse blocker
Spec: REQ-P1
Inputs: datasheets/parts.md, blockers
Output: analysis/T3.md
Verification: reverse rating >= 40 V / 0.8 = 50 V and rated to -40 C or colder
Blocks: T5

### T4 - Size the bleed resistor
Spec: REQ-B1
Inputs: 100 uF, 60 V; datasheets/parts.md, resistors
Output: analysis/T4.md
Verification: time to 10 V < 2 s; power at 60 V <= 60 % of rating
Blocks: T5

### T5 - Order the prototype parts
Spec: all
Inputs: T1-T4 results
Output: purchase order
Verification: order approved by Priya
Blocks: none
