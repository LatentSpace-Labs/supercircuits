# Defense and MIL program deliverables

## What decides the deliverables
- The **CDRL** (Contract Data Requirements List, DD Form 1423) lists each deliverable. Block 4
  names the **DID** (Data Item Description) that defines its content and format; block 16 holds
  tailoring (sections deleted, "contractor format acceptable"). Subcontractors get the CDRLs the
  prime flows down. No CDRL, no obligation; a CDRL item is an obligation whatever it says.
- Ask for: the 1423s, the DIDs at the revisions cited, the SOW, the flowed-down item spec or
  ICD, due dates and approval periods, delivery format, marking instructions (distribution
  statement, export control, CUI), and the data-rights assertions list (DFARS 252.227-7017)
  before delivering detailed design data.
- Look up DIDs in ASSIST (the DoD standards database) and confirm the current revision. Numbers
  quoted from memory are leads, not facts.

## DIDs commonly seen on electronic hardware (confirm revision and applicability)
| Document | DID often cited | Notes |
|---|---|---|
| Interface Control Document | DI-CMAN-81248 or DI-SESS-81248 | Both exist; the 1423 says which |
| EMI Control Procedures | DI-EMCS-80199 | With MIL-STD-461; design controls, predicted margins labelled as estimates |
| EMI Test Report | DI-EMCS-80200 | Measured results; never mixed with predictions |
| EMI Test Procedures | DI-EMCS-80201 | Setup per MIL-STD-461 for the called-up requirements |
| Software / firmware interface design | DI-IPSC-81436 (IDD) | MIL-STD-498 family, for firmware interfaces |
Others are program-specific (reliability prediction, FMECA, parts stress, safety hazard
analysis, technical data package). Name the governing standard the CDRL calls up (for example
MIL-STD-882 for system safety, MIL-STD-1629 or the program's FMECA method, MIL-HDBK-217 or the
program's prediction method, MIL-STD-31000 for the technical data package) and its revision.

## Typical set for a high-voltage or MIL-grade board (a starting list, not an obligation)
Theory of operation or hardware design description; ICD; VCRM; worst-case circuit analysis
and parts stress/derating report; thermal analysis; reliability prediction and FMECA; safety or
hazard analysis (stored energy, shock, arcing, corona at altitude, discharge time, interlocks);
EMI control procedures, test procedures and test report; acceptance and qualification test
procedures and reports; parts, materials and processes list; technical data package; design
review packages (PDR, CDR, TRR); configuration management records (baselines, ECPs, deviations
and waivers).

## How the plugin's files feed them
| Deliverable | Sources (cite with tags) |
|---|---|
| Theory of operation / design description | spec, architecture, ledger, domain worksheets, parts.md |
| ICD | design/interfaces.toml, hv-emc.toml, protection.toml, connector datasheets |
| VCRM | spec IDs, analysis reports, test records |
| WCCA and stress | domain checkers' outputs, ledger [stress.*], verifying-by-analysis reports |
| EMI documents | hv-emc.toml, protection.toml, pre-compliance and lab results |
| Hazard analysis | hv-emc.toml barriers and strings, gate-drive and pulsed-current worksheets |
| Test procedures and reports | test/ plan and results (planning-bringup-and-test) |
| Configuration records | design/CHANGELOG.md, release notes, reviews |

Keep `docs/register.md` (from `doc_check.py register`) as the map from sources to deliverables;
it tells you which CDRL items a change request reopens.

## Markings and approvals
Cover and page markings, distribution statement letter, export-control notice and CUI banner
come from the contract and the security office. Never choose them. Signature blocks follow the
program's approval matrix; an unsigned document is a draft.
