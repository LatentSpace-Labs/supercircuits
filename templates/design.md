# <Board name>: <what it does, in one line of numbers>

Status: draft, revision A, not yet approved | approved by <name> on <date>
Tier: <T1 | T2 | T3> (<reason>)

**How to read the numbers.** *Estimate* is a hand calculation or an assumption: nothing has been simulated or
measured yet. *UNVERIFIED* is a value taken from memory or a secondary source. IDs such as REQ-O1 are what the plan, the analyses
and the tests refer to.

## 1. What you are deciding
<!-- For the person who approves. Only the points that change cost, risk or what the board can do: two to six. -->
You are approving the approach (section 4), the limits (section 3) and the agent's calls (section 10). These points deserve your
attention:

| # | Decision | Recommended | Why | If you choose the other way |
|---|---|---|---|---|

**What is still unknown:** <what could still change the design, and which first task settles it>

## 2. Why this board
<What people do today, what goes wrong, what changes when this works. In their words where possible.>

- **Goals:**
- **Non-goals** (decided, not forgotten):
- **Anti-goals** (a failure even if the board works):
- **What gives first when goals conflict:**

## 3. Requirements
<!-- One table per group: input power, output, protection and safety, control and monitoring, environment and EMC, build.
     Verify: A analysis, S simulation, T test, I inspection.
     Status: given by <name> | file or standard | proposed | changed from <x> | added. -->
### <Group>
| ID | Requirement and condition | Limit | Estimate today | Why this number, and what changing it does | Verify | Status |
|---|---|---|---|---|---|---|

### Load, policy and scope
- **Load:** <what it is, its range, how it fails>
- **Derating and build class:** `policy.toml`, <profile> because <reason>; IPC class <2 | 3>.
- **Priorities and fallback rules:** <what wins between size, cost, risk and schedule; agreed fallbacks, with who agreed>
- **Who owns what:** <electrical, mechanical, firmware, test, compliance, supply: only those that exist>
- **Out of scope:**

## 4. Approaches compared
<!-- One column per approach, one row per requirement that separates them. Every cell has a number or a fact, and its basis:
     calculated, datasheet or page, or estimate. Write **fails** where a limit is missed. -->
| | A. <approach> | B. <approach> | C. <approach> |
|---|---|---|---|
| How it works | | | |
| REQ-<x>: <limit> | | | |
| Cost, size and lead time | | | |
| Main risk | | | |
| Rules out later | | | |

Picked: <approach>, by <name> on <date>, because <their reason>.

## 5. How it behaves
<Block diagram. Then normal use from power-up to power-down as the user meets it, and loss of power.>

| State | How it is entered | What the outputs do | What the user sees | How it is left |
|---|---|---|---|---|

| Setting | Range and step | Set by (person, firmware, a fixed part) | At power-up |
|---|---|---|---|

| Fault | What the board does | What the user sees |
|---|---|---|

## 6. How each block works
### Power tree
| Rail | From | Voltage | Load | When another rail is missing |
|---|---|---|---|---|

### Block by block
<!-- **1. Name (from node to node).** What it does and how, starting values, its worst case, what it relies on from its
     neighbours, and why this circuit rather than the usual alternative. -->

### Start-up and shut-down
| Step | What happens | Time |
|---|---|---|

## 7. Budgets and stress
<!-- One budget per limit that several terms share. The terms add up to the total, and the margin to the limit is stated. -->

### Stress against the derating policy
| Part | Worst stress, and when | Allowed fraction | Rating needed | Planned |
|---|---|---|---|---|

## 8. Interfaces, insulation and mechanics
### Connectors
| Ref | Pins | Other end | When a wire opens or is wrong |
|---|---|---|---|

### Insulation and spacing
| From | To | Working voltage | Protected by |
|---|---|---|---|

### Zones and mechanics

## 9. Risks, assumptions and open questions
| # | Risk | Cheapest way to retire it |
|---|---|---|

| Assumption | Replaced by |
|---|---|

| # | Open question | Recommendation and why | Owner | Blocks |
|---|---|---|---|---|

## 10. Decisions
| # | Decision | Decided by (name and date, or "agent's call") | Why | If wrong |
|---|---|---|---|---|

### Engineering areas
<!-- Say yes or no for each. A yes needs its worksheet before the release, a no needs a reason somebody can disagree with.
     Keep the names: design_check.py and release_check.py read them. -->
| Area | Applies | Worksheet, or why not |
|---|---|---|
| Converters | <yes or no> | `design/converters/<rail>.toml` |
| Gate drive and pulsed current | <yes or no> | `design/drives/<stage>.toml` |
| High voltage and EMC | <yes or no> | `design/hv-emc.toml` |
| Input protection | <yes or no> | `design/protection.toml` |
| Analog measurement | <yes or no> | `design/analog/<channel>.toml` |
| Processor support | <yes or no> | `design/mcu.toml` |
| Interfaces | <yes or no> | `design/interfaces.toml` |
| Power distribution | <yes or no> | `design/pdn/<rail>.toml` |
| Operation and firmware | <yes or no> | `design/operation.toml` |
| Enclosure | <yes or no> | `design/enclosure.toml` |
| Heat | <yes or no> | `design/thermal.toml` |

**Decisions ahead:** <choices already in sight, each with a recommendation>
**Test fixture:** <yes | no | later> (<name or "agent's proposal">, <date>): <reason, with the number of boards>
**Left to the builder:** <what the detailed work may decide freely>

## 11. Revision history
| Rev | Date | Change |
|---|---|---|
