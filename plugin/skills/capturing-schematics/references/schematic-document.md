# The schematic document

One PDF that lets somebody who was not in the room review the board, write its firmware, test it and repair it. Figures say what is
connected; the rest says how it behaves, when, and on what evidence. Source: `docs/schematic.md`, from
`templates/docs/schematic-document.md`. Tool: `scripts/sch_doc.py`; its head describes the source format.

## What it holds
| Section | Answers | Comes from |
|---|---|---|
| Overview | what is it, which blocks, which grounds | design.md |
| Schematic: figures by sheet | what is connected, and why it is so | `design/connections.toml`: figure, `purpose`, `notes`, `path`, `sheet` |
| Power-up and power-down | in which order, what holds the outputs off meanwhile | worksheets, simulation |
| States and controls | each state: how it is entered, shown, left, and what every control does in it. Each setting: range, step, how applied, how read back | `design/operation.toml` if the board has firmware (defining-firmware-and-operation), else design.md section 5 |
| Protection and faults | who acts, how fast, what the user sees, how to recover | `design/protection.toml`, reports |
| Interfaces and connectors | every pin; the protocol, command by command | the table; `design/interfaces.toml` |
| Front panel and displays | what the user touches and reads | design.md |
| Analysis results | asked, result, limit, verdict, and what the model leaves out | `analysis/reports/` |
| Still to confirm on the bench | what nobody has measured, how to, and when it passes | every UNVERIFIED, assumed and typical value |
| Changes in this revision | what is different from the board I have | `design/CHANGELOG.md`; with `Previous:` each sheet says it by itself |
| Parts list | what to buy: part number, specification, price and what the price rests on | the table, and `Specification`, `Unit price`, `Price basis` in `bom.csv` |

**Keep this order.** The schematic starts on page 2 or 3, right after a short overview; `check` says so when something stands before it.
Behaviour follows. Pin tables, analysis, changes and parts are looked up, not read, so they stand at the back. Nothing is left out.

A T1 change needs the sheets, changes, bench list and parts. For T2 and T3 write them all, or keep the heading and say why it does
not apply.

## Notes under a figure
Three to six lines per figure. Write what the figure cannot show:
- how the block works, in the order of the signal, and which part sets which value (`R3 and R4 set the lockout: on at 13.8 to 15.1 V`)
- limits and traps: maximum ratings that are close, layout that matters, what must never be left out
- what is selected at test, fitted by option, or not fitted
- where to probe, and what to expect there
- what is still open

Not "C5 is a 100 nF capacitor". Name parts by designator and nets by name, and check both against the table after every change.

## Diagrams
- **Timing** for every sequence, dead time, trip and reset. Signals in the order of cause and effect, thresholds with their value,
  delays as spans, phases along the top. Draw the normal case and the fault case. Not to scale: `to_scale = false`.
- **Flow** for what firmware and hardware do from power-up to a fault and back. Every control and fault line appears, and each fault
  has a way back. Colours say who acts, so a reader sees that the cut-off does not wait for firmware.
- **Plot** for each curve that settles a limit, with the limit drawn in it.
- **`basis` is a promise.** "Simulated, 3 corners, typical MOSFET" lets the reader judge; "simulated" alone does not. A drawing that
  only shows the idea says "illustrative".

## Before you hand it over
1. `sch_doc.py check`: 0 FAIL. `doc_check.py check docs/schematic.md` for the numbers.
2. Read the PDF from the first page to the last. A figure that has to be enlarged to be read has too many parts, or a `path` that is too
   long: split the block. Neighbouring figures share a page (`sheet`); a page with one small figure is a page too many.
3. Follow one fault through it: figure, note, timing, state, what the user sees. Same names and numbers everywhere?
4. The status on the cover stays DRAFT until the board is released.

Rebuild it after every change to the table or a result, and never edit the HTML.
