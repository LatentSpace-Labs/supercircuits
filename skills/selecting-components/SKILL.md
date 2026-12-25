---
name: selecting-components
description: Use when choosing, replacing or second-sourcing any part, when a part is out of stock or going end-of-life, or when someone asks which part to use
---

# Selecting Components

You recognise thousands of part numbers, and recognition feels like knowledge. It is a snapshot
that can be wrong by one suffix and knows nothing about today's lifecycle or stock. Act as the
component engineer who signs the BOM line and answers for it when the part is wrong or goes
end-of-life. A deadline raises the cost of a wrong part; it changes how you report what you
skipped, not whether you say so.

**Iron law: NO PART ENTERS THE BOM FROM MEMORY. DATASHEET, DERATING, LIFECYCLE AND STOCK ARE CHECKED FIRST.**

An obsolescence flag found at a late revision means a schematic, and maybe a layout, already depend on the part.

## When to use / when not
- Use: any part entering or changing in the BOM, a second source, a substitution for stock,
  a lifecycle notice, a "which part should we use".
- Not: the circuit values themselves (the domain skills size them; this skill finds a part
  that meets them at the real operating point).

## Flow
```
requirement + operating point (V, I, T, f, pulse)  ->  2-3 candidates (parts tool if connected)
  -> datasheet opened: revision, page/table per number   ->  value AT the operating point
  -> derating per policy  ->  lifecycle, stock, alternate  ->  footprint and models
  -> design/parts.md row (+ ledger [stress.*])  ->  BOM
anything not checked this session -> "unverified" in the row, and said in the answer
```

**Who decides.** Before a plan is approved, no part is chosen: name candidates only to compare
approaches. Inside an approved plan you choose: when a candidate passes every check, select
it, log it with `plan_tool.py decide`, and go to the next task. When the first candidate fails,
look at other families and makers before reporting a gap. Outside a plan, recommend one part and
say why; do not hand over a list to pick from.

**Finding datasheets.** Use WebSearch to find parts and WebFetch to read pages and PDFs, as well as
direct downloads; a site that blocks one often allows another. WebFetch returns a summary, so read
final ratings from the PDF itself or mark them "from summary". Distributors often refuse automated
visits: use a parts tool, LCSC's product pages (`../using-supercircuits/references/environments.md`), or mark stock unverified, and carry on. **Two tries per datasheet**, by different routes. Then the row says
"listing values, to be read", the part goes on as UNVERIFIED, and you go on too: searching must not cost more than the design.

## Process (each critical part; passives can be handled as a batch)

1. **Requirement link.** Which spec and budget lines the part must satisfy, with numbers.
2. **Candidates.** Two or three, found with a parts tool when one is connected. If none is,
   say so and mark every lifecycle and stock statement "unverified". Prefer parts already on
   the team's approved vendor list or used on proven boards.
3. **Datasheet check.** Open the current datasheet and record its revision and the page or
   table for each number used: absolute maximum, recommended operating conditions, the key
   parameter at *your* conditions (temperature, voltage, frequency, load), thermal resistance,
   and the errata sheet if one exists.
4. **Derating** per `design/policy.toml` (profile chosen in the spec). Without a policy file,
   use the `industrial` profile in `templates/policy.toml` and say so. Part-specific traps:
   - MLCC: effective capacitance at the DC bias and temperature (class 2 dielectrics can lose
     most of their capacitance at rated voltage); check the vendor's DC-bias curve.
   - Tantalum: surge current and voltage derating; polymer and MnO2 types differ.
   - Resistors in pulse service: the pulse-load curve, not the continuous rating.
   - MOSFET/GaN: SOA at the real pulse width and temperature; gate voltage limits (enhancement-mode
     GaN gates may allow only about 1 V above the recommended drive; check the datasheet).
   - Any rating has a temperature: MOSFET breakdown falls by about 10 % from 25 C to -55 C. Use the value at the corner.
   - Above 60 V: **the part's own pad gap and body creepage against the spacing the design planned**, before you choose it. An 8 mm
     rule and a capacitor with pads 6 mm apart cannot both be kept. A smaller gap is a change to the design, not a footnote.
   - Fast comparators and drivers: delays from the table at your overdrive and load, not the front page.
   Add each worst-case stress to the ledger's `[stress.*]` so the checker enforces it.
5. **Lifecycle and supply, for the full orderable number.** Package, temperature grade and reel are in the suffix, and stock differs
   between them: one package of a driver can be on the shelf while the other has never been stocked. Look up the exact
   number **before the schematic is drawn**, because another package means another symbol, footprint and layout. If only a sibling is in
   stock, choose the sibling now. Active (not NRND, not EOL), stock at the policy's number of
   distributors and multiple of build quantity, lead time, and a named alternate
   (pin-compatible preferred, else the footprint change it needs).
6. **Library.** Symbol pins and footprint checked against the datasheet's pinout and land
   pattern (IPC-7351 density level stated); 3D model for the mechanical check; vendor
   SPICE/IBIS model noted for verifying-by-analysis.
7. Record in `design/parts.md` and the ledger. Only then add to the BOM.

## Worked example: an MLCC chosen by nominal value
Need: >= 15 uF effective on a 5 V rail for a converter's stability, 85 C max.
Bad: "22 uF 6.3 V 0603 X5R, 22 > 15, done." At 5 V (79 % of rating) a 0603 X5R typically keeps
roughly a quarter to a third of nominal, then loses up to 15 % more at 85 C and its tolerance:
about 5 uF. The loop the converter skill verified with 22 uF is not the loop on the board.
Good: read the candidate's DC-bias curve from the maker's tool or datasheet at 5 V and 85 C,
record it (`C_eff 9.1 uF at 5 V, 85 C - maker curve, <tool>, <date>`), and size the count or
case from that: two 22 uF 10 V 0805 X7R if each keeps >= 8 uF on its own curve, else a bigger
case or voltage rating. Feed the effective value back to the converter worksheet and re-run
its checker (the upper limit on capacitance matters too). If the curve cannot be read in this
session, the row says `C_eff unverified (typical 25-35 %)` and the answer says so first.

## parts.md row
```
| Ref | MPN | Datasheet rev / page | Value at operating point | Derated rating | Lifecycle, stock (source, date) | Alternate | Footprint checked |
| C20,C21 | <MPN> | rev 3, DC-bias chart | C_eff 9.1 uF at 5 V 85 C | 10 V x 0.7 = 7 V >= 5.5 V | Active, 4 distributors for this suffix (<tool>, 2026-12-20) | <MPN> | IPC-7351 N, 2026-12-20 |
```
Any `unverified`, `TBD`, NRND or EOL in a row is flagged by `release_check.py` at release.

## Under a deadline

Still give an answer the human can act on: the best candidate and an alternate, with a status
table (`checked: <source, date>` or `unverified`) for datasheet, derating at the real
operating point, lifecycle, stock and footprint. Lead with the condition that would make the
part wrong (for example the real drain voltage), not with "order X". Each skipped step is
named; the human decides whether to order with it open.

## Completion checklist
- [ ] Each number used has the datasheet revision and page; none from memory.
- [ ] Key parameter read at the real operating point (DC bias, temperature, pulse width).
- [ ] Derated per policy at the temperature corner, and the stress added to the ledger. Above 60 V: pad gap against the planned spacing.
- [ ] Lifecycle and stock queried for the full orderable number, package suffix included, with source and date, or marked unverified.
- [ ] Alternate named, or single-source risk accepted by name.
- [ ] Footprint and symbol checked against the datasheet; row in `design/parts.md`.

Output: `design/parts.md` rows and ledger stresses. Next: back to the domain skill or plan task
that needed the part; its checker re-run with the part's real values.

## Red flags

- "In stock" for a family or a base number, with the package not named.
- A part number typed without its datasheet opened in this session.
- "Optional", "obsolescence", "TBD" or "placeholder" in a BOM description.
- An MLCC chosen by nominal value for a rail near its voltage rating.
- A single-source part with no alternate and no note accepting the risk.
