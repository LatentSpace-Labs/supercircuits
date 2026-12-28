"""release_check.py - run the release gate now, on the files as they are, and report each line.

    python3 release_check.py --root . --rev B [--package fab/revB] [--policy design/policy.toml] [--json]

Every gate line is re-run or re-read from the project; nothing is taken from an earlier report.
With --checks-only it runs just the Ledger, Worksheets, Schematic, Electrical rules and Board lines that the project has: the starting check before a plan is
run, and a quick "does everything still pass". Exit 0 then also covers a new board with nothing to check.
  Revision   the design is a saved revision and nothing changed since: revisions/<rev> (rev_tool.py), or in a
             project that uses git, a clean tree with a tag. Not saved or not tagged UNVERIFIED, changed FAIL
  Approval   design/design.md says who approved it and when; a draft, an approach the agent picked, or a limit, decision, area or
             policy value that changed since the approval, FAIL; no fingerprint (design_check.py --approve) or no design.md UNVERIFIED
  Ledger     ledger_check.py on bom.csv (or --bom) + design/ledger.toml: errors FAIL, warnings UNVERIFIED, reports older than their inputs STALE
  Worksheets every domain worksheet under design/ re-run through its checker; a table that no checker reads is UNVERIFIED
  Areas      the table of engineering areas in design/design.md: a yes without its worksheet FAIL, a no with its reason NOT APPLICABLE
  Schematic  sch_tool.py check: the exported netlist against design/connections.toml
  Electrical rules   KiCad's rule check (ERC) of the schematic, run now: errors FAIL. No KiCad or no .kicad_sch here: UNVERIFIED
  Board      pcb_tool.py check on design/board.toml: rule check, netlist, constraints, silkscreen. No KiCad here: UNVERIFIED
  Plan       design/plan.md tasks all done or ruled; ruling open items FAIL until closed. Only the task that says
             "Gate: release" may be open: it is the release itself
  Requirements   every requirement ID is in the Spec line of a task; those that are in none UNVERIFIED
  Decisions  choices the agent logged in progress.md; UNVERIFIED until a named person reviews them
  Reviews    design/reviews/*.md: a Blocker or Major finding FAILs unless its Status is exactly one of closed, fixed, resolved,
             waived, accepted, done (a date may follow; "by <name>" after waived and accepted). A sign-off that says rejected or
             not approved FAILs until the same person signs again, further down; no sign-off row UNVERIFIED
  Review level   who has looked, for the release note: author, AI, engineer or measurement. Not a verdict
  Changes    design/CHANGELOG.md has an entry for this revision
  Parts      design/parts.md exists; rows marked unverified/TBD/NRND/EOL are UNVERIFIED
  Package    --package folder, read by package_check.py: files that are empty or cut off, and layers, outline, holes, parts and
             placement that differ from the board or the parts list, FAIL
  Test       test/test-plan.md names every requirement ID of design/design.md; those it does not name UNVERIFIED
  Fixture    optional. design/design.md says yes, no or later: yes without design/fixture.toml UNVERIFIED, later is a reminder only
A missing item is UNVERIFIED, never PASS. The tool never releases: the human decides on each
exception, by name, in the exceptions table of design/release-<rev>.md. Every open line has a code, made from everything behind the
line. A row of that table with the line's name, its code, the risk, a person and a date turns the line into WAIVED. When anything
behind the line changes, so does the code, and the exception no longer fits.
Exit codes: 0 nothing open (WAIVED lines stay in sight), 1 any FAIL, 2 bad input, 3 only UNVERIFIED or STALE.
Python 3.11+, standard library only.
"""
import argparse
import hashlib
import json
import re
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import design_check as dc  # noqa: E402
import package_check  # noqa: E402
import pcb_tool  # noqa: E402
import plan_tool  # noqa: E402
import rev_tool  # noqa: E402
from worksheet import BAD_INPUT, Sheet, count, exit_code, accept, named_person, signed, tally  # noqa: E402

# (glob under design/, checker script, label)
WORKSHEETS = [
    ('converters/*.toml', 'converter_check.py', 'converter'),
    ('drives/*.toml', 'gate_drive_check.py', 'gate drive'),
    ('hv-emc.toml', 'hv_emc_check.py', 'HV/EMC'),
    ('protection.toml', 'protection_check.py', 'protection'),
    ('analog/*.toml', 'analog_check.py', 'analog'),
    ('mcu.toml', 'mcu_check.py', 'MCU support'),
    ('interfaces.toml', 'interface_check.py', 'interfaces'),
    ('pdn/*.toml', 'pdn_check.py', 'PDN'),
    ('operation.toml', 'operation_check.py', 'operation'),
    ('enclosure.toml', 'enclosure_check.py', 'enclosure'),
    ('thermal.toml', 'thermal_check.py', 'thermal'),
    ('fixture.toml', 'fixture_check.py', 'test fixture access'),
]
RISK_WORDS = re.compile(r'\b(unverified|tbd|placeholder|nrnd|eol|obsolete|last.time.buy)\b', re.I)
OTHER_TABLES = {'ledger.toml', 'policy.toml', 'connections.toml', 'board.toml', 'placement.toml'}     # read by the other tools
LESSER = re.compile(r'\W*(minor|question|note|info|observation)\b', re.I)                              # any other severity holds a release
OPEN = ('FAIL', 'UNVERIFIED', 'STALE')
DATE = r'\d{4}-\d{2}-\d{2}'
CLOSED = re.compile(rf'(closed|fixed|resolved|done|(waived|accepted)( by [\w .\'-]+?)?),?( (on )?{DATE})?', re.I)
SIGNED = re.compile(r'(approved?|accept(ed)?|released|pass(ed)?)', re.I)
REFUSED = re.compile(r'\b(not|never)\b.*\b(approv|accept|pass|releas)|\breject|\bdisapprov|\brefus|\bdeclin|\bdenied\b|^\W*(no|no.go|fail(ed)?)\W*$', re.I)
NO_KICAD = re.compile(r'kicad-cli not found|no Python with the module pcbnew|needs 8 or newer')


def run(cmd, cwd):
    p = subprocess.run([sys.executable, *cmd], cwd=cwd, capture_output=True, text=True)
    return p.returncode, p.stdout + p.stderr


def code_of(r):
    """Six characters for what an open line stands for: its text, and the output of the check behind it."""
    return hashlib.sha256('\n'.join(str(r.get(k)) for k in ('row', 'value', 'limit', 'status', 'note', 'detail')).encode()).hexdigest()[:6]


def last_line(text, word):
    lines = [ln for ln in text.splitlines() if word in ln]
    return lines[-1].strip() if lines else text.strip().splitlines()[-1:] and text.strip().splitlines()[-1]


def gate_revision(root, rev, s):
    if not rev_tool.uses_git(root):
        ok, name, note = rev_tool.standing(root, rev)
        s.row('Revision', name, '', 'saved and unchanged', ok, note)
        return
    st, head, tag = (rev_tool.git(root, *c)[1].strip() for c in (
        ('status', '--porcelain', '--', '.'), ('rev-parse', '--short', 'HEAD'), ('describe', '--tags', '--exact-match')))
    if st:
        s.row('Revision', head, '', 'clean tree', False,
              f'{len(st.splitlines())} uncommitted change(s): release from a committed revision')
    else:
        s.row('Revision', tag or head, '', 'clean, tagged', True if tag else None,
              'tagged' if tag else 'not tagged: tag the release commit and export the package from the tag')


def gate_approval(root, s):
    f = root / 'design' / 'design.md'
    if not f.exists():
        old = [n for n in ('spec.md', 'architecture.md') if (root / 'design' / n).exists()]
        s.missing('Approval', 'design/design.md with its Status line' + (f'; older project: who approved {" and ".join(old)}, and when?' if old else ''))
        return
    try:
        ok, said, why = dc.approval(f)
    except ValueError as e:
        ok, said, why = False, None, f'design/policy.toml: {e}'
    s.row('Approval', said, '', 'approved by a named person, unchanged since', ok, why)


def gate_ledger(root, a, s):
    ledger = root / 'design' / 'ledger.toml'
    bom = root / (a.bom or 'bom.csv')
    if not ledger.exists() or not bom.exists():
        s.missing('Ledger', f'{"design/ledger.toml" if not ledger.exists() else a.bom or "bom.csv"}')
        return
    cmd = [str(HERE / 'ledger_check.py'), '--bom', str(bom), '--ledger', str(ledger), '--root', str(root), '--json']
    if a.policy:
        cmd += ['--policy', a.policy]
    code, out = run(cmd, root)
    try:
        d = json.loads(out[out.index('{'):])
    except ValueError:
        s.row('Ledger', None, '', '0 errors', False, f'ledger_check did not run: {out.strip()[:120]}')
        return
    if d['errors']:
        first = next(i for i in d['items'] if i.get('level', i.get('severity', '')).upper().startswith('E'))
        s.row('Ledger', f"{d['errors']} errors, {d['warnings']} warnings", '', '0 errors', False,
              f"first: {first.get('msg', first.get('message', first))}")
    elif d['stale']:
        s.say('Ledger', 'STALE', next(i['message'] for i in d['items'] if i['level'] == 'STALE'), f"0 errors, {d['warnings']} warnings, {d['stale']} stale", '0 errors')
    elif d['warnings']:
        s.row('Ledger', f"0 errors, {d['warnings']} warnings", '', '0 errors, warnings accepted', None,
              'each warning resolved or accepted by name in the release note')
    else:
        s.row('Ledger', '0 errors, 0 warnings', '', '0 errors', True, f"evidence: {d['evidence']}" if d['evidence'] else '')
    s.rows[-1]['detail'] = d['items']


def stray_tables(root, read):
    """TOML files under design/ that nothing reads: a worksheet in the wrong place would be left out without a word."""
    design = root / 'design'
    return [f for f in sorted(design.rglob('*.toml')) if f not in read and not (f.parent == design and f.name in OTHER_TABLES)
            and f.relative_to(design).parts[0] != 'work']


def gate_worksheets(root, a, s):
    found = 0
    for pattern, script, label in WORKSHEETS:
        for f in sorted((root / 'design').glob(pattern)):
            found += 1
            cmd = [str(HERE / script), str(f)]
            if a.policy:
                cmd += ['--policy', a.policy]
            code, out = run(cmd, root)
            summary = last_line(out, 'FAIL')
            rel = f.relative_to(root)
            if code == 0 and 'WAIVED' in (summary or ''):
                s.say(f'Worksheet {rel}', 'WAIVED', 'rows accepted by name in the worksheet: list them in the release note', summary, '0 FAIL, 0 UNVERIFIED')
            elif code == 3 and 'STALE' in (summary or ''):
                s.say(f'Worksheet {rel}', 'STALE', 'a report it leans on is older than its inputs: run that analysis again', summary, '0 FAIL, 0 UNVERIFIED')
            elif code == 0:
                s.row(f'Worksheet {rel}', summary, '', '0 FAIL, 0 UNVERIFIED', True)
            elif code == 3:
                s.row(f'Worksheet {rel}', summary, '', '0 FAIL, 0 UNVERIFIED', None, f'{label}: UNVERIFIED rows need sources')
            else:
                s.row(f'Worksheet {rel}', summary, '', '0 FAIL, 0 UNVERIFIED', False, f'{label} checker exit {code}')
            s.rows[-1]['detail'] = out
    read = {f for pattern, _, _ in WORKSHEETS for f in (root / 'design').glob(pattern)}
    for f in stray_tables(root, read):
        s.row(f'Worksheet {f.relative_to(root)}', 'not checked', '', 'read by a checker', None, 'no checker reads this file: is its name or folder misspelled?')
    if not found:
        s.row('Worksheets', 'none found', '', 'per design', None, 'no domain worksheets under design/: confirm none apply (tier T0/T1)')


def gate_areas(root, s):
    f = root / 'design' / 'design.md'
    if not f.exists():
        return
    text = f.read_text(encoding='utf-8')
    said = dc.areas(text)
    if said is None:
        if not re.search(r'\bTier\W+T[01]\b', text):
            s.missing('Areas', 'the table of engineering areas in design/design.md: a worksheet that nobody made is invisible without it')
        return
    for name, pattern in dc.AREAS:
        yes, why = said[0].get(name, ('', ''))
        there = any((root / 'design').glob(pattern))
        if yes == 'yes':
            if not there:
                s.row(f'Area {name}', 'yes', '', f'design/{pattern}', False, 'the design says it applies, and it was never checked')
        elif yes != 'no' or why in dc.NOTHING:
            s.row(f'Area {name}', yes or 'not in the table', '', 'yes, or no with a reason', None, 'settle it in design/design.md')
        elif there:
            s.row(f'Area {name}', 'no', '', f'design/{pattern}', None, 'the design says it does not apply, but the worksheet is there')
        else:
            s.say(f'Area {name}', 'NOT APPLICABLE', why[:160], 'no')


def board_of(root):
    """The board file: the one the layout table names, else the only one in hw/; None if there is none."""
    try:
        f = root / tomllib.loads((root / 'design' / 'board.toml').read_text(encoding='utf-8'))['board']['file']
        return f if f.exists() else None
    except (OSError, ValueError, KeyError, TypeError):
        found = sorted((root / 'hw').glob('*.kicad_pcb'))
        return found[0] if len(found) == 1 else None


def netlist_of(root):
    """The netlist that belongs to the schematic: the one the layout table names, else the only one in hw/."""
    board = root / 'design' / 'board.toml'
    try:
        return [root / tomllib.loads(board.read_text(encoding='utf-8'))['board']['netlist']]
    except (OSError, ValueError, KeyError, TypeError):
        return sorted((root / 'hw').glob('*.net'))


def gate_schematic(root, s):
    if not (root / 'design' / 'connections.toml').exists():
        s.missing('Schematic', 'design/connections.toml to compare the netlist with; without one, ERC and the review against the design, by hand')
        return
    nets = netlist_of(root)
    if len(nets) != 1 or not nets[0].exists():
        s.missing('Schematic', 'the netlist exported from the schematic, hw/<board>.net' + (f' (found {len(nets)})' if len(nets) > 1 else ''))
        return
    code, out = run([str(HERE / 'sch_tool.py'), 'check', 'design/connections.toml', str(nets[0])], root)
    s.row('Schematic', last_line(out, 'FAIL') if code < 2 else 'check did not run', '', 'netlist equals the connection table', code == 0,
          f'{nets[0].relative_to(root)}: export it again if the schematic changed since' if code == 0 else out.strip()[:200])


def gate_erc(root, s):
    name, limit = 'Electrical rules', '0 errors in ERC'
    nets = netlist_of(root)
    named = [n.with_suffix('.kicad_sch') for n in nets if n.with_suffix('.kicad_sch').exists()]
    roots = named or [f for f in sorted((root / 'hw').glob('*.kicad_sch')) if f.with_suffix('.kicad_pro').exists()] or sorted((root / 'hw').glob('*.kicad_sch'))
    if len(roots) != 1:
        s.missing(name, 'the top sheet, hw/<board>.kicad_sch' + (f' (found {len(roots)})' if roots else '') + ', or an ERC report from another tool, by hand')
        return
    with tempfile.TemporaryDirectory() as tmp:
        report = Path(tmp) / 'erc.json'
        try:
            p = pcb_tool.kicad_cli('sch', 'erc', '--severity-all', '--format', 'json', '-o', str(report), str(roots[0]))
            d = json.loads(report.read_text(encoding='utf-8'))
        except pcb_tool.Bad as e:
            s.row(name, 'not run', '', limit, None, str(e))
            return
        except (OSError, ValueError):
            s.row(name, 'not run', '', limit, False, (p.stdout + p.stderr).strip()[-200:])
            return
    found = [v for sheet in d.get('sheets', []) for v in sheet.get('violations', []) if not v.get('excluded')]
    errors, warnings = ([v for v in found if v['severity'] == k] for k in ('error', 'warning'))
    s.row(name, f'{len(errors)} errors, {len(warnings)} warnings', '', limit, not errors,
          '; '.join(f'{v["description"]}: {", ".join(i["description"] for i in v.get("items", []))}' for v in errors[:3])[:200] if errors else 'read the warnings once' if warnings else '')
    s.rows[-1]['detail'] = found


def gate_board(root, s):
    if not (root / 'design' / 'board.toml').exists():
        s.missing('Board', 'design/board.toml for pcb_tool.py check; without one, the DRC report with the fab\'s rules, by hand')
        return
    code, out = run([str(HERE / 'pcb_tool.py'), 'check', 'design/board.toml'], root)
    limit = '0 FAIL, 0 UNVERIFIED'
    if code == 2:
        s.row('Board', 'check did not run', '', limit, None if NO_KICAD.search(out) else False, out.strip()[:200])
    else:
        s.row('Board', last_line(out, 'FAIL'), '', limit, {0: True, 3: None}.get(code, False),
              {0: '', 3: 'each UNVERIFIED line answered or accepted by name'}.get(code, out.strip()[:200]))
    s.rows[-1]['detail'] = out


def gate_plan(root, s):
    plan, prog = root / 'design' / 'plan.md', root / 'design' / 'progress.md'
    if not plan.exists():
        s.missing('Plan', 'design/plan.md (or a note that the tier needs none)')
        return
    tasks, order = plan_tool.parse_plan(plan.read_text())
    log = prog.read_text() if prog.exists() else ''
    state, opens = plan_tool.parse_progress(log)
    if not order:
        s.row('Plan', 'no tasks', '', 'all tasks done', None, 'no "### T<n> - <title>" heading in design/plan.md')
        return
    own = [t for t in plan_tool.release_tasks(tasks) if not plan_tool.released(state.get(t))]
    not_done = [t for t in order if not plan_tool.released(state.get(t)) and t not in own]
    not_done += [t for t in own if state.get(t) in ('stopped', 'at risk')]
    n_open = sum(len(v) for v in opens.values())
    if not_done:
        s.row('Plan', f'{len(order) - len(not_done)}/{len(order)} done', '', 'all tasks done', False,
              'not done: ' + '; '.join(f'{t} {tasks[t]["title"]}' for t in not_done[:8])
              + ('' if plan_tool.release_tasks(tasks) else '. If one of them is the release itself, add the line "Gate: release" to it'))
    elif n_open:
        items = '; '.join(f'{t}: {o}' for t, v in opens.items() for o in v)
        s.row('Plan', f'{n_open} open item(s)', '', '0 open items', False, items[:200])
    else:
        s.row('Plan', f'{len(order) - len(own)} of {len(order)} tasks done or ruled', '', 'all tasks done', True,
              f"open: {', '.join(own)}, the release itself" if own else '')
    if (root / 'design' / 'design.md').exists():
        lost = plan_tool.without_task(tasks, plan, plan_tool.replacements(log))
        n = len(dc.requirement_ids((root / 'design' / 'design.md').read_text(encoding='utf-8')))
        if n:
            s.row('Requirements', f'{n - len(lost)} of {n} have a task', '', 'each in the Spec line of a task', None if lost else True, 'in none: ' + ', '.join(lost)[:180] if lost else '')
    decisions = plan_tool.parse_decisions(log)
    waiting = [f'{d} ({v["task"]}): {v["decision"]}' for d, v in decisions.items() if v['state'] == 'awaiting review']
    if decisions:
        s.row('Decisions', f'{len(decisions) - len(waiting)}/{len(decisions)} reviewed', '', 'all reviewed by a named person',
              None if waiting else True, '; '.join(waiting)[:200])


def gate_reviews(root, s):
    files = sorted((root / 'design' / 'reviews').glob('*.md'))
    if not files:
        s.missing('Reviews', 'design/reviews/*.md (schematic, layout, DFx)')
        return
    for f in files:
        rel = f.relative_to(root)
        found, open_f, signs = 0, [], {}       # signs: the last row of each person counts
        for head, rows in dc.tables(re.sub(r'<!--.*?-->', '', f.read_text(encoding='utf-8'), flags=re.S).splitlines()):
            sev, status, decision = (dc.column(head, rf'^{w}$') for w in ('severity', 'status', 'decision'))
            if sev is not None:
                found += 1
                for r in rows:
                    said = r[status].strip('* `') if status is not None else 'no Status column'
                    if any(r) and not LESSER.match(r[sev]) and not CLOSED.fullmatch(said):
                        open_f.append(f'{r[0]} {r[sev]}: status "{said}"')
            elif decision is not None and dc.column(head, r'date') is not None:
                for r in rows:
                    if any(r):
                        said = r[decision].strip('* `')
                        signs[tuple(x.lower() for x in r[:2])] = (False if REFUSED.search(said) else True if SIGNED.fullmatch(said) and re.search(DATE, ' '.join(r)) else None, r)
        if open_f:
            s.row(f'Review {rel}', f'{len(open_f)} open', '', '0 open Blocker/Major', False,
                  '; '.join(open_f)[:200] + '. Closed is one word: closed, fixed, resolved, waived, accepted or done; details go in another column')
        elif any(ok is False for ok, _ in signs.values()):
            s.row(f'Review {rel}', 'rejected', '', 'signed', False, '; '.join(' '.join(r) for ok, r in signs.values() if ok is False)[:200])
        elif not found:
            s.row(f'Review {rel}', 'no findings table', '', '0 open Blocker/Major', None, 'needs the table of templates/review.md, with Severity and Status, even when it is empty')
        elif not signs or not all(ok for ok, _ in signs.values()):
            s.row(f'Review {rel}', 'no dated sign-off' if not signs else 'not approved by everyone', '', 'signed', None,
                  'each sign-off row needs a name, a date and the decision "approved"')
        else:
            s.row(f'Review {rel}', 'signed, 0 open', '', '0 open Blocker/Major', True)


def review_level(root, s):
    """Who has looked: a reader of the release note must not take an AI review for an engineer's."""
    seen = []
    for f in sorted((root / 'design' / 'reviews').glob('*.md')):
        who = []
        for head, rows in dc.tables(re.sub(r'<!--.*?-->', '', f.read_text(encoding='utf-8'), flags=re.S).splitlines()):
            name, kind, day, decision = (dc.column(head, rf'^{w}$') for w in ('name', 'kind', 'date', 'decision'))
            if None in (name, day, decision):
                continue
            for r in rows:
                if r[name] and re.search(DATE, r[day]):
                    said = r[kind].strip('* ').lower() if kind is not None else ''
                    who.append(f'AI ({r[name]})' if not named_person(r[name]) or said == 'ai' else f'{said if said in ("author", "engineer") else "person, kind not said"} ({r[name]})')
        seen.append(f'{f.stem}: {", ".join(dict.fromkeys(who)) or "nobody"}')
    plan, tests, done = root / 'test' / 'test-plan.md', 0, 0
    for head, rows in dc.tables(plan.read_text(encoding='utf-8').splitlines()) if plan.exists() else []:
        result = dc.column(head, r'^result$')
        if result is not None:
            tests += sum(any(r) for r in rows)
            done += sum(bool(re.search(r'\d', r[result])) for r in rows)
    seen.append(f'measurement: {done} of {tests} tests have a result')
    s.row('Review level', '; '.join(seen), '', note='' if any('engineer (' in x for x in seen) else 'no engineer has signed a review')


def exceptions(root, rev, s):
    """Applies the exceptions that a person accepted in the release note of this revision."""
    f = root / 'design' / f'release-{rev}.md'
    if not rev or not f.exists():
        return
    found = []
    for head, rows in dc.tables(re.sub(r'<!--.*?-->', '', f.read_text(encoding='utf-8'), flags=re.S).splitlines()):
        cols = [dc.column(head, p) for p in (r'^item$', r'^code$', r'^risk', r'^approved by$', r'^date$')]
        if None not in cols:
            found += [[r[i].strip('` ') for i in cols] for r in rows if any(r)]
    for item, code, risk, by, day in found:
        name = f'Exception {item}'
        lines = [r for r in s.rows if r['row'] == item and r['status'] in OPEN]
        if not signed(by, day, risk):
            s.say(name, 'UNVERIFIED', 'needs the risk, the name of a person and a date')
        elif not lines:
            s.say(name, 'UNVERIFIED', 'no open line has this name: remove the exception')
        elif code != code_of(lines[0]):
            s.say(name, 'UNVERIFIED', f'{by} accepted it as {code or "?"}, and it is {code_of(lines[0])} now: something behind this line has changed, so ask again')
        else:
            accept(lines[0], by, day, risk)


def gate_changes(root, rev, s):
    cl = root / 'design' / 'CHANGELOG.md'
    if not cl.exists():
        s.missing('Changes', 'design/CHANGELOG.md')
        return
    ok = re.search(rf'^#+ .*\brev\.?\s*{re.escape(rev)}\b', cl.read_text(), re.I | re.M) if rev else None
    s.row('Changes', 'entry found' if ok else 'no entry', '', f'entry for rev {rev}', bool(ok) if rev else None,
          '' if ok else ('pass --rev' if not rev else f'add a "rev {rev}" section'))


def gate_parts(root, s):
    p = root / 'design' / 'parts.md'
    if not p.exists():
        s.missing('Parts', 'design/parts.md with datasheet revision, lifecycle and stock per part')
        return
    if not any(rows for _, rows in dc.tables(p.read_text(encoding='utf-8').splitlines())):
        s.row('Parts', 'no rows', '', 'no unverified/TBD/NRND/EOL', None, 'design/parts.md has no table of parts')
        return
    flagged = [ln.strip() for ln in p.read_text().splitlines() if ln.startswith('|') and RISK_WORDS.search(ln)]
    if flagged:
        s.row('Parts', f'{len(flagged)} flagged row(s)', '', 'no unverified/TBD/NRND/EOL', None, flagged[0][:120])
    else:
        s.row('Parts', 'no flagged rows', '', 'no unverified/TBD/NRND/EOL', True,
              'lifecycle and stock are as of the dates in parts.md: re-query if older than policy')


def gate_package(root, a, s):
    if not a.package:
        s.missing('Package', '--package <folder> with Gerber, drill, BOM and placement, exported from the saved revision')
        return
    d = (root / a.package)
    if not d.is_dir():
        s.row('Package', None, '', 'folder exists', False, f'{a.package} not found')
        return
    try:
        files = package_check.check(d, s, board_of(root), root / (a.bom or 'bom.csv'))
    except BAD_INPUT as e:
        s.row('Package', None, '', 'readable', False, f'{type(e).__name__}: {e}'[:200])
        return
    digest = hashlib.sha256(b''.join(hashlib.sha256(f.read_bytes()).digest() for f in files)).hexdigest()[:12]
    s.row('Package hash', f'sha256 {digest}', '', note=f'{len(files)} files: record it in the release note')


def gate_test(root, s):
    plan, design = root / 'test' / 'test-plan.md', root / 'design' / 'design.md'
    limit = 'names every requirement ID'
    if not plan.exists():
        s.row('Test', None, '', limit, None, 'needs a test plan, test/test-plan.md (planning-bringup-and-test)')
        return
    text = design.read_text(encoding='utf-8') if design.exists() else ''
    ids = sorted({r[0] for head, rows in dc.tables(text.splitlines()) if dc.column(head, r'^ID$') == 0 for r in rows if dc.ID.fullmatch(r[0])})
    if not ids:
        s.row('Test', 'test/test-plan.md', '', limit, None, 'design/design.md has no table of requirement IDs to compare it with: confirm by hand')
        return
    lost = [i for i in ids if i not in set(dc.ID.findall(plan.read_text(encoding='utf-8')))]
    s.row('Test', f'{len(ids) - len(lost)} of {len(ids)} IDs', '', limit, None if lost else True,
          'not in the test plan: ' + ', '.join(lost)[:180] if lost else 'named, not judged: whether each test proves its requirement is for the review')


def gate_fixture(root, s):
    """The test fixture is the person's option: only a yes that nobody carried out can hold a release."""
    f = root / 'design' / 'design.md'
    m = re.search(r'^\W*Test fixture[^\w<]+(yes|no|later)\b.*', f.read_text(encoding='utf-8'), re.I | re.M) if f.exists() else None
    said = m[1].lower() if m else None
    if (root / 'design' / 'fixture.toml').exists():     # the worksheet line reports the file
        return
    if said == 'no':
        s.say('Fixture', 'NOT APPLICABLE', m[0].strip('* ')[:160], 'no')
        return
    if said == 'yes':
        s.row('Fixture', 'asked for, no design/fixture.toml', '', 'access checked before the board is ordered', None, 'designing-test-fixtures: pads cannot be added later')
    else:
        s.row('Fixture', said or 'not asked', '', note='optional: last chance to offer it while test pads can still be added')


def render(s, rev):
    out = [f'# Release gate: rev {rev or "?"}', '', '| Gate | Value | Criterion | Status | Note | Code |', '|---|---|---|---|---|---|']
    for r in s.rows:
        out.append(f"| {r['row']} | {'' if r['value'] is None else r['value']} | {r['limit'] or ''} | {r['status']} | {r['note']} | {code_of(r) if r['status'] in OPEN else ''} |")
    c = count(s)
    verdict = 'NOT READY' if c['FAIL'] else 'READY ONLY WITH NAMED EXCEPTIONS' if c['UNVERIFIED'] or c['STALE'] else 'READY, WITH THE EXCEPTIONS ACCEPTED BY NAME' if c['WAIVED'] else 'READY'
    out += ['', f'release_check: {tally(c)} -> {verdict}']
    return '\n'.join(out), c


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--root', default='.')
    ap.add_argument('--rev')
    ap.add_argument('--bom', help='BOM path relative to root (default bom.csv)')
    ap.add_argument('--policy')
    ap.add_argument('--package')
    ap.add_argument('--json', action='store_true')
    ap.add_argument('--checks-only', action='store_true', help='re-run the ledger, worksheet, schematic, ERC and board checks only')
    a = ap.parse_args(argv)
    root = Path(a.root).resolve()
    if not root.is_dir():
        print(f'release_check: bad input: {root} is not a folder', file=sys.stderr)
        return 2
    if a.policy:
        a.policy = str((Path.cwd() / a.policy).resolve())
    elif (root / 'design' / 'policy.toml').exists():
        a.policy = str(root / 'design' / 'policy.toml')
    s = Sheet()
    if a.checks_only:
        if (root / 'design' / 'ledger.toml').exists():
            gate_ledger(root, a, s)
        if any(f for pattern, _, _ in WORKSHEETS for f in (root / 'design').glob(pattern)) or stray_tables(root, set()):
            gate_worksheets(root, a, s)
        if (root / 'design' / 'connections.toml').exists():
            gate_schematic(root, s)
        if any((root / 'hw').glob('*.kicad_sch')):
            gate_erc(root, s)
        if (root / 'design' / 'board.toml').exists():
            gate_board(root, s)
        for r in s.rows:
            print(f"{r['status']:<11}{r['row']}: {r['value']}" + (f"  ({r['note']})" if r['note'] else ''))
        c = count(s)
        print(f"checks: {c['FAIL']} failing, {c['UNVERIFIED']} unverified, {c['PASS']} passing" + ''.join(f', {c[k]} {k}' for k in ('STALE', 'WAIVED') if c[k])
              + ('' if s.rows else ' (nothing to check yet)'))
        return exit_code(c)
    gate_revision(root, a.rev, s)
    gate_approval(root, s)
    gate_ledger(root, a, s)
    gate_worksheets(root, a, s)
    gate_areas(root, s)
    gate_schematic(root, s)
    gate_erc(root, s)
    gate_board(root, s)
    try:
        gate_plan(root, s)
    except ValueError as e:
        s.row('Plan', None, '', 'plan parses', False, str(e))
    gate_reviews(root, s)
    review_level(root, s)
    gate_changes(root, a.rev, s)
    gate_parts(root, s)
    gate_package(root, a, s)
    gate_test(root, s)
    gate_fixture(root, s)
    try:
        exceptions(root, a.rev, s)
    except ValueError as e:
        print(f'release_check: bad input: design/release-{a.rev}.md: {e}', file=sys.stderr)
        return 2
    text, c = render(s, a.rev)
    if a.json:
        print(json.dumps({'rows': [{**{k: v for k, v in r.items() if k != 'detail'}, 'code': code_of(r) if r['status'] in OPEN else ''} for r in s.rows], 'counts': c}, indent=2))
    else:
        print(text)
    return exit_code(c)


if __name__ == '__main__':
    sys.exit(main())
