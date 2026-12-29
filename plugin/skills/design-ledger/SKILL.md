---
name: design-ledger
description: Use when a number is shared by two artifacts (BOM, schematic, analysis, firmware, test limits), when a shared value changes, or when two files disagree about a value
---

# Design Ledger

You keep numbers straight inside one conversation and lose them across files and sessions. The
ledger is the memory you don't have: when a number is not in it, assume some artifact already
disagrees.

**Iron law: A NUMBER THAT LIVES IN TWO PLACES LIVES IN THE LEDGER, AND THE CHECKER PROVES THEY AGREE.**

Example of the failure this prevents: a current-limit model built with a 20 mohm shunt while the
BOM's four 0.1 ohm resistors in parallel build 25 mohm, so the board trips at 8 A instead of 10 A;
a model assuming a 12-bit ADC while the BOM carries a 14-bit part. Each artifact was right when
written; nothing tied them. (The [fan controller example](https://github.com/LatentSpace-Labs/supercircuits/blob/main/examples/fan-controller/README.md) reproduces both.)

## The ledger (`design/ledger.toml`, template in `templates/ledger.toml`)

- `[params.<name>]`: `value` in SI units, `source` (datasheet + revision + page, calculation
  file, measurement ID, or `assumption`), `tolerance` (relative), optional `bom_ref` / `mpn`.
  Every assumption has `retire_by` naming the stage that replaces it.
- Worksheets take a shared value by name: `vout = "L:Vout_3v3"`. `source = "L:<name>"` takes over that entry's source. A name that is not in
  the ledger is an error. Type a number into a worksheet only if nothing else uses it.
- A `source` that names a project file is checked: the file exists, holds the value, and is not older than its inputs (`evidence.py`).
  Start it with its kind: `datasheet:`, `calc:`, `simulation:`, `measurement:` or `assumption`.
- `used_in`: files that use the value, with a regex that extracts it. Prefer making models
  **read** the ledger (`scripts/pcb_ledger.py` provides `load()`); use regexes for files you
  cannot change.
- `[networks.<name>]`: series or parallel networks in the BOM and the value they must build.
- `[stress.<name>]`: worst-case applied stress on a part versus its rating, checked against the
  derating profile in `design/policy.toml`.

## Rules

1. Change the ledger first, then the BOM, schematic and models, then run:
   `python3 <plugin>/scripts/ledger_check.py --bom <bom.csv> --ledger design/ledger.toml [--policy design/policy.toml]`
   Paste the summary line. Zero errors before calling the change done. STALE means that a report is older than its inputs: run the
   analysis again. Stamping it without running it hides the change.
2. Never retype a number from chat into a model; never tune a model parameter without
   moving the ledger and the BOM with it.
3. Every revision records in `design/CHANGELOG.md` what changed, why, which params moved,
   and which analyses were re-run (managing-design-changes).
4. Removed designators (gaps such as U6 or C11) are listed in the changelog with the reason.
5. Assumptions still open at release are listed in the release note; the human accepts them
   explicitly or they block release.

## Red flags

| Thought | Reality |
|---|---|
| "I'll just adjust Rsense in the model to match the bench" | Then the BOM changes too, through the ledger. |
| "Close enough" | Put the tolerance in the ledger and let the checker decide. |
| "A checker is overkill for one value" | One wrong shared value is enough to cost a board spin. |
