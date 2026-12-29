# Writing the requirements (section 3 of `design/design.md`)

Part of brainstorming-hardware. The conversation settled what the board is for. This turns it into numbers that a test can
check **and that a person can judge**. A limit without its reason can only be accepted blindly. **No topology is final,
and no part is chosen, before each requirement has a number, a limit and a way to verify it.**

## Each requirement
| Column | Holds | Example |
|---|---|---|
| ID | group letter and number, never reused | REQ-O3 |
| Requirement and condition | one testable statement, with the corner it holds at | Output accuracy, -40 to 85 C, line and load, after one calibration at 25 C |
| Limit | number and unit, minimum or maximum | +/-0.5 % of 48 V |
| Estimate today | what the design is expected to reach, by hand. Empty when there is none yet | 0.31 % worst case |
| Why this number, and what changing it does | where it comes from, and what a looser **and** a tighter value would buy or cost, in parts, size, money, time or risk | the charger's own tolerance is 1 %. 1 % would save the precision divider (about 2 per board); 0.2 % needs trimming over temperature |
| Verify | A analysis, S simulation, T test, I inspection | A, T |
| Status | given by <name>, the standard or file, proposed, added, or changed from <x> | proposed |

- Write what changing it does for this board, not in general. "Tighter costs more" says nothing. If nothing would change, say
  that: "no part depends on it".
- An estimate close to its limit, or past it, is the most useful thing in the document. Put it in section 1 as a decision.
- A number they never gave is your proposal. A value from a standard you have not read is UNVERIFIED, with where it came from.
- One limit per row: three in one row cannot be verified one by one.
- **Two lines at most in the "Why" cell** (about 35 words). It gives the reason and the price of moving it; the calculation is in section 7,
  once, and the row refers to it.
- Anything that switches on a level (lockout, warning, trip, restart) has both levels, on and off. One level chatters.

## Process
1. Start from the conversation and the files. Draft the requirements that drive the approach **before** comparing approaches.
2. Cover the checklist below, then the fault cases of section 5: each promise made there is a requirement too.
3. **Scope.** Each "optional" feature is in scope with a requirement, out of scope, or a named assembly variant.
4. **Open questions**: question, recommendation, owner, which task it blocks. Work continues on everything it does not
   block. One that could change a part or the architecture is raised in the conversation or in the builder check's one round.

## Checklist (cover every row, even if the answer is "n/a")
- Function, operating modes, states and transitions; the load (I-V curve, compliance, capacitance)
- Electrical performance: ranges, accuracy, noise, bandwidth, edges, ripple, efficiency
- Timing: pulse width, rate, duty, latency, jitter, sequencing
- Power: input range incl. transients and brown-out, budget, battery life if any
- Interfaces: connectors, levels, protocols, cable lengths, isolation, firmware-visible signals
- Protection and fault behaviour: reverse polarity, ESD, over-current, response time, safe state
- Environment: temperature (operating and storage), humidity, altitude, vibration, IP rating
- Compliance and safety: EMC class and market, safety standard (mains, laser, medical),
  creepage/clearance needs, RoHS/REACH
- Mechanical: outline, height zones, mounting, connector positions, keep-outs
- Manufacturing: volume, IPC class (2 or 3), fab and assembler, layer count and cost target
- Test: production test approach, available lab equipment, calibration needs
- Lifecycle: product life, second sources, preferred vendors, approved vendor list

Standards: name the edition. `standards.md` says where the official copies are, how to search for them, and what to do when
one cannot be opened. Keep the PDFs you read in `design/standards/`.

## Red flags
| Thought | Reality |
|---|---|
| "I'll assume typical values" | Write it as a requirement with status "proposed" and the reason, so they can judge it. |
| "The reason is obvious" | To you. The person approving may be the one who knows it is wrong. |
| "They'll correct me if it's wrong" | Only if they see what it costs them. |
| "It's just under the limit, fine" | With hand estimates, that is a coin toss. Raise it in section 1. |
