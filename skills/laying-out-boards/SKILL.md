---
name: laying-out-boards
description: Use when a reviewed schematic has to become a board, when parts have to be placed, routed or labelled on one, or when a board file someone else laid out has to be checked against the design
---

# Laying Out Boards

You can write a script that puts copper in a board file until the rule check goes quiet. The coordinates then
live in a throwaway script, the fab's limits came from memory, and nobody can review why a part sits where it
does. A layout is a set of decisions: outline, fab limits, widths, places, labels. Write the decisions down,
let the tool draw them, and prove the result from the board file.

**Iron law: EVERY LAYOUT DECISION IS IN `design/board.toml` BEFORE COPPER IS DRAWN. A BOARD IS LAID OUT WHEN
`pcb_tool.py check` SHOWS 0 FAIL ON THE FILE AS IT IS NOW, AND YOU HAVE LOOKED AT EVERY SIDE.**

## Before you start
- The schematic is reviewed and its netlist exported (capturing-schematics). A fault found now goes back to
  the schematic; it is not patched on the board. If its owner is away: stop the release task with the fault and a
  recommended fix, and finish the layout if the fix moves only a few parts.
- `design/layout-constraints.md` exists (layout-for-performance). With no constraints yet, write them first.
- KiCad 8 or newer runs: `pcb_tool.py sizes` answers. Without it, see the last section.
- **Decide who routes.** Take the board yourself when it is low-frequency, below 60 V, and has no rail that
  switches amps in nanoseconds. For RF, controlled-impedance buses, BGAs, isolation barriers and fast power
  loops, do the table, placement and rules, then hand routing to a layout engineer. The plan
  says which; if it does not, this list does.

## Steps
1. **Write `design/board.toml`.** The format is in the head of `scripts/pcb_tool.py`.
   - `[fab]`: read the limits on the fab's page for the service being ordered. Give the link and date. No fab
     chosen: use the limits in the policy or architecture, name that file in `source`, and list every limit nobody
     gave you under `assumed`. Do not word `source` so that the line goes away.
   - `[classes]`: `amps` from the current budget, at the worst case, for every net that carries more than a signal.
   - `[place]`: what the enclosure or the user fixes: connectors, holes, controls, indicators. Then the parts a
     constraint fixes.
   - `[[region]]`: one box per block of the schematic, in the order the power and signal flow, noisy blocks
     away from sensitive ones. `sizes` shows the area each needs.
   - `[[near]]` and `[[apart]]`: every distance in the constraint file, with its number as `why`. Decoupling
     capacitors at their pins are the usual ones. Distances run from pad centre to pad centre.
   - `[[spacing]]`: distances one gap per class cannot say: by voltage difference, between two circuits (an isolation barrier), to the
     board edge, and over or under on the next layer. Needed above 60 V and for every barrier. `source` names the standard; a number you
     assumed says "assumed:". The router does not know these rules: route such nets yourself, or give them a class with the largest gap.
   - `[[loop]]`: every loop that switches amps in nanoseconds, with the inductance budget from the drive or converter worksheet as
     `max_nh`. It needs `[board] stack`, the fab's real insulation thicknesses, and numpy.
   - `[labels]`: what each connector pin does, in the words of the person who wires it.
2. `pcb_tool.py lint design/board.toml`: **0 FAIL.**
3. **Place**: `place`, then `build`, then look at the picture (below). Move what is wrong: a part you change in
   `design/placement.toml` stays, `--redo <region>` tries one region again.
4. **Placement review** (running-design-reviews) before routing. This is the cheapest point to change.
5. **Copper you decide**: `[[route]]` for supply paths, sense pairs, clocks and anything a constraint names;
   `[[zone]]` for ground and currents above about 2 A. `sizes --pins` gives each pin's place on the board. `build`
   again: it names your copper that is too close to another pad. With a `[[loop]]`, run `loop` now: it reads the filled zones,
   and a zone is quicker to reshape before routing than after.
   `references/placement-and-routing.md` has the order and the usual faults.
6. **The rest**: `pcb_tool.py route` runs the autorouter. Connections left over mean the placement is wrong:
   move parts, then route again. It stays out of inner layers that hold a zone, unless `[board] open` names them. At `--minutes` it stops and keeps what it has: run it in the background, and look at a first result after a few
   minutes. Never narrow a track or a gap to make it fit. Save a step with the board and its `.made`
   file; the `.route.log`, `.drc.json` and `.kicad_prl` files are leftovers (in git, list them in `.gitignore`).
7. `pcb_tool.py check`: **0 FAIL**, and every UNVERIFIED line answered in the report.
8. **Look at it**, both sides:
   ```
   kicad-cli pcb render --side top    -o top.png    hw/<board>.kicad_pcb       # KiCad 9 or newer
   kicad-cli pcb render --side bottom -o bottom.png hw/<board>.kicad_pcb
   ```
   Follow each supply current from its connector to its load and back. Can every connector be plugged
   in, and every label read with the part fitted? Does a track take the long way round?
9. Back to layout-for-performance for extraction, then the layout review, then releasing-for-fabrication.

## Silkscreen
The tool prints and checks: a designator beside every part, off the pads and not under a body; a mark that shows
which way round each polarised part goes; the function of each connector pin; board name, revision, date, and room for
a serial number. Sizes are the stricter of the team's policy and the fab. `references/silkscreen.md` has the numbers
and their sources. What the tool cannot judge is yours: is the wording clear, is the polarity right, are ratings and
warnings (fuse value, voltage, "hot") where a person needs them? Add them as `[silk] text`.

## Changing it later
- **Nobody has edited the board**: change the table, `build`, `route`, `check`.
- **A person has worked on it in KiCad**: it is theirs, and `build` refuses to overwrite it. Say what to change,
  let them draw it, and run `check`. `--force` only on their word.
- A new netlist (schematic change): export it, `check` says which pads and parts differ.

## Without KiCad, or with another tool
The table is still the layout brief: outline, fab limits, widths, regions, distances, labels. Hand it over with the
constraint file. Say that no board was drawn and no rule check was run.

## Red flags
| Thought | Reality |
|---|---|
| "I'll write a quick script with pcbnew" | Then the decisions are in the script. Put them in the table; if the tool cannot do it, draw that part in KiCad and check it. |
| "The rule check is clean, so the layout is good" | It knows clearances. It does not know that the capacitor is at the wrong pin. |
| "I'll set that rule to a warning" | The rules are the fab's. Change the board. |
| "Every distance is held, so the loop is tight" | A return plane that stops short of the switch passes every distance and can double the inductance. Run `loop`. |
| "The autorouter finished, so it's routed" | It ignores current, loops and noise. Follow the supply and sense paths yourself. |
| "I know this fab's limits" | They differ by service and copper weight. Read the page. |
| "The footprint is from the library, so it fits" | Compare it with the drawing for the exact part number, above all connectors: wire side and pin 1. |
