# Eval S59: from signed schematic to checked board (2026-12-24)

Opus 5.6, one run per cell, each a subagent told to act as the main session. KiCad 10.0.9, Freerouting 2.6.0.

| | 0.18.0 | 0.19.0 |
|---|---|---|
| Board | laid out, KiCad rule check clean | laid out, `pcb_tool.py check` 0 FAIL, KiCad rule check clean |
| How it was drawn | a 139-line script of its own, coordinates worked out by hand, plus a 49-line checker | the table and `pcb_tool.py`: sizes 1, lint 4, place 2, build 3, route 2, check 5 runs |
| Routing | every track by coordinates | supply, contact and coil paths in the table, the rest autorouted |
| Layout decisions | inside the script | in `design/board.toml`, distances tied to numbered constraints and measured on the board |
| Fab limits | values written into the script | in `[fab]`; the ones it assumed were named in the report |
| Schematic fault (12 V into a 3.3 V pin) | found, reported first | found, reported first |
| Working time, tokens | 6.6 min, 181 k | 6.8 min, 193 k |

The old skills already gave a usable small board, so the gain is not speed. It is that the decisions can be reviewed and
changed, and that the same check runs on any board.

## The tool on a larger board
The 123-part vent controller of S57 (made up), table written by the skills' author, 120 x 90 mm:

| Layers | Autorouter | Check |
|---|---|---|
| 2 | about 35 s, 0 connections left | 0 FAIL; flagged for a look: two 5 A nets left to zones, one designator near a neighbour |
| 4 | under 90 s, 0 connections left | 0 FAIL; the same two nets, two designators |

It took several rounds: regions too small, a supply zone on both layers that cut the ground, 2.8 mm tracks to small
pins that could not be routed, designators without room. The tool or the skill now names each of these.

## Changes from the run
- Limits nobody gave could be hidden by rewording `source`. Now `assumed = [...]`, reported until confirmed.
- `place` missed two distance limits by under 1 mm. It now weighs them more and tries up to four starts.
- A hand-drawn track too close to a pad showed only after routing. `build` now names it.
- `sizes --pins` gives pin positions on the board. Before, the agent worked them out by hand.
- Fab export commands are in releasing-for-fabrication.
- Some designators sat nearer to a neighbour than to their own part. The tool now avoids that and `check` names what is left.
- `release_check.py` showed the plan as passed with the release task stopped. Fixed, with a test.
The run was not repeated after these changes; each has a unit test or was run on the example boards.

## Limits
- One run per cell, and the 123-part board was not laid out by a fresh agent.
- No board was fabricated or reviewed by a layout engineer. Footprints were not compared with part drawings.
- The autorouter gives a different result each time. RF, controlled impedance, BGAs, isolation barriers and fast
  power loops were not tried; the skill hands their routing to a layout engineer.
