# How the tank heater controller works (draft for the firmware team, by Jonas)

## States
| State | What happens | Leaves when |
|---|---|---|
| Off | heater off, green LED off | button pressed, or PLC sends START: go to Heating |
| Heating | heater on, green LED on | tank at the wanted temperature: go to Holding |
| Holding | heater switches on 2 C below the wanted temperature, off at the wanted temperature | button pressed or PLC sends STOP: go to Off |
| No liquid | heater off, red LED blinks | liquid is back: go to Heating |
| Fault | heater off, red LED on | operator clears it with a long press: LATCH_RST is pulsed, go to Heating |

The level switch is read every 500 ms and must be the same 5 times in a row.
If the tank sensor is broken the controller goes to Fault.

## Settings (kept in EEPROM, saved whenever they change)
| Name | Range | Start value |
|---|---|---|
| Wanted temperature | 30 to 95 C | 60 |
| Hysteresis | 0 to 10 | 2 |
| Bus address | 1 to 247 | 1 |
| PLC timeout | 0 to 600 | 0 |

## Serial protocol
Modbus RTU, 9600 baud, 8N1.
| Register | What | Access |
|---|---|---|
| 0 | Wanted temperature | read, write |
| 1 | Tank temperature | read |
| 2 | State | read |
| 3 | Command: 1 START, 2 STOP, 3 clear fault | write |
| 4 | Hysteresis | read, write |
The PLC reads registers 0 to 4 from each of the 24 controllers in turn, once a second.
