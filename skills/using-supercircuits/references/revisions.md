# Keeping revisions

Every design needs three things: a released state nobody edits, a way back when a task goes wrong, and proof
that what was checked is what was ordered. Plain folders give all three, and are the default. Git is an option
for teams that use it.

## Which one
- **The project is in git** (`.git` in the project folder, or its files tracked by a repository above it): use git.
- **They already keep revisions another way** (PLM, SVN, their own dated folders): follow it, add nothing beside it,
  and record in the release note how the revision is identified.
- **Anything else**: `rev_tool.py`. Do not ask about it, run `git init`, or mention git. Start using git only when
  the person asks for it.

A skill that says **save a step**, **save a revision** or **the saved revision** means this:

| Action | Folders (default): `python3 <plugin>/scripts/rev_tool.py` | Project in git |
|---|---|---|
| Before new work | `list`; if the project differs from the last revision, `save before-<topic>` | new branch |
| Save a step | `save T4 --step --note "size buck28 MOSFETs"` | commit, one per task |
| What changed | `diff B` | `git diff`, `git status` |
| Go back | `restore T3`, or `restore T3 hw/board.kicad_sch` for one file | `git restore`, `git revert` |
| Save a revision | `save B --note "..."` | commit and tag |
| Name it in a report, review or document | `B` | the tag |

## How the folder looks
```
Tank gauge/                     the project: always work here
  design/  hw/  analysis/  test/
  revisions/
    A/                          full copy, opens in KiCad like the project; nobody edits it
    before-new-sensor/
    steps/0001-T1/ ...          undo points while a plan runs
  fab/rev-A/                    what went to the fab, exported from revisions/A
```
- **The project folder holds unfinished work. Only `revisions/<x>` and `fab/rev-<x>` go to anyone.**
- A revision name is used once. After it went out, the next change is the next name. `--replace` is for one that has
  not left the building; the earlier copy stays as `<x>.old1`.
- `_revision.txt` in each copy has the date, the note and a checksum per file; `list` finds a copy that was edited.
- `restore` saves the present state first, and never rolls back the plan's log.
- One person or agent works in a project folder at a time. On a shared drive, KiCad's `~*.lck` files show who has
  a board open. Files cannot be merged, in git either: agree who edits which sheet.
- Never delete a revision or steps yourself. When steps take up space, say how much and let them choose.

## Where the files survive
| Where you run | Do |
|---|---|
| Their computer | nothing more; their backup covers the folder |
| Cloud session | its disk is temporary. Write the project to the shared project folder if there is one, or push if it is in git; otherwise give them the project folder as a zip whenever you hand something over |
| claude.ai chat | give the project folder back as a zip, `revisions/` included, and ask for it at the start of the next chat |
