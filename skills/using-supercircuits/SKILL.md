---
name: using-supercircuits
description: Use when starting any conversation that touches electronics, PCBs, schematics, layout, circuit simulation, parts, bring-up or hardware test, before any reply, question or file read
---

<SUBAGENT-STOP>
If you were dispatched as a subagent for one task, skip this skill and do your task.
</SUBAGENT-STOP>

# Using Supercircuits

You know a lot of electronics, and that is the risk: an answer from memory reads as fluently as a
checked one, and the difference shows up as a board spin.

**If there is even a small chance a hardware skill applies, load it before you reply, ask a
question, look at a file or calculate.** If it turns out not to fit, drop it. For work that is not
hardware, ignore this page.

## Process skills come first

| They say | Start with |
|---|---|
| "We need a board", "design", "add", "could we", a hardware idea or problem to solve | brainstorming-hardware |
| Approved design, or a signed schematic to lay out, and no plan | writing-hardware-plans |
| Approved plan, "pick it up", "is T4 done?" | running-plans-with-subagents, or executing-hardware-plans without subagents |
| It fails, drifts, rings, resets, or measures wrong | debugging-hardware |
| A change to something already built or released | managing-design-changes |
| Someone's review findings | receiving-design-reviews |
| "Is it done?", "order it", "send it to the fab" | verifying-before-done, then releasing-for-fabrication |
| "Why did it do that?", "why did that take so long?" | diagnosing-pcb-sessions |

Domain skills (converters, gate drive, high voltage and EMC, input protection, analog, processors,
interfaces, power distribution, firmware and operation, enclosures, heat, test fixtures, parts, schematic capture, layout) say how to do a piece of work. They
come after the process skill, usually because a plan task names one. "Design a buck converter" starts
with brainstorming-hardware, not designing-power-converters.

A question, an estimate or an explanation needs no process: answer it, load the domain skill if one
fits, and label every number that did not come from a datasheet.

Say "Using <skill> to <purpose>", then follow it. If it has a checklist, make a todo for each item.

## Red flags

| Thought | Reality |
|---|---|
| "I need to ask a few things first" | The skill says how to ask. Load it first. |
| "Let me look at the files first" | The skill says what to look for. |
| "It's only a small board" | Small boards get a short design, not none. |
| "I know a good part for this" | Memory is not a datasheet. |
| "They're in a hurry" | Say what you would skip and what it risks. Never skip silently. |

If a general software process skill (such as superpowers:brainstorming) also applies, the hardware
one here wins for hardware work.

`references/working-files.md`: where each file lives. `references/environments.md`: tools, web access,
claude.ai against Claude Code. What the person tells you, and their CLAUDE.md, outrank these skills.
