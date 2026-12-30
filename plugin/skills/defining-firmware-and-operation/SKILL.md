---
name: defining-firmware-and-operation
description: Use when a board with firmware needs its behaviour written down or changed - operating states, faults and restart, start and stop, settings and stored values, a serial or bus protocol, register maps, timing, a brief for a firmware developer - or when such a description has to be checked
---

# Defining Firmware and Operation

You can write a convincing description of how a board behaves in one go, and most of it will be right. What is
wrong hides where prose does not show it: the event nobody considered in one of the states, the stop button that does
nothing while the board waits to start again, the 500 ms poll read five times against a 2 s limit, the setting that the
host writes until the memory is worn out. The firmware developer then decides these alone, or builds them as written.
Act as the systems engineer who owns the behaviour and hands over a description with no holes.

**Iron law: NO BEHAVIOUR GOES TO A FIRMWARE DEVELOPER UNTIL EVERY STATE ANSWERS EVERY EVENT IN `design/operation.toml`,
`operation_check.py` SHOWS 0 FAIL, AND EVERY OPEN QUESTION HAS A NAME ON IT.**

## When to use / when not
- Use: a new board with a processor, after the design is approved; a new command, setting, state or register; a brief or an
  existing description to check, also when only its wording was asked about.
- Not: the pin map, clocks, reset and watchdog circuit (designing-processor-support-circuits); the bus's electrical side
  (designing-interfaces-and-connectors); writing the firmware itself.
- T3 when firmware switches anything that can hurt or destroy: independent review.

## Inputs
From `design/design.md`: requirements, anti-goals, how it behaves (section 5: its states and settings tables are the short
version the person approved; `design/operation.toml` is the complete one, and the two must agree), pins with their level at reset. From the
schematic: what the hardware does without firmware. From datasheets: memory endurance, sensor and actuator delays.
**Behaviour is a person's decision.** Where the design is silent, put in what you recommend and
mark it `open`, with what is `built` until then and `who` answers.
The usual ones: does it start again after a power cut, may the host start it or clear a fault, what happens when the host is
silent, how is the address set. Ask them together with your recommendation; do not stop the rest for them.

## Steps
1. **Hazards first.** Which output hurts someone or destroys something when it is on at the wrong moment? Mark it
   `hazard = true`. Then ask what stops it **if the firmware or its switch fails**. If the answer is "the firmware", or the
   protection acts through the same transistor, report it as a finding on the design, first in your message: no description can fix it.
2. **Copy `templates/operation.toml` to `design/operation.toml`** and fill in outputs, states and events.
   `references/behaviour.md` lists the events to walk through. Every state times every event gets an answer or an `[[ignore]]` with why.
3. **Reactions**: for each cause that must make a hazardous output safe, every delay in the chain at its longest.
4. **Settings and memory**: the range ends where the hardware or a requirement does, at its worst tolerance and with the control's
   own swing counted. If that is less than the requirement asks (`required_max`), two requirements conflict: mark it `open`, a person decides. How often is each one written in the worst case, for example by a host that repeats itself?
5. **Protocol**: registers, what the host polls and how often, a silent host. Confirm the far end's side with its owner.
6. **Check**, and write the tables into the text:
   ```
   python3 <plugin>/scripts/operation_check.py design/operation.toml --policy design/policy.toml --write design/operation.md
   ```
   `design/operation.md` starts from `templates/operation.md`. Explain the machine, the reasons and the tests in it; the
   tables come from the file. Repeat no number from a table in the prose; control and timing values go in as `[[constant]]`.
7. **Read it as the developer**, who has never seen the machine: what would you have to ask? Add it or list it as open.
   While answers are missing, say what can start: project setup, drivers, reading inputs, the bare protocol. Not states, faults or restart.
8. **Tests** to planning-bringup-and-test: one per reaction, per fault, per power cut (also during a memory write), and one with the
   bus fully loaded. Pin changes, missing test access and design findings go back to the design's owner.

## Checking someone else's description
Put it into `design/operation-as-written.toml` and run the check: leave out what it does not say, so that the gaps show. Do that
also when you were only asked about the wording. Leave their file as it is; report what fails, with the requirement it breaks, and
offer a corrected version as `operation-proposed.toml` and `.md`. It gets the official name when its author agrees. If the text is
about to be sent, say first whether it can go, and what the developer can start on meanwhile (step 7).

## Good and bad
Bad: "If the level is low the pump stops. It restarts when the level is back." (Stopped by hand meanwhile? After a power cut?)
Good: an answer for `stop` in the waiting state, `accepted_by = "<person, date>"` on the restart that nobody commands.

Bad: "Settings are saved when they change." Good: "`write_every_s = 10`: worn out after 1.6 years. Used at once,
stored at most every 5 minutes; a power cut can lose the last change. Accepted by <name>."

## Completion checklist
- [ ] Hazardous outputs marked; what stops them without firmware is stated or reported as a finding
- [ ] `operation_check.py`: 0 FAIL, summary pasted; each UNVERIFIED row with an owner
- [ ] Nothing hazardous starts by itself unless a named person accepted it
- [ ] `design/operation.md` written with `--write`; no number typed twice
- [ ] Open questions, each with a recommendation and what is built until it is answered
- [ ] Firmware owner named, and the far end's owner for the protocol

## Red flags
| Thought | Reality |
|---|---|
| "The normal flow is clear, the rest is obvious" | The rest is what the developer will ask about, or guess. |
| "accepted_by: agreed with the team" | A name and a date, or it stays open. You are not that person. |
| "They only wanted the wording checked" | They are about to forward it. Say what would go wrong if it is built. |
| "The watchdog covers it" | It covers a hang. Not a wrong decision, nor a switch that fails on. |
| "Stop is one button, that's simple" | Does it work while the board waits to start again? |
| "I'll put the timing in the text as well" | Two places, two values, by the second revision. |

## References
- `references/behaviour.md` - events and faults to walk through, start and restart, settings and memory, protocol, what a developer needs
