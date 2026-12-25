# One design file, 2026-12-24 (S61, Opus 5.6, one run each)

Same request and same answer from Lena, with the skills of 0.20.0 and a draft of 0.21.0. A fresh reader then compared both
designs without knowing which skills made them, and recomputed the main numbers.

| Reader's score, 1 to 5 | 0.20.0 (three files) | 0.21.0 (one file) |
|---|---|---|
| The approver can judge limits and decisions | 3 | 5 |
| Comparison is fair and enough to pick from | 2 | 5 |
| An engineer can plan from it | 3 | 4 |
| Numbers hold when recomputed | 2 | 4 |
| Readability | 4 | 3 |

- The reader would take the 0.21.0 design both as approver and as builder.
- 0.20.0: heat inside the box and the fault voltage came out optimistic, and by the reader's calculation both break the design's own limits.
- 0.21.0: dense, 5,800 words against 4,300. Lockout and restart had one level, so a sagging battery could cycle the load. It never asked
  which battery pole is earthed.
- In both runs the cost of the picked approach rose after the pick (30 to 43, and 35-45 to 53 pounds), because the first figure left parts out.

Added after this run, and **not run again**: shorter "Why" cells, both levels for every threshold, supply behaviour between zero and
minimum, cost and heat from a parts list before the pick, the earthing question. A decision-number check that clashed with diode
designators was removed.

`design_check.py`: 0 FAIL on the new design, 10 on the old one. One run each: this shows the direction, not a rate.
