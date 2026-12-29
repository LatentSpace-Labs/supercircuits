Title: <Board>
Document: <number> rev <x>
Design revision: <x>
Baseline: <saved revision, or git tag>
Connections: design/connections.toml
Schematic: hw/<board>.kicad_sch
Status: DRAFT | RELEASED (released only with the board's release for the same baseline)
<!-- BOM: bom.csv   add this line if the parts list with specifications and prices is kept under another path -->
<!-- Previous: revisions/<x>   add this line from the second revision on: every sheet then says what changed -->
<!-- Check: sch_doc.py check docs/schematic.md; doc_check.py check docs/schematic.md. Build: sch_doc.py build docs/schematic.md.
     Keep the order: overview on one page, then the schematic, then behaviour; what is looked up stands at the back.
     A section that does not apply keeps its heading and says "Not applicable: <why>". -->

{{contents}}

# Overview
<What the board does and for whom, in three sentences. How the blocks work together. Which grounds and domains there are and what crosses between them.>

| Quantity | Value | Basis |
|---|---|---|
| <input, output, accuracy, limits> | <value> [REQ-x] | <required, calculated, simulated, measured> |

```flow
title = "How the blocks fit together"
basis = "schematic"
[[node]]
id = "in"
at = [0, 0]
text = "<block> (fig. A)"
[[node]]
id = "out"
at = [1, 0]
text = "<block> (fig. B)"
[[edge]]
from = "in"
to = "out"
text = "<net>"
```

# Schematic
{{sheets}}

# Power-up and power-down
<The order, and what keeps the outputs safe until it is over. What happens when the supply sags or comes back.>

```timing
title = "Power-up"
basis = "<calculated, delays typical>"
unit = "ms"
range = [0, 100]
phases = [ { at = 0, text = "supply" }, { at = 20, text = "reset" }, { at = 60, text = "run" } ]
[[signal]]
name = "<supply (net)>"
by = "hardware"
points = [[2, 0], [10, 1]]
[[signal]]
name = "<reset (net)>"
by = "hardware"
edges = [20]
```

| Step | What happens | Set by | Check at |
|---|---|---|---|
| 1 | | <part> | <test point, value> |

# States and controls
| State | Shown as | Entered when | What each control does here |
|---|---|---|---|
| Off | | | |

| Setting | Range | Step | How it is applied | Read back |
|---|---|---|---|---|
| | | | <DAC, register, pin; or fixed by R7> | |

```flow
title = "From power-up to a fault and back"
basis = "<proposed firmware; or: schematic, all hardware>"
[[node]]
id = "off"
at = [0, 0]
kind = "wait"
text = "<Off>"
[[node]]
id = "run"
at = [0, 1]
kind = "firmware"
text = "<Run>"
[[node]]
id = "fault"
at = [1, 1]
kind = "fault"
text = "<Fault: outputs off in hardware>"
[[edge]]
from = "off"
to = "run"
[[edge]]
from = "run"
to = "fault"
text = "<trip>"
[[edge]]
from = "fault"
to = "off"
text = "<reset>"
dashed = true
```

# Protection and faults
| Fault | Detected by | Response, time | What the user sees | Recovery |
|---|---|---|---|---|
| | | | | |

<One timing diagram per fault that has a deadline: normal, threshold crossed, cut-off, reset.>

# Interfaces and connectors
{{connectors}}
<Protocol, if there is a data link: speed, framing, commands with ranges, answers, what a lost message does.>

# Front panel and displays
<Controls, indicators, screens and what each shows in each state; or "Not applicable: <why>".>

# Analysis results
<What the models are, what they assume and what they leave out.>

| Block | What was asked | Result | Limit | Verdict |
|---|---|---|---|---|
| | | [A:analysis/reports/<x>.md] | | |

# Still to confirm on the bench
| What | Why it is open | How | Pass when |
|---|---|---|---|
| | | | |

# Changes in this revision
<What changed and why, with the change number. First issue: say so.>

# Parts list
{{bom}}
