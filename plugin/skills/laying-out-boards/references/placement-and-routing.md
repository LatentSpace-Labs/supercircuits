# Placement and routing

## Regions
- Give a region 1.5 to 2.5 times the area `sizes` reports. Above 85 % full `lint` refuses; above about 60 %
  a two-layer board gets hard to route and designators run out of room (`gap = 1.5` in the region helps).
- Follow the current: input connector, fuse, protection, bulk capacitor, regulator, load. A block that has to
  cross another block's region is in the wrong place.
- Hot parts apart from each other and from electrolytics, sensors and references. Their copper area
  is a `[[zone]]`, with the area the thermal analysis assumed.
- Tall parts and connectors: check the height zones of the enclosure; the tool knows only outlines.
- Leave test points where a probe reaches them with the board in its fixture.

## Layers
| Board | Ground | Supplies |
|---|---|---|
| 2 layers | `GND` zone on both sides with `stitch`; keep the bottom as whole as you can | zones on the top only. A supply zone on the bottom cuts the ground under everything above it |
| 4 layers | one inner layer, whole, no tracks | the other inner layer or top zones |

The autorouter trusts only inner planes, or without them the zone on the side with fewer parts, and connects other pads by a
track or via. A zone on the top fills what is left.

The exception is a zone with its own `box` or `points` on an outer layer. `route` draws tracks from pad to pad inside its filled
copper first, so the router sees what the zone joins and cannot cut between them. For such a zone you need no `[[route]]` of your own.
A net that also has an inner plane is left out: the router gives its pads vias to the plane. Where you placed those vias yourself
(capacitors of a pulse loop), write `links = true` in the zone, or the router adds vias in the pads.

The router draws no tracks on an inner layer that holds a zone. `[board] open = ["In2.Cu"]` allows it; keep the layer under a fast loop closed.

## Fast loops
`pcb_tool.py loop` calculates the inductance of each `[[loop]]` from the filled copper, the vias and the parts as flat sheets above
the board. Good to about 30 %; measure it on the first board.
- Name every part the current passes, parallel ones too, and as `gap` the part whose edge matters, usually the switch. Its own
  inductance and that of packages with bond wires are not in the result: add them as `extra_nh`, with the source in `why`.
- To lower it: return copper on the next layer directly under the whole path, up to the last pad; a thinner first insulation;
  wider copper; more parallel parts. Extra vias help only when they are at the ends of the loop.
- A spread of more than 30 % between its grids means the grid is too coarse for the copper: give `layers` (the top and its
  return), a smaller `box` or a finer `step`.
- It counts copper narrower than a step as one step wide, and ignores planes of other nets. Below 30 % margin use a field solver.

## Order
1. Loops that switch current: shortest, on one layer, before anything else.
2. Supply paths from connector to load: zones, or `[[route]]` at the class width. Several vias in parallel
   when they change layer, counted for the current and the fab's plating.
3. Current sense: both sense tracks from the inside edge of the shunt pads, side by side, as their own `[[route]]`.
4. Crystals, clocks, analog inputs: short, over whole ground, nothing crossing under them.
5. The autorouter for the rest.

## When it does not finish
| What you see | Likely cause | Change |
|---|---|---|
| Connections left near one part | region too full, or the part faces the wrong way | larger region, `--redo`, or turn it in placement.toml |
| Connections left on a wide class | a small pin on a net with a wide track | carry the current in a zone and give the class the width its small pins need; `check` then asks you to look at the zone |
| Ground pads unconnected after routing | the ground zone is cut into islands | fewer tracks on the bottom, `stitch`, or a `[[route]]` to a via |
| Runs for many minutes | too dense for the layers | `--minutes`, then spread the parts or go to four layers |
| A track round the whole board | two ends of one net at opposite sides | move the region, or decide that path yourself |
| Connections left, and inner planes are closed | nowhere to cross | move parts; then open the plane that carries no fast return |
| Another result each time | the autorouter is not repeatable | save a step with the board you want to keep; `check` is what counts |

## Reviewing the picture
Go net by net through the ones in `[classes]`, then decoupling, then the constraint file. Say in the report
what you followed. "Looks fine" is not a finding.
