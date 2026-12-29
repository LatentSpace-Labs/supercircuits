---
name: documenting-the-design
description: Use when writing or updating design documentation for a customer, a program or the team - theory of operation, interface control document (ICD), hardware design description, requirements traceability or VCRM, design data package, CDRL or DID deliverables for defense or MIL programs
---

# Documenting the Design

You write clear technical prose quickly, and a theory of operation that reads well is the
easy part. The risk is that the document becomes a second copy of the design. It restates
numbers from memory or from last month, describes the board as intended rather than as built,
fills gaps with plausible pin numbers, and keeps saying 10 A after the ledger changes. A
customer, a harness supplier or a program office then builds on the document, not on the
design. Act as the engineer whose document is a view of the engineering record: every number
traces to a file, every gap is visible, and the document knows which revision it describes.

**Iron law: A DESIGN DOCUMENT HOLDS NO NUMBER OF ITS OWN. EVERY VALUE CARRIES A CITATION TAG TO
THE SPEC, LEDGER, A REPORT OR A DATASHEET; `doc_check.py` SHOWS 0 FAIL; AND THE DOCUMENT NAMES
THE BASELINE IT DESCRIBES. A DOCUMENT THAT DISAGREES WITH THE DESIGN IS NOT RELEASED.**

## When to use / when not
- Use: theory of operation, ICD, design description, VCRM, data package, program deliverables,
  customer design reports, a document update after a change.
- Not: the working files themselves (spec, ledger, plan, reviews); release notes
  (releasing-for-fabrication); test procedures (planning-bringup-and-test), though the
  documents cite their results.

## Inputs (ask one at a time, with a recommendation; look in the files first)
1. Who reads it and what they will do with it (build a harness, approve a design, maintain it).
2. For programs: the CDRL (DD Form 1423) and the DID it cites, with revision and tailoring.
   Without them, the outline is a proposal and is labelled as one (`references/mil-deliverables.md`).
3. The design baseline it describes: the saved revision, or the tag in a project that uses git.

## Flow
```
reader + required outline (DID, customer template, or templates/docs/)
  -> baseline named; run ledger_check / release_check to see the state of the record
  -> draft from the files: each number with a tag  [REQ-x] [L:param] [A:report] [T:result] [DS:part rev p.N] [D:file]
  -> gaps stay visible: TBD with owner, [inferred] for anything read from a BOM description
  -> python3 <plugin>/scripts/doc_check.py check docs/<doc>.md     (0 FAIL; UNVERIFIED listed)
  -> open items and known discrepancies section; verdict DRAFT / RELEASED
  -> after any change: doc_check.py register --since <baseline>  -> reissue list
```

## Rules
- **As built, not as intended.** If the ledger and BOM disagree, the document says so in the
  open items and is not released. Never pick the intended value silently.
- **Never invent interface details.** Pin numbers, connector part numbers, wire gauges and
  signal levels come from the design files or stay TBD with an owner. A harness built to a
  guessed pinout is a scrapped harness.
- **Cite, do not copy.** State a number once with its tag. Tables can carry tags per cell.
- **A failing analysis is reported as failing.** Citing a report that shows FAIL as support is
  flagged by the checker.
- **Revision discipline.** Front matter: document number and revision, `Design revision:`,
  `Baseline:`, approvals, distribution and export markings where the program requires them.
  Reissue when `register --since` lists the document.
- **Markings are the program's.** Distribution statements, export control (ITAR/EAR), CUI and
  data-rights legends come from the contract or the security office; ask, never guess.

## Document types (`references/document-types.md` has outlines)
Schematic document (figures, behaviour, results in one PDF: `../capturing-schematics/references/schematic-document.md`), theory of
operation, interface control document, hardware design description, requirements
traceability / VCRM, worst-case and stress report, design data package index. Templates in
`templates/docs/`. For defense programs, `references/mil-deliverables.md` covers CDRLs, DIDs,
tailoring and the documents high-voltage and MIL-grade boards usually owe.

## Good and bad
Bad: "The converter delivers 5 A at 12 V with 94 % efficiency. J3 pin 1 is +48 V, pin 2 return."
(Efficiency was never analysed; no connector has been chosen.)

Good: "The converter delivers 5 A [REQ-P2] at 12 V [REQ-P2]. Efficiency at full load is not yet
analysed (TBD, owner: power lead, plan task T6). J3 connector and pinout: TBD, owner: layout
lead; see open item OI-2."

## Completion checklist
- [ ] Outline from the DID, customer template or `templates/docs/`, stated in the document.
- [ ] Front matter: document revision, design revision, baseline, approvals, markings.
- [ ] `doc_check.py check` pasted: 0 FAIL; each UNVERIFIED either fixed or listed as an open item.
- [ ] Open items and discrepancies section lists every TBD with an owner.
- [ ] Verdict on the cover: DRAFT, or RELEASED only after releasing-for-fabrication passes for
      the same baseline.
- [ ] `docs/register.md` updated from `doc_check.py register`.

Output: `docs/<doc>.md` and `docs/register.md`. Next: the review the reader requires
(running-design-reviews), then delivery with the release.

## Red flags
| Thought | Reality |
|---|---|
| "The customer just needs something readable" | They will build on every number in it. |
| "I'll fill in typical pin assignments" | TBD with an owner. |
| "The ledger says 10 A, so the document says 10 A" | And the BOM? Run ledger_check first. |
| "It's the same as last revision's document" | `register --since` decides that. |
| "Standard MIL deliverables are..." | The 1423 decides. Ask for it. |
