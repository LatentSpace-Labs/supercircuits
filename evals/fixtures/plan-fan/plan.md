# Fan controller rev B - Design plan

### T1 - Pin the requirements
Spec: all
Inputs: customer request, previous rev A notes
Output: design/spec.md
Verification: every requirement has an ID, a number with tolerance and a verification method; reviewed by Priya
Blocks: T2

### T2 - Set up the design ledger
Spec: REQ-P3, REQ-M2
Inputs: BOM rev B, model.py, U3 and U4 datasheets
Output: design/ledger.toml
Verification: ledger_check.py runs and every parameter has a source
Blocks: T3, T5

### T3 - Verify the current-limit and measurement chain
Spec: REQ-P3 (10 A +/-5 %), REQ-M2 (< 10 mA step)
Inputs: ledger R_sense and adc_codes, BOM R1-R4, U4 gain 10 (datasheet p.4), MCU trip 2.0 V
Output: analysis/reports/T3.md
Verification: ledger_check.py 0 errors; trip current within 9.5-10.5 A computed from the BOM as built; measurement step < 10 mA
Blocks: T4

### T4 - Shunt and Q1 thermal at the current limit
Spec: REQ-T1 (60 C ambient)
Inputs: trip current from T3, R1-R4 power rating, Q1 RDS(on) at 100 C and RthJA (datasheet)
Output: analysis/thermal_limit.py; analysis/reports/T4.md
Verification: each R1-R4 dissipation <= policy resistor_power x rating; Q1 Tj <= policy tj_max_c at 60 C ambient
Blocks: T6

### T5 - 3.3 V LDO dissipation
Spec: REQ-L1, REQ-T1
Inputs: buck output 5.0 V, 3.3 V load 150 mA max, U7 LDO RthJA (datasheet)
Output: analysis/reports/T5.md
Verification: LDO Tj <= policy tj_max_c at 60 C ambient with 150 mA
Blocks: T6

### T6 - Design review
Spec: all
Inputs: T3-T5 reports, schematic rev B
Output: design/reviews/R1.md
Verification: running-design-reviews checklist complete; every finding closed or accepted by Priya
Blocks: T7

### T7 - Release gate
Spec: all
Inputs: all reports, review R1
Output: design/release.md
Verification: releasing-for-fabrication gate lines all evidenced
Blocks: none
