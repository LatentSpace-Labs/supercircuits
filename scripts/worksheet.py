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
  Policy          limits come from design/policy.toml. An unknown key in the checker's section is bad input as well.

Exit codes of every checker: 0 all PASS, 1 any FAIL, 2 bad input, 3 only UNVERIFIED rows left.
Python 3.11+, standard library only.
"""
import argparse, difflib, json, math, sys, tomllib
from pathlib import Path

BAD_INPUT = (KeyError, ValueError, TypeError, AttributeError, IndexError, ZeroDivisionError, OSError)    # TOML errors are ValueErrors
PLACEHOLDER = ('placeholder', 'test placeholder', 'tbd', 'tbc', 'todo', 'memory', 'from memory', 'typical', 'nominal', 'assum',
               'estimate', 'guess', 'proposed', 'unknown', '?', '<')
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


def read(path, keys, ranges):
    d = tomllib.loads(Path(path).read_text(encoding='utf-8'))
    check_keys(d, keys)
    check_values(d, ranges)
    return d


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
    out += ['', f"{tool}: {c['FAIL']} FAIL, {c['UNVERIFIED']} UNVERIFIED, {c['PASS']} PASS"]
    return '\n'.join(out), c


def count(s):
    return {k: sum(r['status'] == k for r in s.rows) for k in ('PASS', 'FAIL', 'UNVERIFIED')}


def exit_code(c):
    return 1 if c['FAIL'] else (3 if c['UNVERIFIED'] else 0)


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
    except BAD_INPUT as e:
        return bad_input(tool, e)
    text, c = render(title, tool, d.get('name', Path(a.file).stem), s, note)
    print(as_json(s, c) if a.json else text)
    return exit_code(c)
