# Installing Supercircuits for the team

There are two ways to use the skills:
- **Claude Code** (recommended for design work). Your design files, the checker scripts and
  `kicad-cli` are all in one place, and a hook loads the starter skill in every session.
- **claude.ai chat and projects**. Good for spec interviews, trade studies, part research and
  reviewing exported files.

Designs are kept in plain folders. **Git is not needed to use the skills**; it is an option for teams that already
use it.

## 1. Claude Code

### One-time setup on each machine
1. Install Claude Code and sign in (https://code.claude.com/docs).
2. Install Python 3.11 or later; the scripts use only the standard library.
3. Without git, use one of these and skip steps 4 and 5:
   - **From claude.ai**: once the plugin is turned on for your claude.ai account or by your organization
     ([Plugins on claude.ai](https://claude.com/docs/plugins/overview)), it loads by itself in Claude Code when you sign in
     with that account, cloud sessions included.
   - **From a folder**: unpack `supercircuits-<version>.tar.gz`, then in a Claude Code session run
     `/plugin marketplace add <path to the unpacked folder>` and
     `/plugin install supercircuits@latentspace-hardware`. To update, replace the folder's contents and run
     `/plugin marketplace update latentspace-hardware`.
4. With git, add it from `LatentSpace-Labs/supercircuits`. If you use a private copy instead, give git read access
   to it first, with either option:
   - **HTTPS**: install the GitHub CLI, then run `gh auth login` and `gh auth setup-git`.
     Claude Code never prompts for a password, so the credential has to be stored first. If
     you have no GitHub SSH key, also set `CLAUDE_CODE_PLUGIN_PREFER_HTTPS=1` in your shell
     profile.
   - **SSH**: a GitHub SSH key loaded in `ssh-agent`, with no passphrase prompt.
   Then, in a Claude Code session, run:
   ```
   /plugin marketplace add LatentSpace-Labs/supercircuits
   /plugin install supercircuits@latentspace-hardware
   ```
5. With git, turn on updates: run `/plugin`, open **Marketplaces**, select `latentspace-hardware`, and
   turn on auto-update. To update by hand instead, run
   `/plugin marketplace update latentspace-hardware`. A new release reaches you when the
   version in `plugin/.claude-plugin/plugin.json` changes.

### Or register it once per design folder (teams that keep designs in git)
From a shell in the design folder, run:
```
claude plugin marketplace add LatentSpace-Labs/supercircuits --scope project
```
Commit the `.claude/settings.json` this writes. Each teammate who trusts the folder then gets
the marketplace registered for them. With a private copy they still need git access (step 4). They install
the plugin with step 4's second command.

### Check that it works
Start a session in any folder and say: "I want a small board that switches a 24 V fan when a room gets
hot." The agent should reply with one question, about why you want it or what happens when it fails.
A list of questions, or a part number, means the starter skill did not load: check `/plugin`. To turn the
starter off for a project that is not hardware, turn the plugin off there: in its `.claude/settings.json`,
`"enabledPlugins": {"supercircuits@latentspace-hardware": false}`. To run the plugin's own tests:
```
cd ~/.claude/plugins/marketplaces/latentspace-hardware   # path can differ; /plugin shows it
python3 -m unittest discover -s tests
```

## 2. Setting up a design folder
One folder per board, on your computer or a shared drive. In it:
```
mkdir -p design analysis test
cp <plugin>/templates/policy.toml design/policy.toml     # pick derating_profile, ipc_class, fab
cp <plugin>/templates/ledger.toml design/ledger.toml
```
`<plugin>` is the plugin folder; `/plugin` shows its path. Edit `design/policy.toml` once for
the team. It holds the derating profile (commercial, industrial or high_rel), the review roles
and the thresholds the checkers read. Each number needs a reason in its comment. For MIL-grade
work, start from `high_rel`.

Then work in this order:
1. **Conversation.** Say what you want in your own words. The agent asks one question at a time, each with a
   recommendation, then offers two or three approaches. You pick one (brainstorming-hardware).
2. **Design approval.** It writes one file, `design.md`. Section 1 lists what you are deciding, and it says which choices were
   its own. This is the cheapest time to change direction.
3. **Plan approval.** It writes `plan.md`; you approve it and choose subagents or one session.
4. **Build.** It saves the state before the work, then goes through the plan without pausing and comes back with one report:
   open points, results, and every decision with its cost if wrong. Progress is in `design/progress.md`.
   Each finished task leaves an undo point in `revisions/steps/`.
   "Pick up the plan" resumes it. `plan_tool.py review` records what you accept or change.
5. **Hand-over.** You choose: accept it as a revision, have it reviewed first, or leave it open.
6. **Release.** "Are we ready to order?" runs `release_check.py` (releasing-for-fabrication).

### Revisions
The agent keeps them for you, and you can run the same commands:
```
python3 <plugin>/scripts/rev_tool.py save B --note "ordered 20 pcs"     # full copy in revisions/B/
python3 <plugin>/scripts/rev_tool.py list                               # what is saved, intact or edited since
python3 <plugin>/scripts/rev_tool.py diff B                             # files changed since rev B
python3 <plugin>/scripts/rev_tool.py restore B hw/board.kicad_sch       # bring one file back
```
Any folder will do: nothing has to be set up, and no repository is needed. Work in the project folder; send only `revisions/<x>` and `fab/rev-<x>` to anyone. If the project folder is a git
repository, the skills use commits, branches and tags instead, and `rev_tool.py` refuses to run.

## 3. EDA data
- **KiCad 6-10** (8 or newer for ERC and DRC). Export the netlist with
  `kicad-cli sch export netlist --format kicadsexpr -o board.net board.kicad_sch`. Then run
  `python3 <plugin>/scripts/kicad_netlist.py board.net check` and
  `python3 <plugin>/scripts/kicad_netlist.py board.net bom -o bom.csv`.
- **Board layout** (`scripts/pcb_tool.py`). It uses the Python that comes with KiCad 8 or newer and finds it in the
  usual places; set `KICAD_PYTHON` and `KICAD_CLI` if yours is elsewhere. For `route`, install Java 25 and
  [Freerouting](https://central.sonatype.com/artifact/app.freerouting/freerouting) 2.6 (GPL-3.0, a separate program,
  not part of this plugin), and set `FREEROUTING_JAR` to its `-executable.jar`, unless it is at
  `/opt/freerouting/freerouting.jar`. The tool runs it with its usage reporting turned off.
- **Schematic document** (`scripts/sch_doc.py`). Uses `kicad-cli` for the sheets and Chrome or Chromium for the PDF (`CHROME`
  overrides the search). Without a browser it writes the HTML, which any browser prints.
- **OrCAD Capture.** Export a BOM as CSV with Reference, Value and a Manufacturer Part
  Number column. Run `ledger_check.py` on it directly.
- **MPN field.** Give every bought part an `MPN` field in the library, so the BOM can be
  checked.

### Cloud environment (Claude Code on the web)
The settings are in [cloud/pcb-design/](../cloud/pcb-design/README.md): the allowed domains, the setup script
(KiCad 10, ngspice, Python analysis packages, Freerouting) and how to apply and check them. The checkers
themselves need only Python 3.11+.
- **Files**: a cloud session's disk is temporary. Keep the board in the project's shared files, or take it home as a zip
  at the end. A design that is already in git: start the session on it and push.
- **Design files never go into the plugin's folder or its repository.** `design_check.py` fails a design it finds there.

## 4. claude.ai (chat and projects)
1. Build the skill zips from a clone of the repository:
   `python3 tools/package_skills.py --out dist`. Each zip contains the skill plus copies of
   `scripts/` and `templates/`, so the code sandbox can run the checkers.
2. Upload them in claude.ai under Settings > Capabilities > Skills, with code execution turned
   on. Start with `using-supercircuits` and the skills your board needs.
3. Keep the design files (`design/`, the BOM, the netlist) in a claude.ai project, so each new
   chat starts from the files rather than from memory.
4. On a Team or Enterprise plan, an owner can sync the marketplace for everyone under
   Organization settings > Marketplaces. That reads the repository through the organization's
   GitHub connection, so individual git credentials are not needed.

## 5. Connectors worth adding (optional)
- **Parts tool** (DigiKey, Mouser, Octopart or Nexar). Gives real lifecycle and stock
  results; without one, those rows stay "unverified".
- **SPICE** (an LTspice or ngspice MCP). Used for vendor models in verifying-by-analysis.
- **KiCad MCP.** Optional; `kicad-cli` (KiCad 8 or newer) covers ERC, DRC and exports.
See `plugin/skills/using-supercircuits/references/environments.md`.

## 6. Ground rules for the team
- Numbers come from files, not chat. A value used twice goes into `design/ledger.toml`.
- Each "done" needs evidence: a checker summary, a report, or a named sign-off.
- If a check fails and the team accepts it, record a ruling with the person's name. Never just
  tick it.
- Do not edit `design/policy.toml` to make a check pass. A policy change goes through the lead.
- Report problems or ideas for a skill as issues on the repository. `CONTRIBUTING.md`
  describes how skills are changed and tested: baseline first, then with the skill.
