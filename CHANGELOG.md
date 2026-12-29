# Changelog

## 0.35.0
Ready for the Claude plugin directory. The skills, the checkers and their results have not changed.
- **The plugin has its own folder, `plugin/`**: skills, scripts, templates and the hook. Tests, evaluation runs, examples and the cloud setup stay in the
  repository and are no longer installed with it. The tests are in `tests/`, and the skill zips are built with `tools/package_skills.py`.
- **The session hook is a short shell script** that prints the starter skill and needs no Python.
- `SUPERCIRCUITS_OFF` is gone. To keep the starter out of a project, turn the plugin off there ([how](docs/INSTALL.md#check-that-it-works)).
- An icon, and a README that says what runs on your machine.

What existing projects will see: nothing in the designs. An installed plugin updates as before. In a clone, the checkers are now in `plugin/scripts/`.

## 0.34.0
Schematics that use the page. The run of S76 showed half-empty sheets and small print; a schematic drawn without the skills read as well or better.
- **Figures stand side by side** where the page allows, on the smallest paper that holds them. The space that is left is shared out, and only the
  corner of the title block is kept free instead of a strip across the page. In the three test boards every sheet now fits on A4.
- **Decoupling capacitors, supply units of amplifiers and test points** stand in free space of the figure or beside it, not in a row far below it.
- **The first page is a block diagram**: a box per sheet, with the nets that run between them and an arrow away from the part that drives them.
- A supply that several connectors share is not labelled "from J.." any more: nobody can tell which one feeds it.
- `sch_doc.py` cuts figures that stand side by side out of a sheet.

What existing projects will see: `sch_tool.py build` places figures anew; the connections do not change. A sheet that somebody edited by hand is still
not overwritten.

## 0.33.1
Scenarios S66 to S76 run for the first time, with and without the skills: [results](evals/results/2026-12-28-s66-s76-opus-5.6.md).
- `kicad_netlist.py bom` has a `Rating` column. Before, tolerance and dielectric were lost once they had moved from the value to `rating`.
  The parts list of the schematic document has the same column instead of calling it a description.
- `sch_tool.py`: a supply is labelled "from J.." only if `[board] driven` lists it. A connector that takes the supply is no longer its source.
- The design hand-over tells the person what is proposed about a test fixture, not only the document.
- `evals/setup.sh` builds the workspaces of S66 to S76.

What existing projects will see: one more column in a parts list made with `bom`, and parts with different ratings on separate lines.

## 0.33.0
Ready for engineers who have never seen the project.
- **README** opens with a mistake that the checker catches, shows what to ask for, and says what the plugin does not do.
- **[VALIDATION.md](VALIDATION.md)**: what has been tried and what has not, in one place. **[ROADMAP.md](ROADMAP.md)**: what comes next.
- **Contributing without code**: forms for a wrong calculation, a missed fault and a benchmark case. [SECURITY.md](SECURITY.md) says what the
  scripts may run and how to report a problem in private.
- **Releases**: every version gets a GitHub release with its notes, and the newest one the skill zips for claude.ai.

What existing projects will see: nothing changes in the checkers or skills.

## 0.32.0
The records of a design stay connected: a number, the report behind it, the approval and the task can no longer drift apart unseen.
- **Worksheets read the ledger.** `vout = "L:Vout_3v3"` takes the value from `design/ledger.toml`; a name that is not there is an error. A value that
  is still an assumption in the ledger does not pass in a worksheet either.
- **Evidence is checked.** A report that a source names must exist and hold the value, and it records what it was made from (`evidence.py stamp`, or
  `P.stamp()` in a model). When one of those inputs changes, the report is STALE. Every checker shows the kinds of evidence: measured,
  simulated, calculated, datasheet or assumed. A phase margin from a file that nobody wrote used to pass.
- **Approvals are tied to the design.** `design_check.py --approve --by <person>` stores a fingerprint of the limits, approach, areas, decisions and
  policy. Changing one of them afterwards fails the release check, which says what changed. Names are recorded, not proven.
- **Engineering areas.** The design says yes or no, with a reason, for eleven areas. A yes without its worksheet fails the release.
- **Requirements without a task** are listed by `plan_tool.py lint` and by the release check.
- **New statuses**: STALE, NOT APPLICABLE and WAIVED. A named person can accept one row or line as it is; when it changes, it is open again.
- **Review level**: the release check says whether an author, an AI or an engineer signed each review, and how many tests were measured.

What existing projects will see: designs approved before this version show UNVERIFIED until the person approves again with `--approve`; tier T2 and T3
designs need the table of areas; reports of calculations and simulations need their inputs stamped; the sign-off table has a new column, Kind (without
it, the review level says "kind not said"); the exceptions table of the release note has a Code and a Date.

## 0.31.0
The checks refuse designs that cannot work, values that make no sense and packages that are not what they say. Each case below is a test.
- **Can the converter work at all?** `converter_check.py` first compares input and output and the duty needed at Vin min with the controller's limit
  (`dmax` or `toff_min`). If that fails, it stops there: a buck below its output voltage used to get an inductor and a PASS. A boost is
  also checked for minimum on-time. Values in the file that no row uses are listed as UNVERIFIED.
- **Plausible values.** Every number in a worksheet has to be possible: no negative current, no efficiency of 140 %, no inductor in henries where
  microhenries were meant. All twelve checkers, also for values tried with `--set`.
- **Fabrication package.** New `package_check.py` opens the Gerber, drill, parts and placement files and compares layers, outline, holes and parts with
  the board and the BOM. Empty, cut off or foreign files FAIL. `release_check.py --package` runs it.
- **Release check**: a sign-off that says "rejected" or "not approved" is a FAIL. KiCad's electrical rules check has a line of its own.
- **Plans from other people cannot run commands unseen.** `plan_tool.py` runs the plugin's own checks directly, without a shell. Any other command runs
  only after a person has seen it and trusted the project once on that computer: `plan_tool.py trust`.
- **Ledger**: quantity 0 in a BOM means not fitted.
- **Tests**: a second job on GitHub runs the tests that need KiCad and ngspice; none may be skipped there.

What existing projects will see: a converter needs `dmax` or `toff_min`, otherwise its duty row is UNVERIFIED; a worksheet with an impossible value is
refused; a plan with its own scripts as `Check:` asks for `trust` once; a release has two more groups of lines, Electrical rules and Package.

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
[VALIDATION.md](VALIDATION.md).

Earlier versions were internal. Eval results and the process guide name them where a result belongs to one.
