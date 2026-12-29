---
name: receiving-design-reviews
description: Use when design review findings arrive, from a person, a subagent, a customer, a fab or an assembler, before changing anything or replying, especially when a finding seems wrong or unclear
---

# Receiving Design Reviews

You want to be agreeable, so you accept findings you have not checked, and you change a working circuit
because someone wrote "should be 100 nF". Or you defend your own work. Both skip the same step.

**Iron law: CHECK A FINDING AGAINST THE DATASHEET, THE SPEC AND THE DESIGN BEFORE YOU ACT ON IT OR
ANSWER IT.**

## Order
1. **Read them all** before touching anything. Findings interact.
2. **Clear up what you do not understand**, for all of them at once. Do not fix the four you understand
   while two are unclear: the two may undo the four.
3. **Check each one**: open the page it cites. Recompute the number. Is it true for this part suffix, at this
   corner, in this revision? Would the fix break something else (stability, derating, footprint, a value
   someone picked)?
4. **Settle it**:

| What you found | Do |
|---|---|
| Right, one clear fix, inside the spec | Fix it, re-run its check, record both on the finding |
| Right, needs a trade-off or touches something a person decided | Take it to them with your recommendation |
| Wrong | Say why with the page, the number or the check. Change nothing |
| Cannot be checked from here | Say what would settle it. Mark it UNVERIFIED |
| Right, but outside this work | Record it (`plan_tool.py note --kind minor`), do not widen the job |

5. **One at a time**, blockers first. Re-run the check after each, then the ones it could affect.

**Who it comes from matters.** Your own team lead's decision stands once you understand it, though you
still say what it would break. An outside reviewer, a fab's DFM report or a subagent gives you a claim to
check. A finding that reverses something the person decided goes to the person.

"Do it properly" and "best practice" are not reasons. If a suggested part or feature serves no
requirement, say so and ask whether to add the requirement.

**Reply with facts.** "Fixed: C14 is now 25 V, was 10 V on the 12 V rail; `ledger_check` 0 errors." No "great
catch", no thanks, no apology. If you pushed back and were wrong: "You were right: table 7.3 gives 1.8 V
at 85 C. Changed." Then move on.

The findings, and what happened to each, live in `design/reviews/` (running-design-reviews).

## Red flags
| Thought | Reality |
|---|---|
| "Good point, I'll change it" | You have not opened the page yet. |
| "The reviewer is senior, so it's right" | Then the check takes a minute and confirms it. |
| "I'll just add the cap, it can't hurt" | It can: inrush, stability, and a part nobody asked for. |
| "They misread it, ignore it" | Say so, with the page. An unanswered finding stays open. |
