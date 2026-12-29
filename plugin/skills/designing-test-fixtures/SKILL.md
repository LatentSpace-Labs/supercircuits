---
name: designing-test-fixtures
description: Use when someone wants a test jig or fixture, pogo pins or a bed of nails, a production or end-of-line test, or test points for one - and when a design, a plan or a finished board reaches the point where a fixture has to be offered
---

# Designing Test Fixtures

You know what a pogo-pin jig looks like, so you draw one. What goes wrong is not in the picture: pads that are all on the other side,
a rail with no pad at all, a board that also fits turned round, a probe that never touched and read "no short", a plate drilled in
mirror image, eight springs that crack a capacitor. Act as the test engineer who has to
defend why a board was passed, and who knows that the board decides most of it before it is ordered.

**Iron law: NO FIXTURE UNLESS THE PERSON SAID YES. AND ONCE THEY DID, NO BOARD IS ORDERED BEFORE `fixture_check.py access` SHOWS 0 FAIL, AND
NO PLATE IS DRILLED BEFORE `check` SHOWS 0 FAIL AND 0 UNVERIFIED.**

## The option: who asks, and when
A fixture costs days and pays only with quantity. It is offered with a recommendation, inside a message that goes out
anyway, never as a stop of its own. The answer is one line in `design/design.md`, section 10:
`**Test fixture:** yes | no | later (<name or "agent's proposal">, <date>): <reason>`

| Moment | What to say |
|---|---|
| Design (brainstorming-hardware) | one proposal, once the quantity is known, and a line in the design they approve |
| Plan (writing-hardware-plans) | if "later": one line under "Decisions ahead". Before placement, pads are free |
| Accepting the design, and release | if "later": last chance. After the order only what the board already offers can be probed |
| Test plan (planning-bringup-and-test) | if "later", or if the quantity grew |

- **Recommend from the numbers**: boards to test x minutes saved, against the cost of building it, and what a bad board does when it slips
  through. As a rule: up to about 10 boards, cables and the test plan; 10 to a few hundred, a plate with probes; above that, or where an
  assembler tests, their fixture and this file as its brief. Say when you would not build one.
- **No answer is "later"**, never yes. **No is final** until the quantity, the board or who tests it changes: do not ask again.
- **While it is "later", keep it possible**: a pad for each rail and for ground on one side, two holes without copper that are not symmetrical.
  Add these where they cost nothing, list them as your call, and build nothing else.

## Inputs
Asked for only after the yes, together, each with a proposal: how many boards and how often; who runs it (technician, assembler, operator); which
instruments they own; what the test has to catch; programming and serial numbers; time per board. The rest comes from the files:
test plan, analysis reports (what a good board reads), the board.

## Steps
1. **What must it catch?** Assembly faults, not the design: bridges, missing, reversed or wrong parts, dead rails, firmware. The design
   was proven once, on the bench. List each step with the fault it finds: `references/test-steps.md`.
2. **Can a cable do it?** Nets on connectors go through the mating connector. Edges, RF and high-impedance nets stay off the probes: list them
   under `[[fast]]` with what is seen instead.
3. **What can be reached?** `python3 <plugin>/scripts/fixture_check.py points hw/<board>.kicad_pcb` lists every net with its pads, top and bottom.
   Pick **one side**. A net that a step needs and nobody can reach is a change to the board: say so now, with the pad to add and its place.
4. **Write `design/fixture.toml`** from `templates/fixture.toml`. Probe sizes come from the drawing of the maker being bought from; probes
   sold under one name differ in force and size. `references/fixture-mechanics.md`: probes, stroke, force, pressers, plates.
5. **Before the board is ordered**: `fixture_check.py access design/fixture.toml --policy design/policy.toml`. 0 FAIL. The release gate runs it too.
6. **Before anything is made**: `fixture_check.py check ...`, then `draw ... -o test/fixture`: probe plate, press plate, wiring side,
   `wiring.csv`. Look at every sheet. Check one probe that is off centre against the real board or a 1:1 print: mirrored plates are the classic loss.
7. **Run the steps dry**: `python3 <plugin>/scripts/fixture_run.py design/fixture.toml --serial TEST --simulate`. Commands are written from the instruments'
   manuals; the dry run shows the order, not that a command is right.
8. **Prove it** with a good board and with faults put in on purpose: `references/proving.md`. Only then `[proven]`, and only a person who saw it is named there.
9. **Hand over**: `test/fixture/README.md` with how to load, start and stop, what to do with a failed board, spare probes, and when to prove it again.

**Paper only until they order.** Parts lists and drawings are yours; ordering, drilling, powering and `[proven]` are theirs.

## Safety
The program is not a safety device. Current limits are set on the supply, the stop switch cuts every supply, and above `interlock_v` (60 V) the lid switch
breaks the supply's enable in hardware. The board is emptied before the lid opens, and something shows it. A laser, a motor or a heater is replaced by a
dummy load. Without an answer for these, the check stays UNVERIFIED and nothing is powered.

## Good and bad
Bad: "Here is a pogo-pin jig: 12 probes, laser-cut acrylic, about 60 euros." (For five boards, with all test points under the tall parts.)

Good: "For five boards I would not build one: cables and the test plan take 20 minutes a board. If you expect 50 or more, two things have to change
on the board before you order it: the 5 V rail has no pad anywhere, and the four mounting holes let the board go in turned round. Both are free today."

## Completion checklist
- [ ] The person's yes is in `design.md` with name and date
- [ ] Each step names the fault it finds, and where its limits come from
- [ ] `access` 0 FAIL before the board order; pads that had to be added are in the layout
- [ ] `check` 0 FAIL, 0 UNVERIFIED before drilling; every sheet looked at, one probe checked for mirroring
- [ ] Dry run passed; every instrument has its `off` commands
- [ ] Proven with a good board and planted faults, or marked "not proven" in the hand-over
- [ ] Report says what the fixture does **not** catch

## Red flags
| Thought | Reality |
|---|---|
| "They said yes to the board, so I'll add the jig" | They did not say yes to a jig. Offer it in one line. |
| "I'll stop and ask whether they want a fixture" | It goes into the next message that is due. Work goes on. |
| "The test points are there, so it can be probed" | On which side, at what size, under which part? Run `points`. |
| "No short measured" | Did the probe touch? Contact first, and an upper limit. |
| "All boards passed, so the fixture works" | It has never failed one. Give it a bad board. |
| "Limits: 5 V +/- 10 % to be safe" | A wrong resistor passes that. Limits come from the worst-case analysis. |
| "Same probes as last time" | Same drawing, same maker, same spring? |
