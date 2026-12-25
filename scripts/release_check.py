"""release_check.py - run the release gate now, on the files as they are, and report each line.

    python3 release_check.py --root . --rev B [--package fab/revB] [--policy design/policy.toml] [--json]

Every gate line is re-run or re-read from the project; nothing is taken from an earlier report.
With --checks-only it runs just the Ledger and Worksheets lines: the starting check before a plan is
run, and a quick "does everything still pass". Exit 0 then also covers a new board with nothing to check.
  Revision   the design is a saved revision and nothing changed since: revisions/<rev> (rev_tool.py), or in a
             project that uses git, a clean tree with a tag. Not saved or not tagged UNVERIFIED, changed FAIL
  Approval   design/design.md says who approved it and when; a draft, or an approach the agent picked, FAIL
  Ledger     ledger_check.py on bom.csv (or --bom) + design/ledger.toml: errors FAIL, warnings UNVERIFIED
  Worksheets every domain worksheet under design/ re-run through its checker
  Plan       design/plan.md tasks all done or ruled; ruling open items FAIL until closed
  Decisions  choices the agent logged in progress.md; UNVERIFIED until a named person reviews them
  Reviews    design/reviews/*.md: open Blocker/Major findings FAIL; no sign-off row UNVERIFIED
  Changes    design/CHANGELOG.md has an entry for this revision
  Parts      design/parts.md exists; rows marked unverified/TBD/NRND/EOL are UNVERIFIED
  Package    --package folder: Gerber, drill, BOM, placement present; hashes listed
  Test       test/test-plan.md exists
  Fixture    optional. design/design.md says yes, no or later: yes without design/fixture.toml UNVERIFIED, later is a reminder only
A missing item is UNVERIFIED, never PASS. The tool never releases: the human decides on each
exception, by name, in design/release-<rev>.md.
Exit codes: 0 all PASS, 1 any FAIL, 2 bad input, 3 only UNVERIFIED.
Python 3.11+, standard library only.
"""
import argparse
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from converter_check import Sheet  # noqa: E402
import plan_tool  # noqa: E402
import rev_tool  # noqa: E402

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
OPEN_FINDING = re.compile(r'\b(blocker|major)\b', re.I)
CLOSED = re.compile(r'\b(closed|fixed|resolved|waived|accepted|done)\b', re.I)
PKG_KINDS = {
    'gerber': re.compile(r'\.(gbr|gtl|gbl|gto|gbo|gts|gbs|gko|gm1|g\d+)$|gerber', re.I),
    'drill': re.compile(r'\.(drl|xln|exc)$|drill', re.I),
    'bom': re.compile(r'bom.*\.(csv|xlsx?)$', re.I),
    'placement': re.compile(r'(pos|pnp|placement|centroid|xy).*\.(csv|txt)$|\.pos$', re.I),
}


def run(cmd, cwd):
    p = subprocess.run([sys.executable, *cmd], cwd=cwd, capture_output=True, text=True)
    return p.returncode, p.stdout + p.stderr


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
    if not f.exists():                                       # older projects keep it in spec.md and architecture.md
        return
    line = next((ln for ln in f.read_text(encoding='utf-8').splitlines() if re.match(r'\W*Status\W', ln)), '')
    ok = bool(re.search(r'\bapproved by (?!<)\S', line, re.I)) and not re.search(r'\bdraft\b|\bnot (yet )?approved\b', line, re.I)
    s.row('Approval', line.strip()[:80] or 'no Status line', '', 'approved by a named person', ok, '' if ok else 'nobody has approved this design')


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
    elif d['warnings']:
        s.row('Ledger', f"0 errors, {d['warnings']} warnings", '', '0 errors, warnings accepted', None,
              'each warning resolved or accepted by name in the release note')
    else:
        s.row('Ledger', '0 errors, 0 warnings', '', '0 errors', True)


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
            if code == 0:
                s.row(f'Worksheet {rel}', summary, '', '0 FAIL, 0 UNVERIFIED', True)
            elif code == 3:
                s.row(f'Worksheet {rel}', summary, '', '0 FAIL, 0 UNVERIFIED', None, f'{label}: UNVERIFIED rows need sources')
            else:
                s.row(f'Worksheet {rel}', summary, '', '0 FAIL, 0 UNVERIFIED', False, f'{label} checker exit {code}')
    if not found:
        s.row('Worksheets', 'none found', '', 'per design', None, 'no domain worksheets under design/: confirm none apply (tier T0/T1)')


def gate_plan(root, s):
    plan, prog = root / 'design' / 'plan.md', root / 'design' / 'progress.md'
    if not plan.exists():
        s.missing('Plan', 'design/plan.md (or a note that the tier needs none)')
        return
    tasks, order = plan_tool.parse_plan(plan.read_text())
    log = prog.read_text() if prog.exists() else ''
    state, opens = plan_tool.parse_progress(log)
    gate_words = re.compile(r'release', re.I)
    not_done = [t for t in order if not plan_tool.released(state.get(t)) and not gate_words.search(tasks[t]['title'])]
    own = [t for t in order if not plan_tool.released(state.get(t)) and t not in not_done]      # the release task itself
    not_done += [t for t in own if state.get(t) in ('stopped', 'at risk')]
    n_open = sum(len(v) for v in opens.values())
    if not_done:
        s.row('Plan', f'{len(order) - len(not_done)}/{len(order)} done', '', 'all tasks done', False,
              'not done: ' + ', '.join(not_done[:8]))
    elif n_open:
        items = '; '.join(f'{t}: {o}' for t, v in opens.items() for o in v)
        s.row('Plan', f'{n_open} open item(s)', '', '0 open items', False, items[:200])
    else:
        s.row('Plan', f'{len(order) - len(own)} of {len(order)} tasks done or ruled', '', 'all tasks done', True,
              f"open: {', '.join(own)}, the release itself" if own else '')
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
        rows = [ln for ln in f.read_text().splitlines() if ln.startswith('|')]
        open_f = [ln for ln in rows if OPEN_FINDING.search(ln) and not CLOSED.search(ln.split('|')[-2] if ln.count('|') > 2 else ln)]
        signed = [ln for ln in rows if re.search(r'\b(approve|approved|accept|accepted|released|pass)\b', ln, re.I)
                  and re.search(r'\d{4}-\d{2}-\d{2}', ln)]
        rel = f.relative_to(root)
        if open_f:
            s.row(f'Review {rel}', f'{len(open_f)} open', '', '0 open Blocker/Major', False, open_f[0].strip()[:120])
        elif not signed:
            s.row(f'Review {rel}', 'no dated sign-off', '', 'signed', None, 'add a sign-off row with name, date, decision')
        else:
            s.row(f'Review {rel}', 'signed, 0 open', '', '0 open Blocker/Major', True)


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
    files = [f for f in sorted(d.rglob('*')) if f.is_file()]
    have = {k for k, rx in PKG_KINDS.items() for f in files if rx.search(f.name)}
    missing = [k for k in PKG_KINDS if k not in have]
    digest = hashlib.sha256(b''.join(hashlib.sha256(f.read_bytes()).digest() for f in files)).hexdigest()[:12]
    s.row('Package', f'{len(files)} files, sha256 {digest}', '', 'gerber, drill, bom, placement', not missing,
          ('missing: ' + ', '.join(missing)) if missing else 'record the hash in the release note')


def gate_test(root, s):
    t = root / 'test' / 'test-plan.md'
    s.row('Test', 'test/test-plan.md' if t.exists() else None, '', 'exists, covers every spec ID',
          None if not t.exists() else True, '' if t.exists() else 'needs a test plan (planning-bringup-and-test)')


def gate_fixture(root, s):
    """The test fixture is the person's option: only a yes that nobody carried out can hold a release."""
    f = root / 'design' / 'design.md'
    m = re.search(r'^\W*Test fixture[^\w<]+(yes|no|later)\b.*', f.read_text(encoding='utf-8'), re.I | re.M) if f.exists() else None
    said = m[1].lower() if m else None
    if said == 'no' or (root / 'design' / 'fixture.toml').exists():     # the worksheet line reports the file
        return
    if said == 'yes':
        s.row('Fixture', 'asked for, no design/fixture.toml', '', 'access checked before the board is ordered', None, 'designing-test-fixtures: pads cannot be added later')
    else:
        s.row('Fixture', said or 'not asked', '', note='optional: last chance to offer it while test pads can still be added')


def render(s, rev):
    out = [f'# Release gate: rev {rev or "?"}', '', '| Gate | Value | Criterion | Status | Note |', '|---|---|---|---|---|']
    for r in s.rows:
        out.append(f"| {r['row']} | {'' if r['value'] is None else r['value']} | {r['limit'] or ''} | {r['status']} | {r['note']} |")
    c = {k: sum(r['status'] == k for r in s.rows) for k in ('PASS', 'FAIL', 'UNVERIFIED')}
    verdict = 'NOT READY' if c['FAIL'] else ('READY ONLY WITH NAMED EXCEPTIONS' if c['UNVERIFIED'] else 'READY')
    out += ['', f"release_check: {c['FAIL']} FAIL, {c['UNVERIFIED']} UNVERIFIED, {c['PASS']} PASS -> {verdict}"]
    return '\n'.join(out), c


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--root', default='.')
    ap.add_argument('--rev')
    ap.add_argument('--bom', help='BOM path relative to root (default bom.csv)')
    ap.add_argument('--policy')
    ap.add_argument('--package')
    ap.add_argument('--json', action='store_true')
    ap.add_argument('--checks-only', action='store_true', help='re-run the ledger and worksheet checkers only')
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
        if any(f for pattern, _, _ in WORKSHEETS for f in (root / 'design').glob(pattern)):
            gate_worksheets(root, a, s)
        for r in s.rows:
            print(f"{r['status']:<11}{r['row']}: {r['value']}" + (f"  ({r['note']})" if r['note'] else ''))
        c = {k: sum(r['status'] == k for r in s.rows) for k in ('PASS', 'FAIL', 'UNVERIFIED')}
        print(f"checks: {c['FAIL']} failing, {c['UNVERIFIED']} unverified, {c['PASS']} passing"
              + ('' if s.rows else ' (no ledger or worksheets yet)'))
        return 1 if c['FAIL'] else (3 if c['UNVERIFIED'] else 0)
    gate_revision(root, a.rev, s)
    gate_approval(root, s)
    gate_ledger(root, a, s)
    gate_worksheets(root, a, s)
    try:
        gate_plan(root, s)
    except ValueError as e:
        s.row('Plan', None, '', 'plan parses', False, str(e))
    gate_reviews(root, s)
    gate_changes(root, a.rev, s)
    gate_parts(root, s)
    gate_package(root, a, s)
    gate_test(root, s)
    gate_fixture(root, s)
    text, c = render(s, a.rev)
    if a.json:
        print(json.dumps({'rows': s.rows, 'counts': c}, indent=2))
    else:
        print(text)
    return 1 if c['FAIL'] else (3 if c['UNVERIFIED'] else 0)


if __name__ == '__main__':
    sys.exit(main())
