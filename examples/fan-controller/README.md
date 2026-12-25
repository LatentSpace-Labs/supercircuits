# Fan controller example

A made-up 24 V fan controller: a low-side MOSFET stage, a current-sense shunt and amplifier
feeding the MCU's current limit, and a buck and LDO for the logic. The BOM, the model and the
ledger disagree in two places on purpose, the way real designs drift between revisions.
Every part number here is fictional.

```
python3 scripts/ledger_check.py --bom examples/fan-controller/bom.csv \
    --ledger examples/fan-controller/ledger.toml --policy examples/fan-controller/policy.toml
python3 examples/fan-controller/model.py
```

Expected checker result: 2 errors, 4 warnings (exit 1).
- sense: R1-R4 are 4 x 0.1 ohm in parallel = 0.025 ohm; the ledger and model use 0.02 ohm (+25 %),
  so the board trips at 8 A while the model says 10 A
- adc_codes: model.py assumes a 12-bit ADC; U3 has a 14-bit ADC

Warnings: risk words on Q2 (NRND) and U7 (optional), designator gaps C11 and U6.
`scripts/tests/test_ledger_check.py` asserts this result. The files are also the fixtures for
the eval scenarios (see `evals/setup.sh`).
