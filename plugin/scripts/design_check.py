"""design_check.py - is design/design.md complete enough for a person to decide from, and for an engineer to plan from?

    python3 design_check.py design/design.md [--json]
    python3 design_check.py design/design.md --approve --by "<person>"     after their yes, in their words

It reads the headings and tables of templates/design.md. The Status and Tier lines decide how much must be there:
T0 and T1 need requirements and decisions; T2 and T3 every section; T3 also start-up, stress and insulation tables.
  FAIL        a section is missing or empty; a requirement without a limit, a reason or a way to verify it; an ID used but never
              defined, or defined twice; approaches not scored against at least three requirements, or with an
              empty cell; a decision without who decided or what happens if it is wrong; template text left in;
              the file is inside this plugin's own folder (designs live in the person's project);
              an engineering area (AREAS) that the table does not settle: yes, or no with a reason;
              something the approval covers has changed since
  UNVERIFIED  requirements with no estimate yet; decisions still open for the person; values marked UNVERIFIED or TBD
--approve writes the name, the date and a fingerprint into the Status line, and what was approved into approved.json beside it: every
requirement with its limit and check, the tier, the approach, the scope, the areas, the decisions and policy.toml. Estimates, reasons and
explanations are not part of it. Change one of the approved things and the approval no longer holds: design_check.py and
release_check.py say which. The name is a record, not a proof: whoever runs the tool types it.
It checks that the page holds what a decision needs. Whether a number is right is for the builder check and the plan.
Exit codes: 0 all PASS, 1 any FAIL, 2 bad input, 3 only UNVERIFIED.
Python 3.11+, standard library only.
"""
import argparse
import datetime
import hashlib
import json
import re
import sys
import tomllib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from worksheet import named_person, nearest  # noqa: E402

SECTIONS = [     # (what to call it, heading pattern, from which tier)
    ('what you are deciding', r'deciding', 2), ('why this board', r'\bwhy\b', 2), ('requirements', r'requirements', 0),
    ('approaches compared', r'approaches', 2), ('how it behaves', r'behaves', 2), ('how each block works', r'block', 2),
    ('budgets', r'budget', 2), ('interfaces', r'interfaces', 2), ('risks', r'risks', 2), ('decisions', r'^\W*[\d.]*\s*decisions', 0),
]
T3_TABLES = [('start-up and shut-down', r'start-?up'), ('stress against derating', r'stress'), ('insulation and spacing', r'insulation')]
AREAS = [        # (area as it is called in the table, its worksheet under design/)
    ('Converters', 'converters/*.toml'), ('Gate drive and pulsed current', 'drives/*.toml'), ('High voltage and EMC', 'hv-emc.toml'),
    ('Input protection', 'protection.toml'), ('Analog measurement', 'analog/*.toml'), ('Processor support', 'mcu.toml'),
    ('Interfaces', 'interfaces.toml'), ('Power distribution', 'pdn/*.toml'), ('Operation and firmware', 'operation.toml'),
    ('Enclosure', 'enclosure.toml'), ('Heat', 'thermal.toml'),
]
FINGERPRINT = re.compile(r'\bfingerprint ([0-9a-f]{12})\b')
ID = re.compile(r'\b(REQ-[A-Z]*\d+[a-z]?)\b')
OPEN = re.compile(r'\b(UNVERIFIED|TBD|TBC|TODO)\b')
NOTHING = {'', '-', '--', '?', '...'}


def in_plugin(path):
    """Inside the plugin or its repository, templates and examples apart. Known by the plugin's own files, so a copy elsewhere counts too."""
    p = Path(path).resolve()
    root = next((d for d in p.parents if (d / '.claude-plugin' / 'plugin.json').exists() and (d / 'skills').is_dir()
                 or (d / 'plugin' / 'skills' / 'using-supercircuits').is_dir()), None)
    return bool(root) and p.relative_to(root).parts[0] not in ('templates', 'examples', 'evals', 'scripts', 'tests')


def cells(line):
    return [c.strip() for c in re.split(r'(?<!\\)\|', line.strip().strip('|'))]


def read(text):
    """(top lines, [(level, heading, [lines])]); comments and code fences are dropped"""
    text = re.sub(r'<!--.*?-->', '', text, flags=re.S)
    text = re.sub(r'^```.*?^```[^\n]*$', '(figure)', text, flags=re.S | re.M)
    top, parts = [], []
    for ln in text.splitlines():
        m = re.match(r'(#{1,6})\s+(.*)', ln)
        if m and len(m[1]) > 1:
            parts.append((len(m[1]), m[2].strip(), []))
        else:
            (parts[-1][2] if parts else top).append(ln)
    return top, parts


def section(parts, pattern, level=2):
    """All lines under a heading, those of its sub-headings included; None if there is no such heading"""
    for i, (lv, head, lines) in enumerate(parts):
        if (lv == level or level is None) and re.search(pattern, head, re.I):
            out = list(lines)
            for lv2, _, more in parts[i + 1:]:
                if lv2 <= lv:
                    break
                out += more
            return out
    return None


def tables(lines):
    """[(header cells, [row cells])]"""
    out, block = [], []
    for ln in [*lines, '']:
        if ln.lstrip().startswith('|'):
            block.append(cells(ln))
        elif block:
            if len(block) > 1 and all(re.fullmatch(r':?-+:?', c) for c in block[1]):
                head = block[0]
                out.append((head, [r + [''] * (len(head) - len(r)) for r in block[2:]]))
            block = []
    return out


def column(head, pattern):
    return next((i for i, h in enumerate(head) if re.search(pattern, h, re.I)), None)


def requirement_ids(text):
    """IDs defined in the requirement tables, in their order"""
    return list(dict.fromkeys(r[0] for head, rows in tables(re.sub(r'<!--.*?-->', '', text, flags=re.S).splitlines())
                              if column(head, r'^ID$') == 0 for r in rows if ID.fullmatch(r[0])))


def areas(text):
    """({area: (yes, no or what it says, the reason or worksheet)}, [names that are no area]); None if there is no table"""
    names = {a.lower(): a for a, _ in AREAS}
    for head, rows in tables(section(read(text)[1], r'engineering areas', None) or []):
        yes = column(head, r'applies')
        if yes is not None:
            got = {names.get(r[0].strip('* ').lower(), r[0]): (r[yes].strip('* ').lower(), r[yes + 1] if len(r) > yes + 1 else '') for r in rows if any(r)}
            return {a: v for a, v in got.items() if a in names.values()}, [a for a in got if a not in names.values()]
    return None


def covered(text, policy=''):
    """{name: text} of everything that an approval stands for"""
    top, parts = read(text)
    out = {}

    def flat(*xs):
        return re.sub(r'\s+', ' ', ' | '.join(xs)).strip()
    asked = section(parts, r'requirements') or []
    for head, rows in tables(asked):
        if column(head, r'^ID$') == 0:
            keep = [i for i, h in enumerate(head) if i and not re.search(r'estimate|why|status|reason', h, re.I)]
            out.update({r[0]: flat(*(r[i] for i in keep)) for r in rows})
    tier = re.search(r'\bTier\W+(T[0-3])\b', '\n'.join(top))
    out['tier'] = tier[1] if tier else ''
    out['scope and priorities'] = flat(*(ln for ln in asked if ln.strip() and not ln.lstrip().startswith('|')))
    out['approach'] = flat(*(ln for ln in section(parts, r'approaches') or [] if re.match(r'\W*Picked\b', ln)))
    for head, rows in tables(section(parts, r'^\W*[\d.]*\s*decisions') or []):
        what = column(head, r'^decision')
        if what is not None:
            out.update({f'decision {r[0]}': flat(r[what]) for r in rows})
    out.update({f'area {a}': v[0] for a, v in (areas(text) or ({}, []))[0].items()})

    def leaves(d, path):
        for k, v in d.items():
            if isinstance(v, dict):
                leaves(v, f'{path}{k}.')
            else:
                out[f'policy {path}{k}'] = str(v)
    leaves(tomllib.loads(policy), '')
    return {k: v for k, v in out.items() if v}


def fingerprint(items):
    return hashlib.sha256(json.dumps(items, sort_keys=True).encode()).hexdigest()[:12]


def status_line(text):
    return next((ln for ln in text.splitlines() if re.match(r'\W*Status\W', ln)), '')


def beside(path):
    policy = Path(path).parent / 'policy.toml'
    return policy.read_text(encoding='utf-8') if policy.exists() else ''


def approval(path):
    """(True approved as it stands, False not or no longer, None approved without a fingerprint; the Status line; why)"""
    text = Path(path).read_text(encoding='utf-8')
    line = status_line(text)
    said = line.strip()[:120] or 'no Status line'
    if not re.search(r'\bapproved by (?!<)\S', line, re.I) or re.search(r'\bdraft\b|\bnot (yet )?approved\b', line, re.I):
        return False, said, 'nobody has approved this design'
    m = FINGERPRINT.search(line)
    if not m:
        return None, said, 'not tied to what was approved: show it to them, then design_check.py --approve --by <name>'
    now = covered(text, beside(path))
    if fingerprint(now) == m[1]:
        return True, said, ''
    try:
        was = json.loads((Path(path).parent / 'approved.json').read_text(encoding='utf-8'))
        was = was['items'] if was['fingerprint'] == m[1] == fingerprint(was['items']) else None
    except (OSError, ValueError, KeyError, TypeError):
        was = None
    if was is None:
        return False, said, 'the design has changed since it was approved (approved.json, which would say what, is missing or does not fit)'
    diff = [f'{k} was "{was[k][:60]}", now "{now[k][:60]}"' if k in was and k in now else f'{k} {"added" if k in now else "removed"}'
            for k in dict.fromkeys([*was, *now]) if was.get(k) != now.get(k)]
    return False, said, f'changed since it was approved: {"; ".join(diff[:6])}' + (f' and {len(diff) - 6} more' if len(diff) > 6 else '')


def approve(path, by, date):
    p = Path(path)
    text = p.read_text(encoding='utf-8')
    items = covered(text, beside(p))
    old = status_line(text)
    rev = re.search(r'\brevision [\w.-]+', old, re.I)
    head, tail = re.fullmatch(r'(\W*Status\W+).*?((?:[\s.;,]+\W*Tier\b.*)?)', old).groups()        # the tier may stand on the same line
    new = f'{head}approved by {by} on {date}, ' + (f'{rev[0]}, ' if rev else '') + f'fingerprint {fingerprint(items)}{tail}'
    p.write_text(text.replace(old, new, 1), encoding='utf-8')
    (p.parent / 'approved.json').write_text(json.dumps({'by': by, 'date': date, 'fingerprint': fingerprint(items), 'items': items}, indent=1, ensure_ascii=False) + '\n', encoding='utf-8')
    return new


def check(text):
    rows = []

    def row(status, where, msg):
        rows.append({'status': status, 'where': where, 'message': msg})
    top, parts = read(text)
    front = '\n'.join(top)
    m = re.search(r'\bTier\W+T([0-3])\b', front)
    if not re.search(r'\bStatus\W', front):
        row('FAIL', 'top', 'no Status line: draft, or approved by whom and when')
    if not m:
        row('FAIL', 'top', 'no Tier line (T0 to T3); checked as T2')
    tier = int(m[1]) if m else 2

    body = {}
    for name, pattern, frm in SECTIONS:
        lines = section(parts, pattern)
        body[name] = lines or []
        if tier >= frm and not any(re.search(r'\w', ln) for ln in body[name]):
            row('FAIL', name, 'section missing' if lines is None else 'section empty')
    if tier == 3:
        for name, pattern in T3_TABLES:
            if not any(t[1] for t in tables(section(parts, pattern, None) or [])):
                row('FAIL', name, 'T3 needs this table')

    # requirements
    defined, no_estimate, count = {}, [], 0
    for head, rs in tables(body['requirements']):
        if column(head, r'^ID$') != 0:
            continue
        need = {k: column(head, p) for k, p in (('limit', r'limit|max'), ('reason', r'why'), ('way to verify it', r'verif'))}
        for k, i in need.items():
            if i is None and rs:
                row('FAIL', rs[0][0], f'its table has no column for a {k}')
        est = column(head, r'estimate')
        for r in rs:
            count += 1
            if r[0] in defined:
                row('FAIL', r[0], 'defined twice')
            defined[r[0]] = r
            for k, i in need.items():
                blank = i is not None and r[i] in NOTHING
                if blank and not (k == 'limit' and re.search(r'\d', r[1])):       # "IPC class 3" needs no second cell
                    row('FAIL', r[0], f'no {k}')
            if est is None or r[est] in NOTHING:
                no_estimate.append(r[0])
    if not count:
        row('FAIL', 'requirements', 'no table of requirements with an ID column')

    # approaches
    if tier >= 2 and body['approaches compared']:
        scored, widest = set(), 0
        for head, rs in tables(body['approaches compared']):
            if len(head) < 2 or column(head, r'verdict|decided') is not None:
                continue
            widest = max(widest, len(head) - 1)
            for r in rs:
                ids = ID.findall(r[0])
                scored |= set(ids)
                empty = [head[i] or f'column {i + 1}' for i in range(1, len(head)) if r[i] in NOTHING]
                if empty:
                    row('FAIL', 'approaches', f'"{r[0]}" has no entry for {", ".join(empty)}')
        only = re.search(r'only one (approach|way)', '\n'.join(body['approaches compared']), re.I)
        if widest < 2 and not only:
            row('FAIL', 'approaches', 'no table with one column per approach (or say why only one way makes sense)')
        elif len(scored) < 3 and not only:
            row('FAIL', 'approaches', f'scored against {len(scored)} requirement ID(s): at least 3 that separate them')
        if not re.search(r'\bPicked\b', '\n'.join(body['approaches compared'])):
            row('UNVERIFIED', 'approaches', 'no "Picked:" line yet: who picked, when and why')

    # decisions
    for name, columns in (('what you are deciding', (('recommendation', r'recommend'), ('consequence of the other way', r'other|instead'))),
                          ('decisions', (('person or "agent\'s call"', r'decided by|who'), ('consequence if wrong', r'wrong|other')))):
        got = 0
        for head, rs in tables(body[name]):
            idx = {k: column(head, p) for k, p in columns}
            if all(i is None for i in idx.values()):
                continue
            for r in rs:
                got += 1
                label = f'{"decision" if name == "decisions" else "point"} {r[0]}'
                for k, i in idx.items():
                    if i is None or r[i] == '':
                        row('FAIL', label, f'no {k}')
                if name == 'decisions' and re.search(r'\bto decide\b|\bopen\b', ' '.join(r[i] for i in idx.values() if i is not None), re.I):
                    row('UNVERIFIED', label, 'still open for the person')
        if not got and tier >= (2 if name != 'decisions' else 0) and body[name]:
            row('FAIL', name, 'no table with a recommendation and what happens the other way' if name != 'decisions'
                else 'no table of decisions with who decided and what happens if wrong')

    # engineering areas
    said = areas(text)
    if said is None:
        if tier >= 2:
            row('FAIL', 'engineering areas', 'no table that says for each area whether it applies (templates/design.md, section 10)')
    else:
        for name in said[1]:
            row('FAIL', 'engineering areas', f'"{name}" is not one of the areas{nearest(name, [a for a, _ in AREAS])}')
        for name, _ in AREAS:
            yes, why = said[0].get(name, ('', ''))
            if yes not in ('yes', 'no'):
                row('FAIL', f'area {name}'[:23], 'needs yes or no')
            elif yes == 'no' and why in NOTHING:
                row('FAIL', f'area {name}'[:23], 'no, but without a reason')

    # the whole text; the paragraph that explains the word UNVERIFIED is not a marked value
    whole = '\n'.join(top + [x for _, h, ls in parts for x in (h, *ls)])
    for i in sorted(set(ID.findall(whole)) - set(defined)):
        row('FAIL', i, 'used, but not in the requirements')
    left = re.findall(r'<[A-Za-z][^<>\n]{2,}>', whole)
    if left:
        row('FAIL', 'template text', f'{len(left)} left in, first {left[0]}')
    if no_estimate:
        row('UNVERIFIED', 'estimates', f'{len(no_estimate)} of {count} requirements have none yet: {", ".join(no_estimate[:8])}')
    marked = sum(len(OPEN.findall(ln)) for ln in whole.splitlines() if not ln.startswith(('**How to read', 'measured yet.')))
    if marked:
        row('UNVERIFIED', 'marked values', f'{marked} marked UNVERIFIED or TBD: name the ones that matter at approval')
    c = {k: sum(r['status'] == k for r in rows) for k in ('FAIL', 'UNVERIFIED')}
    return rows, c, count, tier


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('design', nargs='?', default='design/design.md')
    ap.add_argument('--json', action='store_true')
    ap.add_argument('--approve', action='store_true', help='record the approval of a person, tied to what the design says now')
    ap.add_argument('--by')
    ap.add_argument('--date', help='day of their yes (default today)')
    a = ap.parse_args(argv)
    try:
        text = Path(a.design).read_text(encoding='utf-8')
    except (OSError, UnicodeDecodeError) as e:
        print(f'design_check: bad input: {e}', file=sys.stderr)
        return 2
    rows, c, count, tier = check(text)
    if in_plugin(a.design):
        rows.insert(0, {'status': 'FAIL', 'where': 'place', 'message': "this is the plugin's own folder: move the design to the person's project folder"})
        c['FAIL'] += 1
    try:
        if a.approve:
            if not named_person(a.by):
                print('REFUSED  an approval needs --by <person, not the agent>', file=sys.stderr)
                return 2
            if c['FAIL'] or not status_line(text):
                print(f'REFUSED  the design is not complete: {c["FAIL"]} FAIL. Run design_check.py without --approve', file=sys.stderr)
                return 1
            print(approve(a.design, a.by, a.date or datetime.date.today().isoformat()))
            return 0
        ok, _, why = approval(a.design)
    except ValueError as e:
        print(f'design_check: bad input: {Path(a.design).parent / "policy.toml"}: {e}', file=sys.stderr)
        return 2
    if ok is False and 'changed since' in why:
        rows.append({'status': 'FAIL', 'where': 'approval', 'message': why})
        c['FAIL'] += 1
    if a.json:
        print(json.dumps({'rows': rows, 'counts': c, 'requirements': count, 'tier': f'T{tier}'}, indent=2))
    else:
        for r in rows:
            print(f"{r['status']:<11}{r['where']:<24}{r['message']}")
        print(f"design_check: {c['FAIL']} FAIL, {c['UNVERIFIED']} UNVERIFIED ({count} requirements, T{tier})")
    return 1 if c['FAIL'] else (3 if c['UNVERIFIED'] else 0)


if __name__ == '__main__':
    sys.exit(main())
