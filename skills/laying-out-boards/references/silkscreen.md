# Silkscreen: what goes on it and the numbers

No single standard fixes silkscreen for every board. The fab's capability page is binding; the KiCad Library
Convention covers footprints. A customer or program may add its own marking rules: ask, and put them in the spec.

## Contents of the silkscreen
| Item | Rule | Checked by |
|---|---|---|
| Reference designator | one per part, beside it and nearer to it than to any neighbour, readable with the part fitted, not on pads | `check` |
| Pin 1 or polarity | visible after assembly, for every IC, diode, LED, polarised capacitor, transistor, relay, connector | `check` compares the outline with itself turned by 180 degrees; whether the mark is at the right pin is yours |
| Connector pins | function in the user's words ("+24V", "0V"), nearest to its own pin | `check` |
| Board identity | name, revision, date, room for a serial number | `check` for name and revision |
| Ratings and warnings | supply range, fuse type and value, contact rating, high voltage, hot surface | you |
| Regulatory and assembly marks | only what applies and is allowed on this product | you; ask the compliance owner |

A part with no room keeps its designator on the fabrication layer, so the assembly drawing still shows it. List it in
`[silk] skip` with the reason.

## Numbers
| | Fab example (JLCPCB) | KiCad convention | Default in `policy.toml [layout]` |
|---|---|---|---|
| Text height | 1.0 mm or more | 1.0 mm | 1.0 mm |
| Line width | 0.153 mm or more | 0.10 to 0.15 mm on outlines, 0.15 mm on designators | 0.15 mm |
| To bare copper | 0.15 mm or more | 0.2 mm | 0.15 mm |
| To the board edge | none given | 0.5 mm for parts at the edge | 0.25 mm |

Read 2026-12-24 at https://api.jlcpcb.com/capabilities/Capabilities and
https://klc.kicad.org/footprint/f5/f5.1.html. They change, and another fab has others: read yours. The KiCad
library draws outlines at 0.12 mm, below this fab's stated line width: lines that thin may print broken. Text always
keeps the limit.

Text on a via prints badly when the via is not covered by solder mask.
