"""worksheet.py - what every worksheet checker shares: rows and their status, the policy file, sources, key names, the command line.

Not run by itself. The rules that all checkers follow live here, once:

  Missing value   never replaced by zero. The row is UNVERIFIED and names the key (Sheet.missing). A default that stands
                  in for a missing value is a row of its own, UNVERIFIED too (Sheet.assume).
  Source          a value from a datasheet, a standard or a measurement counts only with its source. A source that is empty
                  or starts with a word such as placeholder, TBD, memory, typical or estimate is none (sourced).
  Key names       a key that the checker does not read is bad input, with the nearest known name: a misspelled value would
                  otherwise be left out of the result without a word (check_keys). Free text goes into a TOML comment, or
                  into one of the keys in FREE, or a key ending in _source or _note.
  Values          a number that cannot be true is bad input: not finite, negative where nothing can be, or far outside what
                  its unit allows, which is nearly always a unit slip such as 4.7 for 4.7e-6 (check_values, UNITS).
  Ledger          "L:<name>" in place of a number takes it from design/ledger.toml, so it cannot differ from there. A name that is
                  not in the ledger is bad input. source = "L:<name>" takes over the source of that entry (resolve).
  Evidence        a project file that a source names has to exist, hold the values and be current (evidence.py, finish).
  Waivers         [[waive]] row, value, limit, by, date, reason: a named person accepts one open row as it is now. The row becomes
                  WAIVED. When its value or limit changes, the waiver no longer fits and the row is open again (waive).
  Policy          limits come from design/policy.toml. An unknown key in the checker's section is bad input as well.

Status of a row: PASS, FAIL, UNVERIFIED, STALE (evidence older than its inputs), WAIVED, NOT APPLICABLE; INFO is not a verdict.
Exit codes of every checker: 0 nothing open, 1 any FAIL, 2 bad input, 3 only UNVERIFIED or STALE rows left.
Python 3.11+, standard library only.
"""
import argparse, difflib, json, math, re, sys, tomllib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import evidence  # noqa: E402

BAD_INPUT = (KeyError, ValueError, TypeError, AttributeError, IndexError, ZeroDivisionError, OSError)    # TOML errors are ValueErrors
PLACEHOLDER = ('placeholder', 'test placeholder', 'tbd', 'tbc', 'todo', 'memory', 'from memory', 'typical', 'nominal', 'assum',
               'estimate', 'guess', 'proposed', 'unknown', '?', '<')
STATUSES = ('PASS', 'FAIL', 'UNVERIFIED', 'STALE', 'WAIVED', 'NOT APPLICABLE')
AGENT_NAMES = re.compile(r'\b(agent|subagent|ai|assistant|model|bot)\b|^\s*claude(\s+(code|opus|sonnet|haiku|fable).*)?\s*$', re.I)
WAIVER = ('row', 'value', 'limit', 'by', 'date', 'reason')
FREE = {'name', 'ref', 'part', 'mpn', 'unit', 'source', 'note', 'notes', 'comment', 'why'}

# What a number of each kind can be: (lowest, highest, unit). Wide on purpose: a value outside is wrong, a value inside is not proven.
# 0 passes in every kind, for "there is none". A number that a checker gives no kind only has to be finite and not negative.
UNITS = {
    'any': (-math.inf, math.inf, ''),
    'share': (0, 1, 'as a fraction of 1'),
    'percent': (0, 100, '%'),
    'celsius': (-100, 500, 'C'),
    'altitude': (-500, 20000, 'm'),
    'henry': (1e-13, 0.5, 'H'),
    'farad': (1e-16, 10, 'F'),
    'on-resistance': (1e-6, 60, 'ohm'),
    'pulse': (1e-13, 1, 's'),
    'switching': (1e3, 1e8, 'Hz'),
    'kelvin per watt': (1e-4, 5000, 'K/W'),
}


class Sheet:
    def __init__(self):
        self.rows = []

    def row(self, name, value, unit, limit=None, ok=None, note=''):
        status = 'INFO' if ok is None and limit is None else ('UNVERIFIED' if ok is None else ('PASS' if ok else 'FAIL'))
        self.rows.append({'row': name, 'value': value, 'unit': unit, 'limit': limit, 'status': status, 'note': note})

    def say(self, name, status, note, value=None, limit=None):
        self.rows.append({'row': name, 'value': value, 'unit': '', 'limit': limit, 'status': status, 'note': note})

    def missing(self, name, what):
        self.rows.append({'row': name, 'value': None, 'unit': '', 'limit': None, 'status': 'UNVERIFIED', 'note': f'needs {what}'})

    def assume(self, name, value, unit, note):
        """A default used in place of a value that the file does not give."""
        self.row(f'{name} (assumed)', value, unit, 'a value with a source', None, note)

    def need(self, name, table, keys):
        """True if the table has every key; otherwise the row is UNVERIFIED and names what is missing."""
        lacks = [k for k in keys if k not in table]
        if lacks:
            self.missing(name, ', '.join(lacks))
        return not lacks

    def unverify(self, first, why):
        """Rows from index first on do not count as passed."""
        for r in self.rows[first:]:
            if r['status'] == 'PASS':
                r['status'] = 'UNVERIFIED'
                r['note'] = (r['note'] + '; ' if r['note'] else '') + why

    def sources(self, entries):
        """One row for the parts of a worksheet that take their values from a datasheet: [(label, table), ...]."""
        lacks = [label for label, table in entries if not sourced(table)]
        if entries:
            self.row('sources', f'{len(entries) - len(lacks)} of {len(entries)}', '', 'every part names its source', None if lacks else True,
                     'no source: ' + ', '.join(lacks) + '; add source = "<MPN, datasheet revision, table or page>"' if lacks else '')


def rng(v):
    """[min, max] or a single number -> (min, max)."""
    if isinstance(v, (list, tuple)):
        return float(min(v)), float(max(v))
    return float(v), float(v)


def sourced(x, key='source'):
    """True if x[key] says something that can be looked up: a source, or how something was checked."""
    src = str(x.get(key, '')).strip().lower()
    return src not in ('', 'none', '-', 'n/a') and not src.startswith(PLACEHOLDER)


def named_person(by):
    return bool(by and str(by).strip()) and not AGENT_NAMES.search(str(by))


def tri(ok, *known):
    """PASS only when it fits and every value behind it has a source."""
    return False if not ok else (True if all(known) else None)


def nearest(key, known):
    hit = difflib.get_close_matches(key, sorted(known), 1, 0.6)
    return f' (did you mean {hit[0]}?)' if hit else ''


def unknown_keys(d, keys):
    """What is wrong with the names in a file, one sentence each. keys: {'': 'top level names', 'losses': '...', 'budget.term': '...', 'probe_type.*': '...'}; None allows any key in that table."""
    bad = []

    def walk(table, path):
        known = set(keys.get(path, '').split())
        below = {p[len(path) + 1 if path else 0:].split('.')[0] for p in keys if p and (not path or p.startswith(path + '.'))}
        for k, v in table.items():
            sub = f'{path}.{k}' if path else k
            at = next((p for p in (sub, f'{path}.*') if p in keys or any(q.startswith(f'{p}.') for q in keys)), None)
            if at is not None:
                if keys.get(at, '') is None:
                    continue
                for x in v if isinstance(v, list) else [v]:
                    if isinstance(x, dict):
                        walk(x, at)
                    else:
                        bad.append(f'{sub} must be a table')
            elif k not in known | FREE and not k.endswith(('_source', '_note')):
                bad.append(f'{sub} is not a key that this checker reads{nearest(k, known | below)}')
    walk(d, '')
    return bad


def check_keys(d, keys):
    bad = unknown_keys(d, keys)
    if bad:
        raise ValueError('; '.join(bad))


def wrong_values(d, ranges):
    """Numbers that cannot be true, one sentence each. ranges: {kind of UNITS: 'fsw inductor.l register.enum.* ...'}."""
    kind = {path: k for k, paths in ranges.items() for path in paths.split()}
    bad = []

    def walk(v, path):
        if isinstance(v, dict):
            for k, x in v.items():
                walk(x, f'{path}.{k}' if path else k)
        elif isinstance(v, list):
            for x in v:
                walk(x, path)
        elif not isinstance(v, bool):
            known = kind.get(path) or kind.get(path.rpartition('.')[0] + '.*')
            try:
                n = float(v) if known or not isinstance(v, str) else None
            except (TypeError, ValueError):
                n = None                    # words, or a date
            if n is None:
                return
            lo, hi, unit = UNITS[known] if known else (0, math.inf, '')
            if not math.isfinite(n):
                bad.append(f'{path} = {v} is not a finite number')
            elif n < 0 <= lo:
                bad.append(f'{path} = {v} cannot be negative')
            elif n and not lo <= n <= hi:
                bad.append(f'{path} = {v} is outside {lo:g} to {hi:g} {unit}'.rstrip() + ': check the value and its unit')
    walk(d, '')
    return bad


def check_values(d, ranges):
    bad = wrong_values(d, ranges)
    if bad:
        raise ValueError('; '.join(bad))


class Worksheet(dict):
    """The tables of a file, with ledger names replaced by their values. path, used: {ledger name: entry}, waivers."""


def ledger_of(path):
    """(file, its [params]) of the project a worksheet belongs to; (None, {}) if it has none."""
    here = Path(path).resolve().parent
    for d in (here, evidence.project(path) / 'design', evidence.project(path)):
        if (d / 'ledger.toml').is_file():
            return d / 'ledger.toml', tomllib.loads((d / 'ledger.toml').read_text(encoding='utf-8')).get('params', {})
    return None, {}


def resolve(d, path):
    """Replaces every "L:<name>" in place; returns the entries that were used."""
    used, file, params = {}, None, None

    def look(x, key):
        nonlocal file, params
        m = evidence.PARAM.fullmatch(x.strip()) if isinstance(x, str) else None
        if not m:
            return walk(x) if isinstance(x, (dict, list)) else x
        if params is None:
            file, params = ledger_of(path)
        if file is None:
            raise ValueError(f'{key} = "{x}", but the project has no design/ledger.toml')
        if m[1] not in params or 'value' not in params[m[1]]:
            raise ValueError(f'{key} = "{x}": {m[1]} is not a value in {file.name}{nearest(m[1], params)}')
        used[m[1]] = params[m[1]]
        return params[m[1]].get('source', '') if key == 'source' or key.endswith('_source') else params[m[1]]['value']

    def walk(x):
        for k in x if isinstance(x, dict) else range(len(x)):
            x[k] = look(x[k], str(k))
        return x
    walk(d)
    return used


def read(path, keys, ranges):
    d = Worksheet(tomllib.loads(Path(path).read_text(encoding='utf-8')))
    d.path, d.waivers = Path(path), d.pop('waive', [])
    d.used = resolve(d, path)
    check_keys(d, keys)
    check_values(d, ranges)
    return d


def claims(d):
    """[(label, source, [(None, number, 0)])] of every table: what each source is there to prove."""
    out = []

    def numbers(v):
        return [float(x) for x in (v if isinstance(v, list) else [v]) if isinstance(x, (int, float)) and not isinstance(x, bool) and x]

    def walk(t, label):
        for k, v in t.items():
            if k == 'source' or k.endswith('_source'):
                stem = k.removesuffix('source').strip('_')
                mine = {j: x for j, x in t.items() if (stem in j.split('_') or j.startswith(stem) if stem else f'{j}_source' not in t)}
                out.append((f'{label}.{stem}'.strip('.') or 'file', str(v), [(None, n, 0.0) for j, x in mine.items() if j != k for n in numbers(x)]))
            for i, x in enumerate(v if isinstance(v, list) else [v]):
                if isinstance(x, dict):
                    own = str(x.get('name') or x.get('ref') or (i + 1 if isinstance(v, list) and len(v) > 1 else ''))
                    walk(x, ' '.join(filter(None, (f'{label}.{k}'.strip('.'), own))))
    walk(d, '')
    return out


def finish(s, d):
    """Rows that every worksheet gets after its own: the ledger values, the evidence behind its sources, and its waivers."""
    if d.used:
        weak = [k for k, p in d.used.items() if not sourced(p)]
        s.row('ledger values', f'{len(d.used)} used', '', 'each has a source in the ledger', None if weak else True, 'no source yet: ' + ', '.join(weak) if weak else '')
    root, found = evidence.project(d.path), [c for c in claims(d) if sourced({'source': c[1]})]
    kinds = evidence.kinds(src for _, src, _ in claims(d) if sourced({'source': src}) or evidence.kind(src) == 'assumed')
    if kinds:
        s.row('evidence', kinds, '')
    entries = ledger_of(d.path)[1] if any(evidence.cited(src) for _, src, _ in found) else {}
    files = {}                                       # one row per file, however many values lean on it
    for label, src, values in found:
        for file, status, note in evidence.judge(src, root, values, (d.path.resolve().parent,), entries):
            files.setdefault(file, {}).setdefault((status, note + (f' ({label})' if note.startswith('does not show') else '')))
    for file, said in files.items():
        s.say(f'evidence: {file}', min((x for x, _ in said), key=('FAIL', 'STALE', 'UNVERIFIED').index), '; '.join(n for _, n in said))
    waive(s, d.waivers)


def shown(v):
    return '' if v is None else str(v)


def signed(by, date, reason):
    return named_person(by) and bool(re.fullmatch(r'\d{4}-\d{2}-\d{2}', str(date))) and bool(str(reason).strip())


def accept(r, by, date, reason):
    r['note'] = f'{r["status"]}, accepted by {by} on {date}: {reason}' + (f' ({r["note"]})' if r['note'] else '')
    r['status'] = 'WAIVED'


def waive(s, waivers):
    """Turns open rows into WAIVED where a named person accepted exactly this row: this value against this limit."""
    for w in waivers:
        lacks = [k for k in WAIVER if k not in w and k not in ('value', 'limit')] + [f'{k} (not a key)' for k in w if k not in WAIVER]
        if lacks:
            raise ValueError(f'waive {w.get("row", "?")}: needs row, value, limit, by, date and reason; check {", ".join(lacks)}')
        name = f'waiver: {w["row"]}'
        rows = [r for r in s.rows if r['row'] == w['row'] and r['status'] in ('FAIL', 'UNVERIFIED', 'STALE')]
        if not signed(w['by'], w['date'], w['reason']):
            s.say(name, 'UNVERIFIED', 'needs the name of a person, a date and a reason')
        elif not rows:
            s.say(name, 'UNVERIFIED', 'no open row has this name: remove the waiver')
        else:
            for r in rows:
                was, now = ([shown(x.get(k)) for k in ('value', 'limit')] for x in (w, r))
                if was == now:
                    accept(r, w['by'], w['date'], w['reason'])
                else:
                    s.say(name, 'UNVERIFIED', f'{w["by"]} accepted value "{was[0]}", limit "{was[1]}"; the row now has "{now[0]}", "{now[1]}": ask again')


def load_policy(path, section, defaults, derating=None):
    """(limits, sentence). derating: {limit: its key in the project's [derating.<profile>]}, overruled by the checker's own section."""
    p = dict(defaults)
    if not path:
        return p, 'defaults (no policy file)'
    data = tomllib.loads(Path(path).read_text(encoding='utf-8'))
    note = f'{path}'
    if derating:
        name = data.get('project', {}).get('derating_profile', 'industrial')
        if name not in data.get('derating', {name: {}}):
            raise ValueError(f'{path}: no [derating.{name}] table')
        profile = data.get('derating', {}).get(name, {})
        p.update({k: profile[key] for k, key in derating.items() if key in profile})
        note += f' (profile {name})'
        lacks = [k for k, key in derating.items() if key not in profile and k not in data.get(section, {})]
        if lacks:
            note += f'; not in it, built-in default used: {", ".join(f"{k} {p[k]:g}" for k in lacks)}'
    own = data.get(section, {})
    wrong = [f'[{section}] {k} is not a limit that the checker reads{nearest(k, defaults)}' for k in own if k not in defaults]
    if wrong:
        raise ValueError(f'{path}: ' + '; '.join(wrong))
    p.update(own)
    return p, note


def render(title, tool, name, s, policy_note):
    out = [f'# {title}: {name}', f'Policy: {policy_note}', '', '| Row | Value | Unit | Limit | Status | Note |', '|---|---|---|---|---|---|']
    for r in s.rows:
        v = '' if r['value'] is None else r['value']
        out.append(f"| {r['row']} | {v} | {r['unit']} | {r['limit'] or ''} | {r['status']} | {r['note']} |")
    c = count(s)
    out += ['', f'{tool}: {tally(c)}']
    return '\n'.join(out), c


def count(s):
    return {k: sum(r['status'] == k for r in s.rows) for k in STATUSES}


def tally(c):
    return ', '.join([f'{c[k]} {k}' for k in ('FAIL', 'UNVERIFIED', 'PASS')] + [f'{c[k]} {k}' for k in STATUSES[3:] if c.get(k)])


def exit_code(c):
    return 1 if c['FAIL'] else (3 if c['UNVERIFIED'] or c.get('STALE') else 0)


def bad_input(tool, e):
    """Says what is wrong with the file and returns the exit code for it."""
    print(f'{tool}: bad input: {e if type(e) is ValueError else repr(e)}', file=sys.stderr)
    return 2


def as_json(s, c):
    return json.dumps({'rows': s.rows, 'counts': c}, indent=1)


def run(tool, title, about, keys, ranges, policy, load, check, argv=None):
    """The command line of a checker without options of its own. policy is the module's dict of limits, filled in place."""
    ap = argparse.ArgumentParser(prog=f'{tool}.py', description=about.split('\n')[0])
    ap.add_argument('file')
    ap.add_argument('--policy')
    ap.add_argument('--json', action='store_true')
    a = ap.parse_args(argv)
    try:
        limits, note = load(a.policy)
        policy.update(limits)
        d = read(a.file, keys, ranges)
        s = check(d)
        finish(s, d)
    except BAD_INPUT as e:
        return bad_input(tool, e)
    text, c = render(title, tool, d.get('name', Path(a.file).stem), s, note)
    print(as_json(s, c) if a.json else text)
    return exit_code(c)
