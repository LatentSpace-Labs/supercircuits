# Changelog

## 0.30.0
A check can no longer pass on something that is missing. Found in an architecture review; each case below used to give a PASS and is now a test.
- **Missing values are never zero.** A converter whose losses were left out showed the junction at ambient. Losses, ESR, sink and gate resistance,
  bootstrap load, common-source inductance and similar values now make their row UNVERIFIED. Known losses alone can still FAIL it. A default used
  in place of a value, such as an assumed efficiency, is an UNVERIFIED row.
- **Misspelled keys are refused**, in worksheets, the ledger and the policy sections, with the nearest known name.
- **Sources in every worksheet.** The converter and gate drive checkers now ask for a `source` per part, as the others did. Isolators, regulators in
  a PDN, planes and ADC ranges need one too.
- **Ledger**: a junction stress entry without a temperature is an error.
- **Release check**: a finding is closed only by an exact status word ("not fixed" counted as closed). The release task is marked `Gate: release` instead of
  being guessed from its title. New lines for the schematic and the board. A missing design document, an empty plan or parts list, a review without
  its tables and a worksheet that no checker reads are shown as UNVERIFIED. The test line compares requirement IDs.
- One shared module, `scripts/worksheet.py`, replaces the copies of these rules in twelve checkers.

What existing projects will see: worksheets without a `source` go from PASS to UNVERIFIED; review files need a Status column; a plan with a release task
needs the `Gate: release` line.

## 0.29.0
Schematics that read better, after an experienced engineer compared ours with a sheet improved by hand.
- **Main path**: `path` in a block names the parts that power or signal runs through. They stand on one line, left to right, joined by wires, supplies
  included; the rest hangs from it.
- **Fewer, fuller pages**: a block is a lettered figure, and blocks with the same `sheet` share a page.
- **Less on the figure**: three or more equal parallel parts are one symbol with their number (`stack = false` draws them one by one); tolerance and
  dielectric move to `rating` and the parts list; a processor shows only the pins in use (`compact = false` shows all).
- **Cross-references** name a part and a figure ("to U5, fig. J") instead of pins.
- **Schematic document**: schematic right after the overview, reference tables at the back; figures of one sheet are sized to share a page.
- Existing tables still build, with more hints from `lint`. The drawing looks different, so build into a fresh file if somebody has edited the old one.

## 0.28.0
First public version, a beta: 34 skills, the checker scripts, templates, examples and evals. What has been tried and what has not is in
[docs/PROCESS.md](docs/PROCESS.md#validation-status).

Earlier versions were internal. Eval results and the process guide name them where a result belongs to one.
