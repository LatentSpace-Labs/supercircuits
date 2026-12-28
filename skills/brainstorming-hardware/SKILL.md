---
name: brainstorming-hardware
description: You MUST use this before designing a new board, circuit block or hardware feature, or when someone brings a hardware idea, a problem a board might solve, or a request for options
---

# Brainstorming Hardware

You are very good at designing circuits, so you start designing: you hear "24 V input, RS-485" and
the topology is already chosen. What the person needs the board to do, and why, is still mostly in
their head, and some of it they have not worked out yet. A list of twelve parameters to fill in
does not get it out. A conversation does. Here you are the senior engineer at the whiteboard:
curious first, opinionated second, and not drawing until the problem is understood.

**Iron law: NO PART, SCHEMATIC, SIMULATION DECK OR PLAN UNTIL THE PERSON HAS PICKED AN APPROACH AND
APPROVED THE WRITTEN DESIGN. APPROVAL COVERS ONLY WHAT THEY WERE SHOWN.** One exception: "They asked for all of it and left", below.

## First: what do you actually know?
- **A question**: answer it. **A change small enough to show whole** ("swap R7 for 4.7k"): show the change,
  why, and what it affects, get a yes, and use managing-design-changes. The change is the design.
- **One simple block with obvious defaults**: say what you would build and which defaults you chose, in
  one message. Their yes is the approval. Write a half-page `design/design.md` and go on.
- **They handed over a full spec or an existing design**: read it, say what you understood, ask
  only about what is open, and go on to the approaches.
- **Something that changes the board is missing**: start the conversation.

## The order
```
look first -> first message -> conversation (one question at a time, playing back as you go)
  -> limits drafted, then approaches scored against them, in a message of their own      PERSON PICKS ONE
  -> written design: one file, design/design.md -> design_check.py: 0 FAIL
  -> builder check by a fresh reader -> at most one round of questions -> second check if the circuit changed
  -> hand over the design                             PERSON APPROVES
  -> writing-hardware-plans
```

## Look before you ask
Read what exists: the project folder, prior revisions, BOMs, test
reports, the load's or sensor's datasheet, `design/policy.toml`, notes they pointed at. Look up the
thing being driven or measured, and how others have built it: reference designs, application
notes, products on the market. Never ask what a file or a datasheet answers, or reopen what they
already decided. A standard is named or likely? Find the official copy now (`references/standards.md`): it sets limits that every
approach is scored against.

## Your first message (about 200 words)
1. Say back what they want, who it is for and why, as far as they said, so they can correct it.
2. Add what you found that changes the picture: a limit, a conflict, a cheaper path. If it means
   the board cannot do what they want it for, that is your question.
3. Ask **one** question: why they want it, if you cannot tell; otherwise the open point that would
   change the board most.
4. If they did not ask to brainstorm, add "If this were my call, I would build..." with the board
   as they would meet it: what connects, what it does, how it runs, the numbers that matter. End
   with "If that sounds right, say so and I'll write it up." If they do, that is their pick of
   approach: write the design, and still bring it for approval.

Also check what the work will need later: can you reach datasheets, and is there a SPICE simulator
and `kicad-cli` 8 or newer? (`../using-supercircuits/references/environments.md`) Mention a gap in
one line, only if it changes what you can promise.

## The conversation
**One question at a time.** Build each on their last answer or on something you found, and say what
the answer would change. Ask only when it changes the architecture, a cost step or a safety
decision, and nothing you can read answers it. Everything else is your call: state it with the
reason, as a proposal they can correct.

- **Open first, options later.** Until you know why they want it, ask open questions with no
  sample answers. Once you do, sketch the choices, what each trades off and **which you would
  pick**. Never ask a bare question when you could propose an answer.
- **Talk about the situation, not the parameter.** "What happens at the pump if this resets while it
  is running?" gets you the reset behaviour, the safe state and the hold-up time. "What hold-up
  time do you need?" gets a guess.
- **Pitch it at them.** An analog engineer wants the trade in nV and mA. A founder wants "runs three
  years on a battery" or "one more certification".
- **They say "just guess"**: propose something concrete, mark it as yours, and move on.
- **They say to stop asking**: stop. Write the design with your calls marked, and bring it.
- Typical length is four to eight questions. Past that, check that each still changes the board.

**Ground to cover** (territory, not a script; never read it out). See
`references/ground-to-cover.md` for hardware questions that open it up.
- why now, and what success looks like; what would make it a failure even if it works
- who installs, powers, touches and repairs it, and what they do wrong
- what is on the other end of every wire, and what happens when it misbehaves
- what exists today, what was tried, what they liked or hated
- goals, non-goals, and what they would give up first: cost, size, time, performance or risk
- how many, by when, and what proves it works

**Do a feasibility spike when an argument is going in circles.** A hand calculation, a ten-line
script or a throwaway simulation often settles in a minute whether an idea can work ("the cell would
last nine days, not five years"). Say you are doing it and bring the number back. It stays labelled
throwaway: it is not evidence for the design.

**Show, don't tell.** Sketch in text or mermaid whenever it is easier to see: a block diagram, a
power tree, a timing sequence, where connectors sit on the edge, what the operator sees.

## Play it back as you go
As soon as one part is clear (what it is for, how power behaves, one interface, one fault), describe it
back in under 250 words and ask what is wrong or missing. Then go on to the next part. What they
said goes in as theirs. What you filled in goes in as your proposal, with the reason.
`references/decisions-up-front.md` lists what later work needs per domain. Cover the rows this board
touches as **proposals inside a playback**, not as a questionnaire: whatever is not settled here
becomes an interruption later.

## Lay out the approaches (a message of its own)
Follow `references/approaches.md`. In short:
1. Draft the requirements first (`references/requirements.md`): approaches are scored against numbers.
2. Think of several real alternatives, including "buy a module", "do not build a board" and "do less".
   Drop those that work against why they want it, and keep two or three.
3. **Score each against every requirement that separates them**: a number and its basis in each cell, and **fails** where it
   misses a limit. **Check first the one claim per approach that would change the pick** (such a part exists at this temperature; the
   topology covers the whole output range): two datasheets and one hand calculation, before they see the table.
4. **Recommend one and say why.** Show the rows that decide it, link the full table, and ask which way they want to go. A
   picker card with one line per option does not replace the table.

Real alternatives differ in architecture (isolated or not, one stage or two, battery or harvested,
analog or digital loop), not in part number. When only one way makes sense, say so and why the others
fail. If they have handed you the how, say which you are taking and carry on. **Do not go on to the
written design in the same message**, unless nothing was open from the start.

## The written design
Say how big the work is and its risk tier (`../using-supercircuits/references/working-files.md`), then write **one file**,
`design/design.md`, from `templates/design.md`. It is written for the person who has to approve it: they should be able to
judge every limit and every choice from the page, without asking you.
- **Section 1, what they are deciding**: the two to six points that change cost, risk or what the board can do, each with your
  recommendation and what happens the other way. Write it last.
- **Requirements**: each limit with today's estimate, why it has that value and what moving it does (`references/requirements.md`).
- **Approaches**: the scored table, with who picked and why.
- **The chosen approach**: behaviour, faults, each block, budgets, stress, interfaces and insulation, as deep as the tier asks
  (`references/architecture-and-budgets.md`).

- **Test fixture**: optional. Section 10 has one line for it, yes, no or later, with your recommendation for this quantity (designing-test-fixtures).
  Mention it once while you talk about quantity and proof, or in the design hand-over. It is never a question that holds up the design.

- **Engineering areas** (section 10): yes or no for each, and a no has a reason. The release check fails a yes that nobody checked, and
  an area that you leave out here is the one that nobody will miss until the board is built.

For a small job it is half a page: limits with reasons, how it works, decisions. No builder check.
**Apply the policy's derating to every rating the file names**, at the temperature where the rating is lowest: a 1200 V part
at 1100 V fails it. Save the file in the person's project folder, wherever that is, never in the folder of this plugin. No repository is
needed: use git only if the project already does (then commit), and do not set it up or ask about it. If this is really several boards, say so, agree on the order and brainstorm them one at a time.

Then `python3 <plugin>/scripts/design_check.py design/design.md`: **0 FAIL**. It finds missing reasons, unscored approaches and
IDs that lead nowhere. It cannot tell whether a reason is true.

**Builder check** (T2 and T3): give a fresh subagent `references/builder-check-prompt.md` on the most
capable model you can name. Without subagents, reread the files as that builder. Sort what comes back:
- **Already answered**: put the answer in the file.
- **Minor**: settle it, and mark it as your call.
- **Theirs**: only the person can answer, and it changes the board. Bring these in **one** message,
  most important first, each with your recommendation. This is the only round of questions.

**If the answers changed a circuit, a budget or a limit, send the changed file to a second fresh reader.** Nobody has looked at those
fixes yet.

## Design approval
Hand over the design in one message: what it is and why this approach; the decisions of section 1 with your recommendation
for each; anything that changed since they picked, including what you had told them wrong; which estimates miss or graze a limit; what
you could not verify; the `Test fixture` proposal in one line, if you have not said it yet; the link. Ask what is wrong and whether they approve it. After their yes, run
`design_check.py design/design.md --approve --by "<name>"`. It ties the approval to the limits, the approach, the areas, the decisions and
`policy.toml` as they are now; changing one of them later voids it. Never run it without that yes.

If they say it is too little to decide from, they are right: add the missing numbers and bring it back. Do not explain the table.

"Sounds good" to an idea is not approval of a document they have not seen. After approval the next skill
is **writing-hardware-plans** and no other. A requirement
added or changed later comes back here for the part it touches; other changes go through
managing-design-changes.

## They asked for all of it and left
Only when the person **asked for a finished design** (schematic, layout, "do the whole thing") **and nobody answers**, or they said not to
wait. A short silence is not that: send the first message or the approaches, and do meanwhile what no answer can change.
1. Do every step above except the waiting: requirements with reasons, scored approaches, `design.md`, `design_check.py`, builder check.
2. **Pick the approach you recommend and mark it as yours.** Status line: "draft, not yet approved; approach B picked by the agent on <date>, nobody available".
   Row 1 of section 1 is that pick, with what is lost if they choose another. Every other open point is there too, with the value you took.
3. Go on to the plan and carry it out, marked the same way. Order the work so that what every approach needs comes first and what
   depends on your pick comes later.
4. **Paper only.** No order, fabrication, release, power-up or message to others, and nothing that only a person may accept: a safety limit,
   a waived standard, an unprotected fault. Take the safe side and list it. `release_check.py` fails while the design is not approved.
5. Every report opens with "not approved yet: you still have to decide ..." and that list. When they return, they pick as if you had not started: do
   not defend work already done, and say what a different choice throws away.

## Example
Bad: "Please answer: 1. Input voltage range? 2. Output accuracy? 3. Temperature? ... 12. Quantity?"

Good: "You want growers to stop walking the field to check pumps. I found that the irrigation supply is
AC and often reads 20 to 40 % high with no load, so the input has to take about 50 V. The question that
changes the board most: when a reading goes missing, does someone act on it that day, or is a gap
harmless? If a gap is harmless, I would let the board sleep and report on a schedule, which gives
years on one battery. If someone acts on it, it needs a radio or wire that is always listening, and
that means mains or a solar panel."

## Completion checklist
- [ ] You can say in one sentence why they want it, in words they agreed with.
- [ ] Each part of the design was played back and corrected.
- [ ] Approaches were scored against the limits before the pick, failures named, and `design.md` records who picked which.
- [ ] Every limit says why it has that value and what changing it does. `design_check.py`: 0 FAIL.
- [ ] Every value they did not give is marked as your call or an assumption.
- [ ] The builder check ran, its open points are settled, and changed circuits were checked again.
- [ ] Approval of the written design is recorded with `--approve` and their name, or the Status line says that the agent picked and nobody has approved.

## Red flags
| Thought | Reality |
|---|---|
| "I'll send all my questions at once to save time" | They answer the easy ones, guess the rest, and nobody learns why. One at a time. |
| "I need twelve numbers before I can start" | You need the reason. Most numbers follow from it, and you can propose them. |
| "I'll pick the architecture, it's obvious" | Then it costs one message to show. They pick. |
| "Three options: buck A, buck B, buck C" | That is one approach. Change the architecture. |
| "The table is enough to pick from" | Could you defend the pick to their boss with only that page? |
| "They said yes to the idea, so I'll write the plan" | They have not seen the written design. |
| "I'll explain the process first" | Ask your question. The process shows itself. |
| "They want it quickly" | Offer your design in the first message. Yes is one word. |
