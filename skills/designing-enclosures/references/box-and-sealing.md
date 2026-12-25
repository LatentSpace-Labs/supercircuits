# Boxes, sealing and holes

Contents: choosing · stack and standoffs · cables and glands · controls and lights · sealing · metal boxes and earth · materials ·
mounting · drawing

## Choosing
Start from the largest of three sizes: the board with its cables, the surface the heat needs (designing-heat-paths), the room for a
person's hands and a screwdriver. A larger stock box is nearly always cheaper than a clever small one. Read from the drawing, not from the
catalogue line: smallest inside size between ribs, draft angle, screw posts, lid depth, the usable flat area on each wall outside the
gasket groove.

## Stack and standoffs
Floor, standoff, board, tallest part, gap, lid. The standoff is set by the solder side: lead length plus the clearance its voltage
needs, plus tolerances. Capacitors get a tolerance on height and room over their vent (see the datasheet). Parts screwed to a wall fix the
board's place (`touches`), and their screw is an opening with its own seal: let the screw holes of the board have play, tighten the wall screw first, solder last or allow for the lead's strain.

## Cables and glands
- Room from connector to wall = wire entry + bend + nut and thread inside. The bend radius comes from the cable's datasheet.
- A gland seals only inside its clamping range and with one round cable. Two cables need two glands or a multi-hole insert.
- Glands hold a cable; check the datasheet for pull relief. Otherwise add a clamp.
- Cables leave downwards where water runs. If they cannot, leave a drip loop.
- Protective earth wire longer than the live ones, so that it pulls out last.

## Controls and lights
- What sits on the board and looks through the lid: hole = part + all tolerances on both sides. If that is ugly, mount it in the lid with
  a cable.
- A sealed button has its own nut, gasket and depth: compare depth with what is on the board beneath it.
- A light pipe or a window needs its own seal and rating. A bare LED in a hole has none.
- Pitch: sealed buttons and lights have bezels and nuts of 18 to 30 mm. Controls 15 mm apart on the board may not fit in the lid.
- A box that got deeper for heat takes the lid away from board-mounted controls: then they need a long light pipe or a cable, and
  the cable needs a connector in the schematic. Say so before the schematic is signed.
- Room for a finger or a glove around a control; not next to the hot spot.

## Sealing
- Ratings are in IEC 60529. First digit: dust and touch. Second digit: water. 5 and 6 are jets, 7 and 8 are immersion, and one does not include
  the other unless both are marked. High-pressure cleaning is a further, separate rating (9). Say which test matches the real cleaning.
- The rating of the finished box is that of its weakest opening. Mounting holes through the back belong **outside** the gasket.
- A sealed box breathes through its seals as it heats and cools, and draws in water. Outdoors or hosed down, plan a pressure
  equalising membrane vent, facing down, rated like the rest, and decide on coating for the board.
- Cleaning agents attack gaskets and plastics: check both against the agent's name.

## Metal boxes and earth
- Protective earth lands on its own stud first, close to the inlet, on bare metal, with a locking washer. Nothing else hangs on that nut.
- The lid gets its own strap or a tested contact. Paint and anodising insulate: mask or scrape them where contact is wanted.
- The bond's resistance and test current come from the safety standard. It is a test on every unit, usually.
- For EMC the lid's seam matters: many contacts, or a conductive gasket. Cable screens end at the wall, all round, not on the board.
- Every piece of metal that touches the case is the case: standoffs, screws, a heatsink, a tab.

## Materials
Aluminium box, steel screws and wet cleaning corrode where they meet: stainless screws with a washer, coated joints. A plastic box
carries almost no heat and screens nothing. Paint, colour and finish change both heat (designing-heat-paths) and sun load.

## Mounting
How does it hang while someone does up the last screw? Can the lid be opened there, and the glands be reached? Vibration: heavy parts are
held by more than their leads, and connectors lock.

## Drawing
- Each face from outside, x from the left edge. On walls, heights count from the outside of the back, because the lid may be off.
  `enclosure_check.py draw` does this.
- Print one sheet 1:1 and hold it on the box before drilling the first one.
- Say on the sheet or beside it: material, deburr, holes before or after painting, where paint has to stay off, quantity, revision.
