---
name: designing-enclosures
description: Use when a board goes into a box or onto a panel - choosing or checking an enclosure, board outline and standoffs, heights, connector, button and display cutouts, cable glands, IP rating or sealing, distance from live parts to a metal case, earthing the case, a drilling or front-panel drawing
---

# Designing Enclosures

You can look at a board and a box and say whether it fits. The errors are in what a glance leaves out: solder joints 4 mm above
an earthed floor, a gland nut inside a terminal block, a cable with no room to bend, a sealed box with an unsealed button,
a wall drawn from the inside and drilled from the outside. Aluminium with a hole in the wrong place is scrap, and a mains track near
a mounting screw is a hazard. Act as the mechanical engineer who signs the drawing the workshop drills from.

**Iron law: NO BOX IS ORDERED AND NO HOLE IS DRILLED UNTIL BOX, PARTS AND OPENINGS ARE IN `design/enclosure.toml` FROM THEIR
MAKERS' DRAWINGS AND `enclosure_check.py check` SHOWS 0 FAIL AND 0 UNVERIFIED.**

## When to use / when not
- Use: as soon as the design is approved, because the box sets the outline, the holes and the connector edges of the board. Again
  after layout, against `design/board.toml`.
- Not: required creepage and clearance (designing-for-high-voltage-and-emc decides them; this skill measures the box against them);
  temperatures (designing-heat-paths). Do the heat paths **before** settling on a box: heat often decides its size.
- This plans and checks a bought box with holes. A moulded, cast or load-bearing housing needs a mechanical engineer with CAD:
  hand over the file as their brief.

## Inputs
Settled in brainstorming or in the approved design; if one is missing, propose it and carry on with what does not depend on it:
where it stands and who touches it; the IP rating and what it is cleaned with; how it is mounted and which way cables leave; quantity
(a stock box with holes, or a tool); the voltages inside and the spacing they need; vibration.

## Steps
1. **Does this box have a chance?** Four quick looks before any detail: height (standoff, board, tallest part, gap), cables
   (connector to wall), sealing, heat. If one fails, say so first, name what a box must have, and draw nothing for this one. A
   candidate that is out stays as `design/enclosure-<name>.toml`, its heat as `thermal-<name>.toml`; `enclosure.toml` is the box in use or proposed.
2. **Copy `templates/enclosure.toml` to `design/enclosure.toml`.** Sizes come from makers' drawings; a value you do not have gets the
   source `PLACEHOLDER: ...`. Enter every part that is tall, at an edge or meets an opening, and all `[tolerance]`s.
3. **Voltages to metal**: a `[[live]]` row for each: solder joints to the floor, tracks to every screw head and washer, terminals to the
   wall, tall parts to the lid. `need` comes from `design/hv-emc.toml`. Metal hardware near mains is part of the case.
4. **Openings**: cables, controls, lights, vent, earth stud, wall screws. Use `over = "<part>"` for what must line up with the board.
   `references/box-and-sealing.md` has glands, buttons, light pipes, vents, bonding and mounting.
5. **Check**: `python3 <plugin>/scripts/enclosure_check.py check design/enclosure.toml --policy design/policy.toml`
6. **Draw**: `python3 <plugin>/scripts/enclosure_check.py draw design/enclosure.toml -o mech`. One SVG (dimensioned) and one DXF per face,
   each **seen from outside**. Look at every sheet (a browser opens SVG). The tool marks it NOT FOR MANUFACTURE until all rows pass; leave that mark.
   Legends, colours and logo go on a separate artwork layer, by whoever makes the panel.
7. **Hand back to the board**: outline, holes, keep-outs around screws, height zones and connector edges go to
   `design/layout-constraints.md` with numbers, and into `design/board.toml`. Set `[board] file` so both are compared from then on.
8. **First article**: one box drilled and assembled with a real board, cables and glands before the rest. Test the seal and the bond
   resistance on that one (planning-bringup-and-test).

## When the workshop is waiting
A slot this afternoon is no reason to drill an unchecked box. Give what is certain: the verdict on the box, what the right one needs,
sheets with their mark only for a box that passed the four looks, the list of what is missing and who has it. Offer a message to the workshop.

## Good and bad
Bad: "36 mm inside, tallest part 32 mm, fits." Good: "6 standoff + 1.6 + 32 + 1.8 gap = 41.4 in 36: fails by 5.4 mm before
asking what the mains joints need below the board."

Bad: "Use IP68 glands to be safe." Good: "Hosed down needs a jet rating (second digit 5 or 6). 7 and 8 are immersion only, unless
marked IP66/IP68. The button and the lights need it too."

## Completion checklist
- [ ] Box, parts and openings from drawings with revisions; tolerances entered
- [ ] `enclosure_check.py check`: summary pasted; every FAIL solved, every UNVERIFIED row with an owner
- [ ] Every voltage above the limit measured to floor, wall, lid and hardware against a sourced need
- [ ] Box and lid bonded by a named joint, or plastic
- [ ] Every opening has a rated part; every cable is inside its gland's range
- [ ] Heat paths checked with this box; its finish is the one that was calculated
- [ ] Sheets looked at, one by one, from outside; board constraints handed back

## Red flags
| Thought | Reality |
|---|---|
| "It fits, with 1 mm left" | After which tolerances? And the cable? |
| "The lid screws connect it to earth" | Not through paint, a gasket or an oxide layer. Name the joint. |
| "I'll delete the NOT FOR MANUFACTURE line, they know" | The sheet travels without your message. |
| "The box is IP65" | It was, before the holes. |
| "The button position is known, drill it" | The hole size comes from the button's drawing. Which button? |
| "Nylon washer, so the distance is fine" | Then the standoff and screw are plastic too, and stay so in service. Enter it. |

## References
- `references/box-and-sealing.md` - choosing a box, standoffs, glands, controls and lights, vents, bonding, corrosion, mounting, drawing
