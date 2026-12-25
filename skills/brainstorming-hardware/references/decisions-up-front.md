# Decisions to settle up front, by domain

What the domain skills need from a **person**. Go through the rows this board touches while you play
the design back. Skip what the request or a file already answers. Datasheet values are not questions:
look those up. Put each row to the person as a proposal; the last column says how to form it. Ask
outright, one at a time, only for the ones where a wrong guess changes the board.

| Domain | Settle now | How to recommend |
|---|---|---|
| Priorities | What wins between size, cost, risk and schedule; build quantity; preferred and banned vendors; margin wanted beyond policy | Low volume or R&D: risk first, then schedule. Say what it would change |
| Input power | Source and standard **with edition**; which transients apply (surge, spike, dropout, reverse), including tests outside the main standard such as spikes; ride-through or restart on dropout; which pole is earthed, if any | List each candidate test with the parts it would add, and recommend in or out |
| Outputs and rails | Continuous **and** pulse current, load step, accuracy, ripple, what the load is and how it fails | From the load's datasheet; else a typical value marked assumption |
| Pulsed loads | Current, width, rate, edges on current or on output, fault behaviour; what the load is | Never infer the load. Ask |
| High voltage | Governing safety standard and edition, who can touch what, altitude, pollution degree, potting or coating | Name the likely standard and what the alternative would change |
| EMC | Limits, figure and platform, which tests are in scope, power-lead setup | Recommend the test list for the stated market |
| Measurement | Accuracy (of reading or full scale), bandwidth, lifetime, whether a one-time calibration is allowed | State what accuracy costs with and without calibration |
| Processor | Exact device or family, clock accuracy, safety role, boot and debug access | Recommend one the team already uses, if any |
| Interfaces | The other end, cable type and length, rate, isolation, connector family, who owns the far side | Recommend the slowest rate and the connector that meet the need |
| Operation | What must never happen; restart after a power cut or a fault; who may start, stop and clear faults; what the board does when the host is silent; who writes the firmware | Recommend safe and stopped until a person or the host acts |
| Environment | Ambient, cooling path, vibration, life | Recommend the worst case that the enclosure implies |
| Enclosure | Metal or plastic, bought or made; mounting and cable direction; what it is cleaned with and the IP rating; who may touch it | A stock box in the size the heat needs, painted metal above a few watts |
| Build | IPC class, layer count, height and outline limits, finish rules such as pure tin, assembler limits | Policy file first; else industrial defaults |
| Test fixture (optional) | Whether boards are tested in a jig: yes, no or later. Who tests, how many | Propose from the quantity: no up to about 10 boards, else yes or later (designing-test-fixtures). No answer is "later" |
| Documents | Who reads them, contract deliverables, markings | None unless the program asks |

## Likely trade-offs
Before asking, name the two or three requirements most likely to conflict on this board (accuracy
against temperature range, efficiency against size, a rating against available parts). For each, ask
for a **fallback rule** now: "If no part meets 0.8 % at -55 C, I recommend a one-time calibration
before relaxing the spec. OK?" The answer goes in the spec with the person's name, and settles the
question before the work reaches it.

## Example of a good question
"**Input spikes.** Should the input also survive DO-160 spikes (600 V, 10 us), beyond MIL-STD-704?
I recommend yes if this could fly on more than one aircraft: it adds a second clamp and about 1 cm2
now, but a redesign of the front end later. If you say no, the front end is a single TVS."
