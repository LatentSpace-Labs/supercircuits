# Test steps

## Order
1. **contact**: resistance between two ground probes. Low and with an upper limit. Proves that the board is seated.
2. **unpowered**: each supply net to ground, before that net gets power. **Both limits finite**: a probe that does not touch reads "open", and "no short"
   would pass. Large capacitors need time to charge from the meter: wait, or give the reading its own limits after that time.
3. **power**: current limit first, then voltage, then output on. The first reading is the supply current: it finds most wrong parts.
4. **measure** the rails, lowest dependency first. A failed rail ends the test.
5. **program** the board: version and checksum read back; serial number written if the product has one.
6. **functional**, through the connectors: each input moved to two states and read back, each output into its dummy load, communication both ways.
7. **manual**: what only a person can see (light, sound, click). Ask so that the right answer is not always yes.
8. **off**: outputs off, then the board emptied, then a reading that proves it.

## What a step needs
| Field | Rule |
|---|---|
| `finds` | one assembly fault. A step that finds none is time. A likely fault with no step is a gap: list it in the report |
| `expect`, `limits` | from the worst-case analysis over part tolerances, at room temperature, plus the measuring error. Later: from the first 30 good boards |
| `error` | meter accuracy on that range, plus wiring and probe. The limit band is at least 4 times it on each side (policy) |
| `covers` | requirement IDs only if this step really verifies them: most are proven once in DVT, not on each board |

Limits as wide as the requirement find nothing: a board that uses up the whole tolerance at 25 C has a wrong part.

## Which faults
Go through the parts list by kind and ask what happens if it is missing, turned, wrong value, bridged or not soldered:
polarised capacitors and diodes, regulators and feedback dividers, connectors, crystals, MOSFETs, protection parts. A TVS or a decoupling capacitor that is
missing changes no reading in a functional test. Say so, and leave those to optical inspection or an in-circuit tester.

## Commands
`do`, `read` and `off` are the instrument's own commands, sent through PyVISA. Take them from its programming manual and name it in `source`. Ranges and
integration time are commands too. `scale` turns the reading into the step's unit. An overload reading (9.9E37 on many meters) fails a finite limit.
A programmer, a relay box or a board with its own test firmware that does not speak through VISA needs a small script of its own: name it in the step's
`ask` until it exists, and do not call the test automatic.

## Records
One file per run in `test/results/`, never overwritten: serial, time, operator, board revision, limits and readings. Look at the readings of all
boards together now and then: a rail that drifts towards a limit over a lot is a part change, before it is a failure.
