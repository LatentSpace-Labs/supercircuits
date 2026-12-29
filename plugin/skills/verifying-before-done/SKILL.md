---
name: verifying-before-done
description: Use when about to say that hardware work is done, fixed, passing, checked, ready or correct, before ticking a task, saving a revision, committing, reporting to a person or moving on, and when a subagent reports success
---

# Verifying Before Done

You finish the work and the sentence "all checks pass" writes itself. Sometimes you ran the check before
your last edit. Sometimes a worker ran it. Sometimes nobody did.

**Iron law: NO CLAIM WITHOUT THE CHECK RUN, IN THIS MESSAGE, ON THE FILES AS THEY ARE NOW.**

## Before the claim
1. **Which check proves exactly this sentence?** Not a nearby one.
2. **Run it**, in full, now.
3. **Read all of it**: exit code, FAIL count, UNVERIFIED count, warnings.
4. **Does it say what you are about to say?** If not, say what it says.
5. **Then claim it, with the evidence**: "`converter_check.py`: 0 FAIL, 0 UNVERIFIED, 14 rows."

| Claim | Proves it | Does not |
|---|---|---|
| "The rail meets its spec" | the checker, 0 FAIL and 0 UNVERIFIED | a typical value, a nominal run |
| "The part is suitable" | datasheet rows at the operating point, derated | "commonly used for this" |
| "The schematic matches the design" | `sch_tool.py check` and the ERC | looking at it |
| "The BOM is right" | `ledger_check.py` on the exported BOM | the BOM you typed |
| "The simulation passes" | the limit written first, a metric seen to fail, all corners | a plot that looks right |
| "The fix works" | the original failing test, re-run | a different test passing |
| "The worker finished it" | its check re-run here, and its files read | its report |
| "The task is done" | `plan_tool.py done` accepted it | everything above it done |

**STALE is not a pass**: the evidence is older than its inputs. WAIVED is a named person's yes to one row at
its value of that day; only they can give it.

**UNVERIFIED is not a pass.** Nor is "no errors" from a tool that did not run, or that is too old to run
the check. Say "not run: KiCad 7 has no ERC".

"Should", "probably", "looks", "seems" and "Great!" before the output are the signs to stop and run it.
Being tired, late or nearly there changes nothing.

Whole-board claims ("ready", "release it", "order it") need releasing-for-fabrication on top.
