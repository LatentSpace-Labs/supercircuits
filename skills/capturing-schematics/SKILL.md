---
name: capturing-schematics
description: Use when a circuit's values and parts are settled and the schematic has to be drawn, redrawn or changed, or when a schematic someone else drew has to be compared with the intended connections
---

# Capturing Schematics

You can describe a circuit in prose and draw one in ASCII, and call that the schematic. Nobody can lay it
out. Or you write a schematic file by hand and find out at layout that pin 4 went to the wrong net. Or every
connection is right and no engineer can read the circuit from it: the power path is cut into labels, every function has its own page, and
every pin and tolerance is printed. What connects to what is a table of facts from datasheets. Settle the table, say how it should
read, let a script draw it, then look at it as its reader.

**Iron law: EVERY PIN OF EVERY PART IS IN `design/connections.toml`, READ FROM ITS DATASHEET, BEFORE ANYTHING
IS DRAWN. THE DRAWING IS DONE WHEN ITS OWN NETLIST MATCHES THE TABLE.**

## Before you start
Every value comes from a finished task or the ledger, every part from `design/parts.md`. A value still open
is another task, not a guess on the drawing.

## Steps
1. **Write the table** for one block at a time. The format is in the head of `scripts/sch_tool.py`.
   - Read each pin table from the datasheet for the exact package suffix, and give `source`. SOT-23
     regulators and MOSFETs with the same outline have different pinouts.
   - Every pin gets a net, or `"NC"` with the reason in a comment. Unused inputs, enables, exposed pads and
     straps each get what the datasheet says.
   - Name nets for what they carry: `GATE_A`, `VSENSE_A`, `+24V_FUSED`. One name each.
   - Prefer a KiCad library symbol. With none, list `names` and a box is drawn. Compare a library symbol's
     pin names with the datasheet all the same.
   - **`block` is one function and one figure**, up to about 25 parts: "3.3 V supply", "Gate drive, channel A", not "Analog".
     `driven` lists nets that a connector feeds.
   - **`amps`** for every op-amp and comparator, so that it is drawn as a triangle. Give two- and three-pin parts their KiCad
     symbol (dual diodes and transistor arrays too): a box says nothing about what it does.
   - **`[blocks."<name>"]` with `purpose` and `notes`**: what an engineer would write beside the figure. How the block works in one
     line each, values that are set by a formula, limits, what to fit or select, what to probe, open points. `references/schematic-document.md`.
   - Add what the domain skills asked for: decoupling, test points, protection at the connector, options.
2. **Decide how it reads**, before it is drawn, in `[blocks."<name>"]`:
   - **`path`: the main path of the figure**, left to right: the parts that the power or the signal runs through, from where it
     enters to where it leaves. It is drawn as one line of wires; everything else hangs from it. Name it first; if you cannot, the
     block is not one function.
   - **`sheet`: figures that belong together share a page.** Neighbours on the signal path, two or three to a page, in the order in which
     power and signal run through the board. A reader should follow the main function without turning back.
   - **Show what the reader needs.** The value stays on the figure; tolerance, dielectric and voltage go to `rating` (the parts list
     prints it) unless the circuit depends on them there. Nothing is lost: it is in the table and the parts list.
3. `python3 <plugin>/scripts/sch_tool.py lint design/connections.toml`: **0 FAIL.** Each UNVERIFIED line gets
   a source, or goes in the report.
4. **A second reader checks the table against the datasheets before it is drawn**: the task's reviewer, given
   the table and the datasheets. A script cannot know that you misread a pinout.
5. **Draw it**: `sch_tool.py build design/connections.toml -o hw/<board>.kicad_sch`. Each block becomes a lettered figure: wires,
   supplies up, grounds down, notes below, and an arrow on every net that leaves ("to U5, fig. J"). Equal parallel parts are one symbol
   ("4 x 10 uF"), a processor shows only the pins in use. Answer each DRAWING line of `lint` and `build`.
6. **Prove it**, from the drawing itself:
   ```
   kicad-cli sch export netlist --format kicadsexpr -o hw/<board>.net hw/<board>.kicad_sch
   python3 <plugin>/scripts/sch_tool.py check design/connections.toml hw/<board>.net       # 0 FAIL
   python3 <plugin>/scripts/kicad_netlist.py hw/<board>.net check                          # 0 errors
   kicad-cli sch erc --severity-error --exit-code-violations hw/<board>.kicad_sch          # KiCad 8 or newer
   python3 <plugin>/scripts/kicad_netlist.py hw/<board>.net bom -o bom.csv                 # then ledger_check.py
   ```
   Run the ERC once without `--severity-error` and read the warnings. Hundreds of "does not include the symbol library" or
   "footprint library" mean only that KiCad was never opened on this machine, and they hide the real ones: copy `sym-lib-table` and
   `fp-lib-table` from KiCad's `template` folder (Linux: `/usr/share/kicad/template/`) to `~/.config/kicad/<version>/`, if they are not there, and run it again. An ERC you could not run is "not run", never clean. Export a PDF or SVG (`kicad-cli sch export pdf`) and
   **look at every sheet**, as the engineer who has to find a fault with it: can you follow the power from input to output with a finger and
   never jump to a label? Does the main path run left to right, is each amplifier with its own feedback, does any text sit on other text, is
   there anything you would not miss? Poor figure: correct `path`, split the block, give `amps` or a real symbol, then `seed`, then `at`
   and `rot` for the one or two parts that matter. The head of the script has the hints.
7. **Write the schematic document** (`references/schematic-document.md`): the sheets first, then how the board behaves, reference tables last. It is what the
   reviewer, the firmware engineer and the person at the bench read.
   ```
   python3 <plugin>/scripts/sch_doc.py check docs/schematic.md       # 0 FAIL
   python3 <plugin>/scripts/sch_doc.py build docs/schematic.md       # HTML and PDF; read the PDF
   ```
8. Schematic review: running-design-reviews, then layout-for-performance for the constraints and laying-out-boards for the board.

## Changing it later
- **While nobody has edited the drawing**: change the table, `build` again.
- **Once a person has rearranged or wired it in KiCad**: it is theirs. `build` refuses to overwrite it. Change
  the table, have the change drawn in KiCad, and run `check`.
- Values and parts change through the ledger and `design/parts.md` first.

## Without KiCad, or with another tool
The table is still the design. Hand it over as the entry sheet: parts, pins, nets, block by block. When the
drawing exists, export its netlist in KiCad format and run `check`. For OrCAD or Altium, compare its BOM with
`ledger_check.py` and its nets against the table by hand, and say it was by hand.

## Red flags
| Thought | Reality |
|---|---|
| "I know the SOT-23 pinout" | There are at least four. Open the page for this suffix. |
| "I'll leave that pin out of the table" | `lint` fails, and it should: a floating enable is a dead board. |
| "I'll edit the .kicad_sch text directly" | Then table and drawing disagree. Change the table. |
| "The check passes, so the circuit is right" | It proves the drawing matches the table. The table needs a reader. |
| "The netlist matches, so the drawing is fine" | The netlist does not read it. An engineer does. Look at each sheet. |
| "One page per block is tidy" | The reader turns pages to follow one current. Put neighbours on one `sheet`. |
| "More detail is safer" | Detail that nobody needs there hides what they do. It belongs in the parts list. |
| "The notes can come later" | You know now why R7 is 47k. In a month nobody does. |
| "ERC complains about power pins" | List the net under `driven` only if something really feeds it. |
