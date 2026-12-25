"""design_check.py - is design/design.md complete enough for a person to decide from, and for an engineer to plan from?

    python3 design_check.py design/design.md [--json]

It reads the headings and tables of templates/design.md. The Status and Tier lines decide how much must be there:
T0 and T1 need requirements and decisions; T2 and T3 every section; T3 also start-up, stress and insulation tables.
  FAIL        a section is missing or empty; a requirement without a limit, a reason or a way to verify it; an ID used but never
              defined, or defined twice; approaches not scored against at least three requirements, or with an
              empty cell; a decision without who decided or what happens if it is wrong; template text left in;
              the file is inside this plugin's own folder (designs live in the person's project)
  UNVERIFIED  requirements with no estimate yet; decisions still open for the person; values marked UNVERIFIED or TBD
It checks that the page holds what a decision needs. Whether a number is right is for the builder check and the plan.
Exit codes: 0 all PASS, 1 any FAIL, 2 bad input, 3 only UNVERIFIED.
Python 3.11+, standard library only.
"""
import argparse
import json
import re
import sys
from pathlib import Path

SECTIONS = [     # (what to call it, heading pattern, from which tier)
    ('what you are deciding', r'deciding', 2), ('why this board', r'\bwhy\b', 2), ('requirements', r'requirements', 0),
    ('approaches compared', r'approaches', 2), ('how it behaves', r'behaves', 2), ('how each block works', r'block', 2),
    ('budgets', r'budget', 2), ('interfaces', r'interfaces', 2), ('risks', r'risks', 2), ('decisions', r'^\W*[\d.]*\s*decisions', 0),
]
T3_TABLES = [('start-up and shut-down', r'start-?up'), ('stress against derating', r'stress'), ('insulation and spacing', r'insulation')]
ID = re.compile(r'\b(REQ-[A-Z]*\d+[a-z]?)\b')
OPEN = re.compile(r'\b(UNVERIFIED|TBD|TBC|TODO)\b')
NOTHING = {'', '-', '--', '?', '...'}


def in_plugin(path):
    """Inside the plugin, templates and examples apart. Known by the plugin's own manifest, so a copy elsewhere counts too."""
    p = Path(path).resolve()
    root = next((d for d in p.parents if (d / '.claude-plugin' / 'plugin.json').exists() and (d / 'skills').is_dir()), None)
    return bool(root) and p.relative_to(root).parts[0] not in ('templates', 'examples', 'evals', 'scripts')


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
    if a.json:
        print(json.dumps({'rows': rows, 'counts': c, 'requirements': count, 'tier': f'T{tier}'}, indent=2))
    else:
        for r in rows:
            print(f"{r['status']:<11}{r['where']:<24}{r['message']}")
        print(f"design_check: {c['FAIL']} FAIL, {c['UNVERIFIED']} UNVERIFIED ({count} requirements, T{tier})")
    return 1 if c['FAIL'] else (3 if c['UNVERIFIED'] else 0)


if __name__ == '__main__':
    sys.exit(main())
