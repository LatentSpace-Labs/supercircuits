---
name: diagnosing-pcb-sessions
description: Use when someone asks why a hardware design session went wrong, took too long, asked too much, skipped a check, ignored the plan, chose something odd or did not use a skill, for this session or an earlier one
---

# Diagnosing PCB Sessions

You will want to explain. An explanation from memory of what you did, or meant to do, is a story. The
record is on disk.

**Iron law: EVERY FINDING CITES THE LINE IT CAME FROM. EVERY NUMBER IS COUNTED, NOT REMEMBERED. REPORT WHAT
HAPPENED; DO NOT DEFEND IT.**

## Steps
1. **Name the complaint.** What did they expect, what happened, and which one thing do they care about (time,
   cost, interruptions, a wrong value, a skipped check)? Ask one question if you cannot tell. "It was
   bad" is not yet something you can find.
2. **Find the record.** Claude Code keeps each session as JSON lines under
   `~/.claude/projects/<folder>/<session>.jsonl`, with subagents beside it. Confirm it is the right one by its
   first message and time. Then `design/progress.md`, `design/work/`, the saved steps (`rev_tool.py list`) or `git log`, and the person's shared link or
   paste if that is all there is.
3. **Lay it out in order**: each skill loaded, each question asked, each stop, each task, each subagent, with
   line numbers and times. Use a script to count.
4. **Compare with what should have happened**, only where it bears on the complaint:

| Look at | Ask |
|---|---|
| Skills | Which should have loaded and did not? What did the request say that should have triggered it? |
| Questions | Was each one settled earlier, answerable from a file, or without a recommendation? |
| Stops | Was each one of the four allowed reasons, or a choice the agent could have made? |
| Plan | Tasks done out of order, skipped, or ticked without their check |
| Evidence | Values used that no source supports; UNVERIFIED reported as fine |
| Repeats | The same page fetched, or the same check run with nothing changed |
| Time and tokens | Where they went, by step and by model |

5. **Report**: the answer to their question in two sentences, then the findings, each with its line, then
   what you could not tell. Separate three causes: the skill did not say, the skill said and was not
   followed, or the environment got in the way (a blocked site, a missing tool).
6. **Suggest, do not patch.** One change per cause, smallest first. A change to a skill goes through
   CONTRIBUTING.md: reproduce the failure first.

**Privacy.** Transcripts hold design data, customer names and keys. Nothing from them leaves the machine
or goes into an issue until it is scrubbed and the person has read the exact text.
