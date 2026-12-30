---
name: designing-interfaces-and-connectors
description: Use when designing, reviewing, debugging or changing anything that leaves the board or crosses between boards - RS-485, CAN, UART, SPI or I2C over cable, Ethernet, USB, isolated links, termination and bias, data rate, cable length and stubs, connector choice, pinout and contact ratings, harnesses
---

# Designing Interfaces and Connectors

You know the physical layers well, and you will lay out an isolated RS-485 port or a sealed
connector pinout in minutes. Your blind spot is the numbers at each end. You give connector
families and contact ratings from memory, assume a transceiver's unit load or a slave's
clock-to-output delay, count paralleled contacts as sharing current, and treat a clock change
as a firmware edit. Those problems appear in the harness, in the field, or hot. Act as the
engineer who signs the interface control document: every pin, rating and delay has a source,
and both ends agree.

**Iron law: NO INTERFACE OR CONNECTOR DECISION IS FINAL UNTIL BOTH ENDS AND THE CABLE ARE
DEFINED IN AN INTERFACE TABLE, EVERY RATING AND DELAY COMES FROM A DATASHEET REVISION, AND
`interface_check.py` SHOWS 0 FAIL.**

## When to use / when not
- Use: any external port, cable or board-to-board link; a new connector or pinout; a change
  of data rate, cable length, node count or termination; bus errors, especially with
  temperature or cable changes.
- Not: on-board parallel buses and DDR (layout-for-performance and verifying-by-analysis).
- Tier: T1 for a rate change on an existing link; T2 for a new interface; T3 if it carries
  safety signals or crosses an isolation barrier.

## Inputs
In an approved plan, read these from the spec, ledger and datasheets and do not ask again; if one
is missing, look for it, then hold only the task it blocks (executing-hardware-plans). For a
new design these are settled in brainstorming-hardware first. Otherwise ask one at a time, the one that
changes the most first, each with your recommendation.
1. **Both ends**: our part and the other end's (or its spec), who owns each, what else is on
   the bus (node count, unit loads, other terminations and bias).
2. **Cable**: type, impedance, gauge, length, shield, stubs, connectors at each end.
3. **Rate and timing**: data rate, clock rate, mode; timing tables of both ends.
4. **Environment**: vibration, temperature, sealing, mating cycles, EMC and surge levels
   (designing-input-protection), isolation (designing-for-high-voltage-and-emc).
5. **Connector**: currents per pin, voltages, signal counts, keying, mating partner.

## Process
1. **Interface table** in `design/design.md`, section 8: per pin, signal, direction, voltage,
   current, both ends, cable conductor, shield handling. The other end's owner agrees.
2. **Physical layer** (`references/buses.md`): termination at the two ends only, fail-safe
   bias at one node, rate x length, stub limits from the standard or transceiver data,
   common-mode range and ground reference, isolation if grounds differ.
3. **Timing** (`references/links.md`): synchronous links read data back in half a clock
   period; include both cable delays, both parts' timing and any buffers.
4. **Connector** (`references/connectors.md`): family by environment, contact rating from
   the maker's derating curve at ambient and loaded pin count, plating by current, keying,
   pin assignment with power apart from signals and returns next to their signals.
5. **Worksheet**: copy `templates/interfaces.toml` to `design/interfaces.toml`. Run
   `python3 <plugin>/scripts/interface_check.py design/interfaces.toml --policy design/policy.toml`
   and paste the summary.
6. **Protection** at every external pin via designing-input-protection.
7. **Test plan**: eye or edge at the far end, error counters over temperature, a margin sweep
   (raise the rate until it fails), resistance across the bus with power off, harness pull and
   vibration where it matters.

## Good and bad
Bad: "Only a clock divider change." Good: "At 25 MHz the half period is 20 ns; with the slave's
15 ns clock-to-data from its datasheet the read path is -7.9 ns: FAIL. Options: late sample,
lower rate, or a faster slave."

Bad: "Two 8 A contacts in parallel, so 4 A each." Good: "Each contact sized for 8 A from the
derating curve at 85 C with 12 loaded, unless the maker states sharing."

## Completion checklist
- [ ] Interface table with both ends agreed
- [ ] Terminations, bias, stubs and rate x length checked for the whole bus
- [ ] Synchronous links: read-path margin at the real clock
- [ ] Contacts: rating at temperature and pin count, from the maker's curve
- [ ] Every external pin protected; isolation where grounds differ
- [ ] `interface_check.py`: 0 FAIL, summary pasted, UNVERIFIED rows with owners

## Red flags
| Thought | Reality |
|---|---|
| "Every node gets a 120 ohm terminator" | Two on the bus, at the ends. Measure CANH-CANL with power off. |
| "1 Mbps over 1000 m RS-485" | Rate x length. Ask which case is real. |
| "Only a clock divider change" | The read path has half a period. Run the timing. |
| "DT series, 13 A per contact" | From the maker's curve at temperature and loaded pins, with the revision. |
| "Two contacts share 8 A" | Not reliably. Size each for the full current. |
| "Our end works, the other end is theirs" | The interface table names both and both sign it. |
| "Bias at every node for safety" | Loads the driver below 54 ohm. One node biases. |

## References (read the one you need)
- `references/buses.md` - RS-485, CAN, termination, bias, unit loads, stubs, grounds, isolation
- `references/links.md` - SPI, I2C, UART over cable, timing round trip, edges and crosstalk
- `references/connectors.md` - families, derating, plating, sealing, pinout rules
