# Changelog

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
