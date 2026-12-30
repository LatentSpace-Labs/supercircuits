# Proving a fixture

A fixture that has never failed a board has shown nothing. Prove it before the first real board, after every change to plate, wiring, steps or limits, and
at the interval the team sets. Powering the fixture and the boards is a person's step.

1. **Empty**: every probe rung out to its plug against `wiring.csv`; stop switch and interlock cut the supplies with the program running.
2. **No board**: the test fails at `contact`.
3. **Good board**, checked on the bench by the test plan: passes, and each reading agrees with the bench meter within the step's `error`.
4. **Same board ten times**, taken out each time: spread of each reading well inside its limits, no contact failure.
5. **Faults put in on purpose**, one at a time, on a board that can be spared: at least one per step. A 100 ohm resistor from a rail to ground (inside the
   current limit), a feedback resistor of the next value, a lifted connector pin, an LED taken out, no firmware. Each has to fail **at the step that
   names it**.
6. **First article**: marks of all probes in the middle of their pads; strain on the board if the estimate was above half the limit; no part touched.

Record in `test/fixture/proving-<rev>.md`:
`| Fault put in | Should fail at | Failed at | Reading | Board | Date | By |`

A fault that passes is the result that matters: add a step, narrow a limit, or write it under "does not catch". Then a person who was there fills in
`[proven]`. `fixture_run.py` refuses production runs without it.
