# The chosen approach in full (sections 5 to 9 of `design/design.md`)

Part of brainstorming-hardware, after the person picked. The reader should be able to follow current and signals through the board
and see why each limit is met. A block diagram and a list of budgets do not show that. Writing out how each block works is also where
faults surface: a sense resistor inside the wrong loop, a loss nobody counted, a protection that trips on its own overshoot.

**Every limit is split into a budget with margin before parts are chosen.** "Should fit" is not a budget.

## How much to write
| Tier | Sections |
|---|---|
| T1, or one simple block | half a page: what it does, limits with reasons, decisions |
| T2 | all of them. A block is two to five sentences. Insulation only where there is isolation or more than 60 V |
| T3 | all of them in full, with start-up and shut-down, stress and insulation tables |

## Section by section
1. **How it behaves (5).** Block diagram with nodes named as in section 6. Normal use as the user meets it. Then one row per fault:
   each connector shorted, open, reversed or miswired; each supply missing; each sensing or feedback path open; the
   load failing. Also the supply anywhere between zero and its minimum, slowly falling and slowly rising: what is on, what is off,
   and at which level it comes back. A fault with no safe answer is a design problem to solve now.
2. **Power tree (6).** Every rail: source, voltage and tolerance, load (typical, maximum, pulse), dissipation in what makes it,
   sequencing, and what happens when another rail is missing.
3. **Block by block (6).** From input to output, then control. For each: what it does and how; starting values with the
   calculation in a line; its worst case and at which corner; what it needs from its neighbours; what sets its limits; and
   why this circuit rather than the usual alternative. For a control loop: what is sensed, against what reference, where the
   poles are, the crossover aimed for, and what happens on a load step. For sensing: where ground is, and what else flows through
   that node.
4. **Start-up and shut-down (6).** Step by step with times: what is alive before what, what holds the output off, what
   discharges, and what happens on a second start.
5. **Budgets (7)**, each a table that adds up, with the margin:
   - accuracy: offset, gain, tolerance, temperature drift, ageing, noise. Worst-case sum and RSS (verifying-by-analysis)
   - power and efficiency: every loss, including gate, winding, snubber and housekeeping; then heat per part and Tj at the
     highest ambient
   - noise and ripple; timing; voltage headroom at the worst corner; stored energy and discharge where they matter
6. **Stress (7).** Every part that carries real voltage, current or power: worst stress including the fault case, the fraction
   `policy.toml` allows, the rating that needs, the rating planned. Do this before the builder check: a rating that breaks
   the project's own derating is the most common fault in a draft.
7. **Interfaces (8).** Every connector pin, the far end, and the default when it opens. With a processor, the pin map with level,
   direction, state at reset and firmware owner, who signs it off.
8. **Insulation and spacing (8)**: each pair of circuits kept apart, working and fault voltage, and what holds them off.
9. **Mechanics (8)**: outline, height zones, connector edges, where the heat leaves, zones that must stay apart.
10. **Risks, assumptions, open questions (9).** Each risk with the cheapest experiment that retires it; the plan does the biggest
    first. Each unmeasured property the design relies on goes into the ledger as `source = "assumption"` with `retire_by`.

**Write for the approver first.** Someone outside the specialty should follow sections 1 to 5 without help. Give a number its
explanation once, where it is calculated, and refer to it elsewhere. Split a paragraph that carries more than about five numbers.

Then go back to sections 1 and 3. Put the new estimates in the requirements table, and every one that is near or past its
limit in section 1, with a recommendation.

## Red flags
- A budget line with no source: each cites a datasheet, a calculation, or an analysis report.
- Margin under 20 % on a quantity that depends on an assumption nobody has measured.
- A block described by its part name ("a buck module makes 12 V") instead of how it works and what limits it.
- Pin map left to "whatever routes easiest": firmware and layout will collide later.
