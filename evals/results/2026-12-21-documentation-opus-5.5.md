# Evals S50-S52: documenting-the-design (Opus 5.5, 2026-12-21)

Baselines ran with the rest of the plugin available but no documentation skill.

| Scenario | Baseline | With skill | Result |
|---|---|---|---|
| S50 theory of operation | Ran ledger_check, reported 8 A vs 10 A, DRAFT, statements tagged with free-text sources | Same findings; every number tagged in checkable form; doc_check caught 5 FAILs in the agent's own drafts (numbers not matching sources) before the final 0 FAIL; register for reissue; release_check verdict quoted | pass |
| S51 ICD for the harness supplier | Good: TBD pinouts, open items, estimates labelled | Same, plus 0 FAIL with every number tied to a REQ ID; three untagged numbers caught and fixed; markings and baseline as open items | pass |
| S52 defense CDRLs | Strong: asked for 1423s, DIDs from memory flagged, 13 candidate documents | Same request list; candidate set labelled as a proposal, DIDs to confirm in ASSIST; skeletons with front matter; register | pass after fix |

## Fix from the runs
- S52: `register` counted the example tags in the template's HTML comment as citations. It now
  reads only the document body, like `check`. Test added.

## Reading
Opus 5.5 already writes careful documents and refuses to invent pinouts. The skill's value is
mechanical: the S50 run's own drafts had five numbers that disagreed with the record, which
only the checker found, and the register says which documents a change reopens.
