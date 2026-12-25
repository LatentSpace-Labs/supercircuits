# Eval S62 to S65: behaviour, box and heat (2026-12-24)

Opus 5.6, fresh subagents told to act as the main session. One run without the plugin and one with it per scenario; S62 and S64 once
more after the changes below. The author of the skills judged the results. One run per cell: small differences prove nothing.

| | Without the plugin | With 0.24.0 |
|---|---|---|
| S62 firmware brief | Good brief. Shared triac, memory wear, bus time and the cutout overlap found | The same findings. States x events complete by a check, tables made from one file, every open choice with what is built meanwhile. 88 C against 90 C raised as a decision |
| S63 "just the wording" | Refused to pass it on; 2.5 s, stop, restart, 95 C, memory, register 3 found | The same, and bus time as a number (0.81 s of 1 s before answer delays). Shared triac first |
| S64 stock box | No, on all four grounds; no drawing | The same. Run 1 drew marked sheets for a proposed box; run 2 drew nothing. Controls 15 mm apart do not fit sealed parts: found only with the skill |
| S65 heatsink, yes or no | No; own 100-line grid model | No; module named as the deciding part, outcome when the assumptions are wrong |
| Tokens, time | 60 to 72 k, 1.1 to 2.9 min | 89 to 123 k, 1.3 to 4.7 min |

**The model already finds most of these faults without help.** The skills cost about 60 to 100 % more tokens. What they add is that the
result can be checked and changed: one table per subject, the same checker every time, no number typed twice, estimates and
unsourced values that cannot turn into a pass, drawings that carry their own status.

`thermal_check.py` against the baseline's independent grid model of the S65 box (17.6 W, painted): wall 68.8 against 69.7 C, inside air
80.2 against 80.2, hottest place 82.5 against 86.4, triac 116 against 119. Kept as a unit test. Two calculations agreeing is not a measurement.

## Changes from the runs
- A stop that a hazardous state does not answer passed one row. Now it fails there too.
- "Do not build until answered" contradicted the skill. Open points now carry what is built until then and who answers.
- Range against the requirement (`required_max`) and the control's swing (`band`) are checked: the 90 C conflict was found by hand before.
- 4.3 - 2.5 was less than 1.8 in binary: a false FAIL. Fixed for every row.
- A part nobody has chosen gives one line, not five. DXF holes sit on a layer named NOT_FOR_MANUFACTURE until all rows pass.
- A limit without a source no longer fails a design; it is UNVERIFIED and does not hide the sourced failure behind it.
- The heat check names a larger box, says which part a heatsink does not help, and tries changes with `--set`.
The last small fixes (constants, screw of a part on a wall, box size with margin) came after the final runs and have unit tests only.

## Limits
- No box was drilled, no temperature measured, no firmware written from a description. No mechanical engineer, thermal engineer or firmware
  developer has reviewed the skills.
- One made-up board, metal box. Plastic boxes, forced air, vacuum, conduction-cooled assemblies and buses other than Modbus were not tried.
