# Comparing approaches

Part of brainstorming-hardware. The person's pick is the most expensive decision in the project, and they make it from
your table. A row that says "efficient, but needs filtering" gives them nothing to decide with.

## Before you show them anything
1. **Have the limits.** Draft section 3 of `design/design.md` first: approaches are scored against numbers. Take a number
   nobody gave as your proposal, and say so.
2. **Find the driving requirements**: the four to eight that approaches differ on, or that one may miss. Always include cost,
   size and lead time, and what each approach rules out later. Rows where all are equal go in one line under the table.
3. **Put a number on every approach for each**, all on the same basis: the same losses counted, the same corner, the
   same extras. **Cost and heat come from a list** of the main parts of each approach, with protection, energy reserve, filter,
   connectors, board and assembly on it. A figure without its list comes out low, and moves after they have picked.
4. **Check the claims that would change the pick.** For each approach, name the one or two facts it stands on, and look:
   - "a part exists for this": find one, and read its rating, temperature range and stock;
   - "this topology covers the range": calculate both ends, not the nominal point;
   - "no custom parts", "cheaper", "smaller": find the item or the price.
   A claim you could not check is written as unchecked in the table, not left out.
5. **Say what fails.** An approach that misses a limit says **fails**, with the number, or says which limit would have to
   move and by how much. That includes the one you recommend.

## The table
Section 4 of `templates/design.md`. Example, for a made-up battery logger:

| | A. Primary cell, sleeps | B. Solar and supercapacitor | C. Bought logger |
|---|---|---|---|
| How it works | wakes every 10 min, sends, sleeps at 4 uA | charges by day, runs all night from 50 F | mains adapter, their radio |
| REQ-P1: 3 years without a visit | 4.1 years (calculated, 2.6 Ah at -20 C) | **fails** in December: 9 days of dark, holds 5 (calculated) | needs mains: **fails** |
| REQ-N1: -30 C | cell rated -55 C (datasheet p. 2) | capacitor rated -40 C (datasheet p. 1) | 0 C (maker's page): **fails** |
| Cost at 200, lead time | 31, stock parts (estimate) | 58, panel 9 weeks (distributor page) | 140, stock (shop page) |
| Main risk | cell pulse current at -30 C, not tested | winter sun at the site, unknown | none technical |
| Rules out later | reports faster than 1 min | nothing | our own firmware |

## The message
1. The recommendation in one sentence, with the reason that decides it.
2. The rows that separate the approaches, five at most, with **fails** visible. Link the full table in `design/design.md`.
3. What you could not check, and whether it could change the pick.
4. What you would need to hear to choose another one ("if a yearly visit is fine, B becomes the better board").
5. The question: which way do they want to go?

A picker card holds one line per option, so it never replaces the table: send the table first, then the card.

## After they pick
If drafting shows that something in the table was wrong, tell them at once: the old claim, the new number, and whether you would
still recommend it. If it changes the ranking, it is their pick again.
