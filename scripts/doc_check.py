"""doc_check.py - keep design documents (theory of operation, ICD, design description, CDRL
deliverables) tied to the engineering record they describe.

A document never holds a number of its own. Each number carries a citation tag in the text:
    [REQ-P3]                     a requirement ID in design/design.md (older projects: design/spec.md)
    [L:R_sense]                  a parameter in design/ledger.toml; the number before it must match
    [A:analysis/reports/T3.md]   an analysis report (A:) or test record (T:) file in the project
    [DS:EXA1110 rev B p.4]       a datasheet, with its revision and page or table
    [D:design/interfaces.toml]   any other design file (D:)
Front matter (lines before the first heading, or the first 15 lines) may give
    Design revision: B            Baseline: <saved revision, or git tag, that the document describes>

    python3 doc_check.py check docs/theory-of-operation.md [--root .] [--json]
    python3 doc_check.py register [docs/*.md ...] [--root .] [--since <revision or git ref>]

check rows:
  FAIL        a tag that does not resolve; a number before an [L:] tag that differs from the ledger
              by more than the parameter's tolerance (default 1 %); a source file changed since the
              document's Baseline (the document is stale)
  UNVERIFIED  numbers with units and no tag in the same sentence; TBD/TODO/[inferred] markers;
              [DS:] tags without a revision or page; a cited report that itself shows FAIL;
              no Baseline line
  PASS        the rest, counted
register prints which documents cite each source; with --since, which documents must be
reissued because a source they cite changed since that revision.
Exit codes: 0 all PASS, 1 any FAIL, 2 bad input, 3 only UNVERIFIED.
Python 3.11+, standard library only.
"""
import argparse
import json
import re
import sys
import tomllib
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import rev_tool  # noqa: E402

TAG = re.compile(r'\[(REQ-[A-Za-z0-9_.-]+|L:[A-Za-z0-9_.-]+|A:[^\]\s]+|T:[^\]\s]+|D:[^\]\s]+|DS:[^\]]+)\]')
UNITS = r'(?:V|A|W|Hz|ohm|Ohm|Ω|F|H|s|C|°C|K|dB|dBuV|dBµV|%|bit|bps|baud|m|mm|mil|oz|J|Wb|T|S|VA)'
NUM_UNIT = re.compile(r'(?<![\w.\-/])([+-]?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)\s?([fpnuµmkKMG]?)(' + UNITS + r')\b')
PLACEHOLDER = re.compile(r'\b(TBD|TBC|TODO|XXX)\b|\[inferred\]', re.I)
DS_OK = re.compile(r'\b(rev(ision)?\.?\s*\w+|p\.?\s*\d+|page\s*\d+|table\s*\d+|fig(ure)?\.?\s*\d+)', re.I)
REPORT_FAIL = re.compile(r'\b[1-9]\d*\s+FAIL\b|\bverdict:?\s*FAIL\b|\|\s*FAIL\s*\|', re.I)
SENTENCE = re.compile(r'(?<=[.;:!?])\s+(?=[A-Z(])|\s*\|\s*')   # sentences, and table cells
PREFIX = {'f': 1e-15, 'p': 1e-12, 'n': 1e-9, 'u': 1e-6, 'µ': 1e-6, 'm': 1e-3, '': 1.0, 'k': 1e3, 'K': 1e3, 'M': 1e6, 'G': 1e9}


def requirements_file(root):
    """design/spec.md in projects that have one, else design/design.md"""
    return 'design/spec.md' if (root / 'design' / 'spec.md').exists() else 'design/design.md'


def load_sources(root):
    spec = root / requirements_file(root)
    reqs = set(re.findall(r'\b(REQ-[A-Za-z0-9_.-]*[A-Za-z0-9])', spec.read_text())) if spec.exists() else set()
    led = root / 'design' / 'ledger.toml'
    params = tomllib.loads(led.read_text()).get('params', {}) if led.exists() else {}
    return reqs, params


def body_lines(text):
    """Yield (line number, text) outside code fences and HTML comments."""
    fence = comment = False
    for n, line in enumerate(text.splitlines(), 1):
        s = line.strip()
        if s.startswith('```'):
            fence = not fence
            continue
        if '<!--' in s:
            comment = '-->' not in s
            continue
        if comment:
            comment = '-->' not in s
            continue
        if not fence:
            yield n, line


def front(text):
    out = {}
    for line in text.splitlines()[:15]:
        m = re.match(r'^\s*\**(Design revision|Baseline|Document|Revision)\**\s*:\s*(.+?)\s*$', line, re.I)
        if m:
            out[m.group(1).lower()] = m.group(2).strip('* ')
    return out


def changed_since(root, ref, paths):
    """Which of paths changed since a saved revision (or a git ref, in a project that uses git); None: no such one"""
    if not rev_tool.uses_git(root):
        return rev_tool.changed_since(root, ref, paths)
    git = rev_tool.git
    code, out = git(root, 'diff', '--name-only', ref, '--', *paths)
    if code != 0:
        return None
    code2, out2 = git(root, 'status', '--porcelain', '--', *paths)
    names = set(out.splitlines()) | {ln[3:] for ln in out2.splitlines() if len(ln) > 3}
    return sorted(n for n in names if n)


def tag_path(tag):
    kind, _, rest = tag.partition(':')
    return rest if kind in ('A', 'T', 'D') else None


def check(doc, root):
    text = doc.read_text()
    reqs, params = load_sources(root)
    rows = []

    def row(status, where, msg):
        rows.append({'status': status, 'where': where, 'message': msg})

    cited_files = set()
    untraced, placeholders, tags_ok = [], 0, 0
    for n, line in body_lines(text):
        if line.lstrip().startswith('#'):
            continue
        for m in PLACEHOLDER.finditer(line):
            placeholders += 1
            if placeholders <= 5:
                row('UNVERIFIED', f'line {n}', f'placeholder "{m.group(0)}": {line.strip()[:80]}')
        for part in SENTENCE.split(line):
            tags = TAG.findall(part)
            for t in tags:
                if t.startswith('REQ-'):
                    if t in reqs:
                        tags_ok += 1
                    else:
                        row('FAIL', f'line {n}', f'[{t}] is not in {requirements_file(root)}')
                elif t.startswith('L:'):
                    name = t[2:]
                    p = params.get(name)
                    if not p or 'value' not in p:
                        row('FAIL', f'line {n}', f'[{t}] is not a parameter with a value in design/ledger.toml')
                        continue
                    before = part[:part.index('[' + t + ']')]
                    nums = list(NUM_UNIT.finditer(before))
                    if not nums:
                        bare = re.findall(r'([+-]?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)\s*$', before.strip())
                        val = float(bare[0]) if bare else None
                    else:
                        g = nums[-1]
                        val = float(g.group(1)) * PREFIX[g.group(2)]
                        if g.group(3) == '%':
                            val = float(g.group(1)) / 100 if abs(float(p['value'])) < 1 else float(g.group(1))
                    if val is None:
                        tags_ok += 1                         # cites the parameter without restating it
                        continue
                    ref = float(p['value'])
                    tol = max(float(p.get('tolerance', 0.01)), 1e-9)
                    if ref == 0 and val != 0 or ref != 0 and abs(val - ref) / abs(ref) > tol:
                        row('FAIL', f'line {n}', f'{val:g} before [{t}] but the ledger says {ref:g} '
                                                 f'(source: {p.get("source", "?")})')
                    else:
                        tags_ok += 1
                elif t.startswith('DS:'):
                    if DS_OK.search(t):
                        tags_ok += 1
                    else:
                        row('UNVERIFIED', f'line {n}', f'[{t}] needs the datasheet revision and page or table')
                else:
                    path = tag_path(t)
                    f = root / path
                    if not f.exists():
                        row('FAIL', f'line {n}', f'[{t}] file not found')
                        continue
                    cited_files.add(path)
                    if t.startswith(('A:', 'T:')) and REPORT_FAIL.search(f.read_text(errors='replace')) \
                            and not re.search(r'\b(fail|fails|failed|open|not met)\b', part, re.I):
                        row('UNVERIFIED', f'line {n}', f'[{t}] shows FAIL, but the text does not say so')
                    else:
                        tags_ok += 1
            if not tags:
                for m in NUM_UNIT.finditer(part):
                    if m.group(3) == '%' and not re.search(r'\d', part.replace(m.group(0), '')):
                        continue
                    untraced.append((n, m.group(0).strip(), part.strip()[:70]))
    if untraced:
        ex = '; '.join(f'line {n}: "{v}"' for n, v, _ in untraced[:5])
        row('UNVERIFIED', 'body', f'{len(untraced)} number(s) with units and no citation tag ({ex})')
    if placeholders > 5:
        row('UNVERIFIED', 'body', f'{placeholders} placeholders in total')

    fm = front(text)
    base = fm.get('baseline')
    sources = [requirements_file(root), 'design/ledger.toml', *sorted(cited_files)]
    sources = [s for s in sources if (root / s).exists()]
    if not base:
        row('UNVERIFIED', 'front matter', 'no "Baseline:" line naming the saved revision, git tag or commit it describes')
    else:
        ch = changed_since(root, base, sources)
        if ch is None:
            row('FAIL', 'front matter', f'Baseline {base} is not a saved revision (rev_tool.py list), or not a git ref')
        elif ch:
            row('FAIL', 'front matter', f'stale: changed since {base}: {", ".join(ch)}; re-check and reissue')
        else:
            tags_ok += 1
    if not fm.get('design revision'):
        row('UNVERIFIED', 'front matter', 'no "Design revision:" line')
    c = {k: sum(r['status'] == k for r in rows) for k in ('FAIL', 'UNVERIFIED')}
    c['PASS'] = tags_ok
    return rows, c


def register(docs, root, since=None):
    by_src = {}
    for d in docs:
        text = '\n'.join(line for _, line in body_lines(d.read_text()))   # not comments or code
        for t in set(TAG.findall(text)):
            if t.startswith('L:'):
                src = 'design/ledger.toml'
            elif t.startswith('REQ-'):
                src = requirements_file(root)
            elif t.startswith('DS:'):
                src = 'datasheet: ' + t[3:].split(' rev')[0].split(' p.')[0].strip()
            else:
                src = tag_path(t)
            by_src.setdefault(src, set()).add(str(d.relative_to(root)) if d.is_relative_to(root) else str(d))
    out = {'sources': {k: sorted(v) for k, v in sorted(by_src.items())}}
    if since:
        files = [s for s in by_src if not s.startswith('datasheet: ')]
        ch = changed_since(root, since, files) if files else []
        if ch is None:
            raise ValueError(f'{since} is not a saved revision or git ref')
        out['changed'] = ch
        out['reissue'] = sorted({d for s in ch for d in by_src.get(s, ())})
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('cmd', choices=['check', 'register'])
    ap.add_argument('docs', nargs='*')
    ap.add_argument('--root', default='.')
    ap.add_argument('--since')
    ap.add_argument('--json', action='store_true')
    a = ap.parse_args(argv)
    root = Path(a.root).resolve()
    docs = [Path(d).resolve() if Path(d).is_absolute() else (Path.cwd() / d).resolve() for d in a.docs]
    if a.cmd == 'register' and not docs:
        docs = sorted((root / 'docs').rglob('*.md'))
    missing = [str(d) for d in docs if not d.is_file()]
    if missing or (a.cmd == 'check' and len(docs) != 1):
        print(f'doc_check: bad input: {"missing " + ", ".join(missing) if missing else "check takes one document"}',
              file=sys.stderr)
        return 2
    if a.cmd == 'register':
        try:
            r = register(docs, root, a.since)
        except ValueError as e:
            print(f'doc_check: bad input: {e}', file=sys.stderr)
            return 2
        if a.json:
            print(json.dumps(r, indent=2))
        else:
            for s, ds in r['sources'].items():
                print(f'{s}\n    ' + '\n    '.join(ds))
            if a.since:
                print(f"\nchanged since {a.since}: {', '.join(r['changed']) or 'nothing'}")
                print(f"reissue: {', '.join(r['reissue']) or 'none'}")
        return 0
    try:
        rows, c = check(docs[0], root)
    except (tomllib.TOMLDecodeError, OSError) as e:
        print(f'doc_check: bad input: {e}', file=sys.stderr)
        return 2
    if a.json:
        print(json.dumps({'rows': rows, 'counts': c}, indent=2))
    else:
        for r in rows:
            print(f"{r['status']:<11}{r['where']:<14}{r['message']}")
        print(f"doc_check: {c['FAIL']} FAIL, {c['UNVERIFIED']} UNVERIFIED, {c['PASS']} PASS")
    return 1 if c['FAIL'] else (3 if c['UNVERIFIED'] else 0)


if __name__ == '__main__':
    sys.exit(main())
