# Working with background agents

What the skill asks for, and the tool that does it in Claude Code. Tool lists change: use what your session offers, and the
last column where it is missing.

| Need | In Claude Code | Without it |
|---|---|---|
| Start a worker and stay free | the Agent tool with `run_in_background` (some versions always do), a short `description`, a `name`, a model per call | dispatch in the foreground, but only tasks of 5 minutes or less, and say so before you start |
| Hear that it is finished | a notification in a later turn. Nothing to poll | read its report file |
| Ask it, correct it, wake it for a fix round | `SendMessage` to its name or ID. A finished worker comes back with all it knew | a fresh worker with the brief, the report and the findings |
| Hear from it halfway | tell it to write its first number to the report file; a background worker may also message `main` | the report file |
| Stop it | `TaskStop`. Its files stay, and a stopped worker can be woken | let it end; do not use its result |
| A long simulation or autoroute | Bash with `run_in_background`, output to a file; it notifies when it ends | shorter runs, one corner each |
| See what is alive after a compaction | the task list, then `plan_tool.py status` | `design/work/` by date |
| Show the person where things stand | one line in the chat; a task or progress list if the session has one | one line in the chat |

**Permissions.** A background worker cannot answer a prompt by itself: it surfaces with you or is refused. Before the first dispatch, run once
yourself each kind of command the workers need (python3, ngspice, kicad-cli, a download), so that the prompts come while the person is there.

**A turn limit** (`maxTurns` in an agent definition) ends a worker that goes round in circles. What it returns is partial: read it as a draft.

**Batching.** Ten small tasks of one kind (read ten datasheets for one rating each) are one brief with ten rows and one report, not ten workers.
Each worker starts by reading the same files again, and that is most of its cost.

**Agent teams** (several sessions with a shared task list that message each other; experimental, off by default) are for work whose parts
argue: two approaches defended against each other, or a fault with three possible causes. They cost much more than subagents, and a
plan with one designer at a time gains nothing from them. Use them only when the person has turned them on and asks.

**Waiting.** With nothing else ready, wait 5 to 10 minutes at a time, never in one open-ended call. After each stretch compare what you think is
running with what is, and post one line: "T5 loop model running for 12 minutes, first margin 52 degrees at full load."
