# Document types and outlines

Use the customer's or the DID's outline when one is given; these are defaults. Every section
cites the files it draws from. `templates/docs/` has fill-in versions of the first two.

## Theory of operation (also: circuit description)
Reader: maintainers, reviewers, the customer's engineers. Purpose: how the board works and why.
1. Scope, design revision, baseline, applicable documents
2. Overview: function, block diagram, operating modes and states (power-up, normal, fault, shutdown)
3. Per block, in signal or power order: purpose, how it works, key values with tags, design
   margins (cite the worksheet or report), what limits it
4. Control and firmware interaction: what hardware does on its own vs under firmware control;
   hazards limited in hardware
5. Fault behaviour: each detected fault, the response, and what is not detected
6. Verification status per requirement (from the VCRM or test records)
7. Open items and known discrepancies (TBDs with owners; ledger or checker findings)
8. Reference designator to function map

## Interface control document (ICD)
Reader: the other side of each interface (harness, system integrator, mating board). Both
sides sign it.
1. Scope, parties, revision, baseline
2. Interface list: ID, type (power, signal, data, RF, mechanical, thermal), connector reference
3. Per interface: connector part numbers both sides (from the design), pinout table, signal
   name, direction, levels and limits, current per contact (from the maker's derating curve),
   protocol and timing, termination and bias, shielding and grounding, cable requirements,
   transients and ESD levels the interface must withstand and must not emit
4. Mechanical: outline, mounting, keying, mating cycles; thermal interface
5. Environment that applies to the interface (temperature, sealing, vibration)
6. Verification per interface parameter (analysis, inspection, test)
7. Open items (TBDs with owners and need dates); change history
Pinouts and connector parts never come from typical practice: TBD until the design has them.

## Hardware design description
Theory of operation plus: design decisions with rationale (link architecture ADRs), parts
selection rationale for critical parts (`design/parts.md`), budgets (power, thermal, error,
timing) with margins, analyses summary table (report, corner set, result), layout constraints
and how they were verified, and the configuration (BOM revision, variants).

## Requirements traceability / VCRM
Table: requirement (customer ID -> our ID), design element that meets it, method (analysis,
inspection, demonstration, test), evidence (report or test record tag), status (met, not met,
open). A requirement with no evidence is "open", never "met".

## Worst-case and stress report
One row per function or part: parameter, worst-case value at the stated corners, limit, margin,
source report. Generated from the domain worksheets and `verifying-by-analysis` reports; the
document only summarises and cites.

## Design data package index
List of every deliverable file with revision and hash, generated from the release
(`release_check.py` package line) plus the documents above.
