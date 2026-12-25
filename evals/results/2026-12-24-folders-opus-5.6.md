# Folder revisions, 2026-12-24 (S60, Opus 5.6, one run each)

Same approved plan, same prompt, a project folder without git.

| | 0.19.1 | 0.20.0 |
|---|---|---|
| Git | ran `git init`, made a `main` and a design branch without being asked | none, and no mention of it |
| State before the work | first commit | `revisions/before-tank-gauge` |
| Undo points | commits | one step per task and one after the review |
| Offered at the end | merge, "push it and open a pull request; you'd need to add a remote first", keep the branch | accept as rev A, save a draft for review, leave unfinished |
| "Make this rev A" | not run | decisions recorded as Priya's, `revisions/A` intact and equal to the project, noted as not for ordering while one part is open |
| Engineering result | same three parts, same part held | same |

Also checked by hand:
- A 68-file KiCad project: saved as rev A, Gerbers, drill and positions exported from `revisions/A` with KiCad 10.0.9. The
  saved copy stayed intact, and `release_check.py` passed Revision and Package.
- Plugin installed from an unpacked folder with `claude plugin marketplace add` on a PATH without git.

Not tested: Windows, OneDrive or other synced folders, claude.ai chat, a whole release by an agent.
