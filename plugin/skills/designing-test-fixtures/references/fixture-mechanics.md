# Fixture mechanics

Numbers here are starting values. The maker's drawing, or the assembler's rules, win. Where a source was found it is named; the rest is
practice and belongs to the policy file.

## Contents
Which kind of fixture | Probes | Targets on the board | Stroke | Force and bending | Alignment | Plates and wiring | Buying one

## Which kind of fixture
| Kind | Fits | Weak point |
|---|---|---|
| Cables and the test plan | up to about 10 boards; every rail on a connector | time, and mistakes in plugging |
| Printed or laser-cut plate with probes, toggle clamp | 10 to a few hundred boards, 1.9 or 2.54 mm probes | hole places move with the material: measure the plate, raise `plate_tol` |
| Drilled FR-4 or glass-fibre plate, or a circuit board used as the plate | the same, better placed holes; wiring can be tracks | no change after it is made |
| Bought clamshell or cassette with a drilled insert | hundreds and up, assembler's line | price and weeks |
| Flying probe or the assembler's in-circuit tester | no fixture: prototypes, or full coverage of parts | slow per board, no functional test |

## Probes
- Common sizes stand 1.27, 1.91 and 2.54 mm apart. Use the largest that fits: thin probes bend, carry less and wear out sooner.
- Use **receptacles** that are pressed into the plate and wired; the probe itself then changes in seconds without soldering.
- **Tip by target**: sharp point or chisel on a flat pad; crown, star or cup on a through-hole joint; never a sharp point into an empty hole.
- Listings of the common "P75" probe disagree on force (100 g and 180 g) and barrel size. Take tip, body, hole, stroke, force and current from the
  drawing of the lot being bought, and put that drawing beside the file.
- **Current**: half the rating per probe (policy). Two probes on one net do not share evenly; keep the margin. Measure a rail with a second
  probe that carries no current, or the reading includes the drop in the first.
- Wear: keep spares, and prove contact at every start (the `contact` step), so that a worn probe shows as "not seated" and not as a bad board.

## Targets on the board
- 1.0 mm pads are the usual advice, 0.9 mm the smallest; the check compares half the pad with the sum of all position errors, worst case.
- One side only, the one with lower parts. Pads 2.54 mm apart where there is room. 3 mm or more from the edge.
- Solder mask open, no paste, no via in the middle, not under or beside a tall part.
- A pad on a fast, high-impedance or RF net changes that net. Measure its effect somewhere else.

## Stroke
Pressed-in depth = height of the tip above the plate - gap to the board. It has to stay between half the working travel (contact force) and 90 % of
the full travel (nothing hits the stop) with every tolerance: board bow, spacers, solder joints. Leads and solder joints on the probed side need
their own room, or a pocket in the plate.

## Force and bending
- Force on the board = number of probes x force each. The clamp holds 1.5 times that.
- Bending cracks ceramic capacitors and BGA joints, and nobody sees it. Pressers go **opposite the probes**, on bare board, away from parts.
- The check estimates strain with a one-sided strip: high side, no substitute for a measurement. IPC/JEDEC-9704A describes how to measure it with
  strain gauges and gives **no limit**; 500 microstrain in the policy is a house value. The capacitor's or BGA's maker may give a lower one.
- Lower the clamp evenly. A lid on a hinge touches one end first; a parallel guide does not.

## Alignment
- Two pins in holes without copper, as far apart as possible. The board edge does not aim probes: its own tolerance is larger than a pad.
- 0.05 to 0.3 mm looser than the hole. One round pin and one flattened (diamond) pin avoid jamming.
- **One way in.** Four corner holes in a rectangle let the board in turned by 180 degrees, and then supply probes land somewhere else. Move
  one hole, or add a block that only the right way clears.

## Plates and wiring
- `draw` shows each plate from the side that faces the board, and the wiring side mirrored. Mark the plate itself with both words.
- Wire from `wiring.csv`, then ring out every probe to its plug with a meter before a board goes in. Colours by function, supplies thicker.
- Ground: two probes at least. Longer ground probes touch first and leave last, which matters when a board can be charged or static-sensitive.
- Fixture wiring adds resistance, capacitance and hum: include it in each step's `error`.
- Static: conductive or dissipative plate where the assembler's rules ask for it; plain acrylic charges up.

## Buying one
Send the assembler or fixture maker the board file, `design/fixture.toml`, the drawings as reference, the netlist with test points (IPC-D-356A),
one bare and one assembled board. Ask for their pad and hole rules **before** layout is finished and put them in the policy.
