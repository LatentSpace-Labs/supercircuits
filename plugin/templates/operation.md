# <Board name>: how it operates

Status: draft | agreed by <name> on <date>. Hardware revision <x>. For the firmware developer, the host's programmer and the tester.

## 1. The machine
<What it is for, who uses it, what must never happen and why. For someone who has never seen it.>

## 2. What the hardware does by itself
<Pins, or a link to them, with the level at reset. Protections that work without firmware, and how each one is cleared.
What nothing but firmware protects against.>

## 3. Behaviour in words
<A normal day from power-up to power-off. Then each fault: what the user sees and does. Which event wins when two come together.>

## 4. Control
<How the output is worked out from the input: rule, sampling, limits, what is filtered. Values are in the tables, as constants.>

## 5. States, settings and protocol
<!-- operation:begin -->
<!-- operation:end -->

## 6. Storing values
<What is stored when, what a power cut can lose, how a broken copy is recognised.>

## 7. Tests that show it is done
| # | Do this | It passes when |
|---|---|---|
