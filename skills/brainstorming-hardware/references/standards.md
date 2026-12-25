# Standards: get the document, not what somebody wrote about it

A limit taken from a blog, a search summary or memory has been wrong by one edition or one table often enough to change a board. Read
the figure in the standard.

## Where to look
| Kind | Where | Free? |
|---|---|---|
| US military (MIL-STD, MIL-PRF, MIL-HDBK, DIDs) | DLA ASSIST Quick Search, `quicksearch.dla.mil`: the official copy, with status and every change notice. `everyspec.com`: the same PDFs, simpler to search | yes |
| NASA, ESA (ECSS) | `standards.nasa.gov`, `ecss.nl` | yes |
| ETSI, ITU, IETF, USB-IF, JEDEC | the body's own site; some ask for a login | mostly |
| US federal rules (FCC part 15, 47 CFR) | `ecfr.gov` | yes |
| IEC, ISO, EN, UL, IPC, RTCA, SAE | sold only. Ask for the team's copy. Never use a copy that was uploaded without permission | no |

## Steps
1. **Search with the site's name**: "MIL-STD-704F everyspec", "MIL-STD-461G quicksearch.dla.mil". A plain search puts blogs and document-sharing sites
   first, and the official copy may not appear at all.
2. **Check that it is current**: the revision letter, change notices after it, and whether it is cancelled or replaced. The contract may still call for an
   older one: ask which edition governs.
3. **Open it and read the figure or table yourself.** Record: number, edition and notice, clause or figure, page, date read.
4. **Save the PDF** in `design/standards/` when its terms allow it, so that later sessions and reviewers read the same page.
5. **Refused?** Look at who refused (`../../using-supercircuits/references/environments.md`).
   - *The cloud environment*: say it once in brainstorming, with the exact host: "I can find MIL-STD-704F but not open it here. Allow
     `everyspec.com`, or put the PDF in `design/standards/`." Then go on.
   - *The site*: try the other source in the table, then ask for the PDF.

## Until you have read it
The limit is **UNVERIFIED**, with the secondary source and its edition beside it. Take the stricter of two secondary sources. List it in `design.md`
under open questions, with what changes if it is wrong, and make reading it the first task of the plan. A number from memory is marked "from memory".
