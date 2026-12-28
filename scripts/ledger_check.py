#!/usr/bin/env python3
"""ledger_check.py - keep the BOM, the design ledger, the models and the stress limits consistent.

Usage:
  python3 ledger_check.py --bom bom.csv [--ledger design/ledger.toml] [--policy design/policy.toml]
                          [--root DIR] [--json]

Needs Python 3.11+ (tomllib) and nothing else.

Checks
  BOM       quantity vs reference count, duplicate references, missing MPN, designator gaps,
            risk words (obsolete, NRND, EOL, optional, TBD, placeholder), DNP rows.
  Networks  series/parallel networks built from BOM values vs the ledger's intended value.
  Params    each ledger value vs the number every listed file actually uses (regex extraction).
            Assumptions without retire_by. Params without a source. bom_ref/mpn agreement.
  Evidence  a project file named in a source has to exist and hold the value; a report whose recorded inputs changed is STALE
            (evidence.py). The last line counts the kinds: measured, simulated, calculated, datasheet, assumed.
  Stress    applied/rated for each [stress.*] entry vs the derating profile in the policy.
  Names     a key that no check reads: a misspelled one would otherwise be left out without a word.
Levels: ERROR, WARN, STALE (run the analysis again).
Exit status: 0 = no errors, 1 = errors found, 2 = the inputs could not be read.
"""
import argparse, ast, csv, json, operator, re, sys
from collections import defaultdict
from pathlib import Path

try:
    import tomllib
except ModuleNotFoundError:  # Python < 3.11
    sys.exit("ledger_check.py needs Python 3.11+ (tomllib). Install a newer Python or `pip install tomli` and edit the import.")

sys.path.insert(0, str(Path(__file__).parent))
import evidence  # noqa: E402
from worksheet import sourced, unknown_keys  # noqa: E402

# SI prefixes, including RKM-style letters used in values like 4k7, 0R1, 2u2
SI = {'p': 1e-12, 'n': 1e-9, 'u': 1e-6, 'µ': 1e-6, 'μ': 1e-6, 'm': 1e-3, '': 1.0, 'R': 1.0, 'r': 1.0,
      'k': 1e3, 'K': 1e3, 'M': 1e6, 'G': 1e9}
RISK = re.compile(r'\b(obsolete|obsolescence|nrnd|eol|end[- ]of[- ]life|optional|tbd|placeholder|not recommended)\b', re.I)
UNIT = r'([Oo]hms?|OHMS?|Ω|F|H)'
VAL = re.compile(r'(?<![\w.])(\d+(?:\.\d+)?)\s*([pnuµμmkKMG]?)\s*' + UNIT + r'(?![A-Za-z])')
RKM = re.compile(r'(?<![\w.])(\d+)([pnuµμmkKMGRr])(\d+)\s*' + UNIT + r'?(?![A-Za-z])')

COLS = {
    'ref': ('Reference', 'References', 'Designator', 'Designators', 'Ref', 'RefDes', 'Refs'),
    'qty': ('Quantity', 'Qty', 'Qnty', 'Count'),
    'value': ('Value', 'Val'),
    'desc': ('Description', 'Comment', 'Desc'),
    'mpn': ('Manufacturer Part Number', 'MPN', 'Mfr Part Number', 'Manufacturer_Part_Number', 'Part Number', 'MFR PN'),
    'dnp': ('DNP', 'Do Not Populate', 'Populate', 'Fitted', 'Exclude from BOM'),
}

KEYS = {   # see worksheet.unknown_keys
    'params.*': 'value source tolerance retire_by used_in bom_ref mpn',
    'params.*.used_in': 'file pattern scale tolerance',
    'networks.*': 'refs topology param value tolerance',
    'stress.*': 'ref kind applied rated',
}


class Report:
    def __init__(self):
        self.items = []

    def error(self, check, msg):
        self.items.append({'level': 'ERROR', 'check': check, 'message': msg})

    def warn(self, check, msg):
        self.items.append({'level': 'WARN', 'check': check, 'message': msg})

    def stale(self, check, msg):
        self.items.append({'level': 'STALE', 'check': check, 'message': msg})

    @property
    def errors(self):
        return [i for i in self.items if i['level'] == 'ERROR']


R = Report()

_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
        ast.Pow: operator.pow, ast.USub: operator.neg, ast.UAdd: operator.pos}


def safe_number(text):
    """Evaluate a numeric literal or simple arithmetic (3.3/4096, 2e-9, 0.1/4). No names, no calls."""
    def ev(n):
        if isinstance(n, ast.Expression):
            return ev(n.body)
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)):
            return n.value
        if isinstance(n, ast.BinOp) and type(n.op) in _OPS:
            return _OPS[type(n.op)](ev(n.left), ev(n.right))
        if isinstance(n, ast.UnaryOp) and type(n.op) in _OPS:
            return _OPS[type(n.op)](ev(n.operand))
        raise ValueError('not a plain number')
    return float(ev(ast.parse(text.strip(), mode='eval')))


def unit_of(u, prefix=''):
    if u is None:
        return 'ohm' if prefix in ('R', 'r') else None
    return 'ohm' if u.lower().startswith('ohm') or u == 'Ω' else u


def parse_value(text, default_unit=None):
    """Return (value, unit) from strings like '4.7 Ohm', '2.2 uF', '4k7', '0R2', '100nF', '330 kOhm'."""
    text = text or ''
    m = RKM.search(text)
    if m:
        unit = unit_of(m.group(4), m.group(2)) or default_unit
        if unit:
            return float(f'{m.group(1)}.{m.group(3)}') * SI[m.group(2)], unit
    m = VAL.search(text)
    if m:
        return float(m.group(1)) * SI[m.group(2)], unit_of(m.group(3))
    m = re.fullmatch(r'\s*(\d+(?:\.\d+)?)\s*([pnuµμmkKMG]?)\s*', text)
    if m and default_unit:
        return float(m.group(1)) * SI[m.group(2)], default_unit
    return None


def default_unit_for(ref):
    p = re.match(r'[A-Za-z]+', ref)
    p = p.group(0).upper() if p else ''
    return {'R': 'ohm', 'RN': 'ohm', 'C': 'F', 'L': 'H', 'FB': None}.get(p)


def expand_refs(field):
    out = []
    for tok in re.split(r'[\s,;]+', (field or '').strip()):
        if not tok:
            continue
        m = re.fullmatch(r'([A-Za-z_]+)(\d+)-([A-Za-z_]+)?(\d+)', tok)
        if m:
            p, a, p2, b = m.group(1), int(m.group(2)), m.group(3) or m.group(1), int(m.group(4))
            if p2 != p or b < a:
                R.error('bom', f'cannot expand reference range "{tok}"')
                continue
            out += [f'{p}{i}' for i in range(a, b + 1)]
        else:
            out.append(tok)
    return out


def col(row, key):
    for name in COLS[key]:
        for k in row:
            if k and k.strip().lower() == name.lower():
                return (row[k] or '').strip()
    return ''


def is_dnp(row):
    v = col(row, 'dnp').lower()
    if re.fullmatch(r'0+', col(row, 'qty')):         # listed, none bought
        return True
    if not v:
        return bool(re.search(r'\b(dnp|dni|do not (populate|fit))\b', col(row, 'value') + ' ' + col(row, 'desc'), re.I))
    if v in ('populate', 'fitted'):
        return False
    return v in ('1', 'true', 'yes', 'y', 'x', 'dnp', 'excluded', 'no fit', 'not fitted') or v.startswith('dnp')


def load_bom(path, ignore_gaps=False):
    parts = {}
    with open(path, newline='', encoding='utf-8-sig') as f:
        sample = f.read(4096)
        f.seek(0)
        try:
            dialect = csv.Sniffer().sniff(sample, delimiters=',;\t')
        except csv.Error:
            dialect = csv.excel
        rows = list(csv.DictReader(f, dialect=dialect))
    if not rows or not any(col(rows[0], 'ref') or k for k in rows[0]):
        R.error('bom', f'{path}: no rows read')
        return parts
    if not any(col(r, 'ref') for r in rows):
        R.error('bom', f'{path}: no reference/designator column found (looked for {", ".join(COLS["ref"])})')
        return parts
    for i, row in enumerate(rows, start=2):
        refs = expand_refs(col(row, 'ref'))
        if not refs:
            continue
        qty, desc, mpn, value = col(row, 'qty'), col(row, 'desc'), col(row, 'mpn'), col(row, 'value')
        dnp = is_dnp(row)
        if qty and re.fullmatch(r'\d+', qty) and int(qty) not in (0, len(refs)):
            R.error('bom', f'line {i}: quantity {qty} but {len(refs)} references ({col(row, "ref")})')
        text = f'{value} {desc}'
        if RISK.search(text):
            R.warn('bom', f'line {i}: risk word in "{text.strip()}" ({",".join(refs)}): resolve before release')
        if not mpn and not dnp:
            R.error('bom', f'line {i}: no manufacturer part number for {",".join(refs)}')
        for r in refs:
            if r in parts:
                R.error('bom', f'reference {r} appears more than once (lines {parts[r]["line"]} and {i})')
            du = default_unit_for(r)
            val = parse_value(value, du) or parse_value(desc, du)
            parts[r] = dict(desc=desc, value_text=value, mpn=mpn, value=val, line=i, dnp=dnp)
    if not ignore_gaps:
        by_prefix = defaultdict(list)
        for r in parts:
            m = re.fullmatch(r'([A-Za-z_]+)(\d+)', r)
            if m:
                by_prefix[m.group(1)].append(int(m.group(2)))
        for p, nums in sorted(by_prefix.items()):
            missing = sorted(set(range(1, max(nums) + 1)) - set(nums))
            if missing and len(missing) <= 20:
                R.warn('bom', f'designator gap {p}: {", ".join(f"{p}{n}" for n in missing)}; '
                              'record each removal in the changelog')
            elif missing:
                R.warn('bom', f'designator gaps {p}: {len(missing)} missing; set ignore_designator_gaps in policy if normal')
    return parts


def network_value(parts, refs, topo, name):
    vals = []
    for r in refs:
        if r not in parts:
            R.error('network', f'{name}: {r} is not in the BOM')
            return None, None
        if parts[r]['dnp']:
            continue
        if not parts[r]['value']:
            R.error('network', f'{name}: no value could be read for {r} ("{parts[r]["value_text"] or parts[r]["desc"]}")')
            return None, None
        vals.append(parts[r]['value'])
    if not vals:
        R.error('network', f'{name}: every part is DNP')
        return None, None
    units = {u for _, u in vals}
    if len(units) > 1:
        R.error('network', f'{name}: mixed units {sorted(units)}')
        return None, None
    unit = units.pop()
    xs = [v for v, _ in vals]
    adds_in_series = unit != 'F'  # R and L add in series; C adds in parallel
    if topo == 'series':
        return (sum(xs) if adds_in_series else 1 / sum(1 / x for x in xs)), unit
    if topo == 'parallel':
        return (1 / sum(1 / x for x in xs) if adds_in_series else sum(xs)), unit
    R.error('network', f'{name}: unknown topology "{topo}" (use series or parallel)')
    return None, None


def close(a, b, tol):
    return abs(a - b) <= tol * max(abs(a), abs(b), 1e-30)


def check_ledger(L, parts, root):
    for what in unknown_keys(L, KEYS):
        R.error('ledger', what)
    params = L.get('params', {})
    for name, p in params.items():
        if 'value' not in p:
            R.error('param', f'{name}: no value')
        if not p.get('source'):
            R.error('param', f'{name}: no source (datasheet + page, calc, measurement, extracted, or "assumption")')
        elif str(p['source']).lower().startswith('assumption') and not p.get('retire_by'):
            R.warn('param', f'{name}: assumption with no retire_by (which stage replaces it with a real value?)')
        elif not sourced(p) and not str(p['source']).lower().startswith('assumption'):
            R.warn('param', f'{name}: "{p["source"]}" is not a source')
        bom_ref = p.get('bom_ref')
        if bom_ref and bom_ref not in parts:
            R.error('param', f'{name}: bom_ref {bom_ref} not in BOM')
        elif bom_ref and p.get('mpn') and p['mpn'] != parts[bom_ref]['mpn']:
            R.error('param', f'{name}: ledger assumes {bom_ref} = {p["mpn"]}, BOM has {parts[bom_ref]["mpn"]}')
        for use in p.get('used_in', []):
            f = Path(root) / use['file']
            if not f.exists():
                R.error('param', f'{name}: {use["file"]} not found under {root}')
                continue
            try:
                m = re.search(use['pattern'], f.read_text(encoding='utf-8', errors='replace'))
            except re.error as e:
                R.error('param', f'{name}: bad regex {use["pattern"]!r}: {e}')
                continue
            if not m or not m.groups():
                R.error('param', f'{name}: pattern {use["pattern"]!r} (with one capture group) not found in {use["file"]}')
                continue
            try:
                got = safe_number(m.group(1)) * use.get('scale', 1.0)
            except (ValueError, SyntaxError, ZeroDivisionError):
                R.error('param', f'{name}: "{m.group(1)}" in {use["file"]} is not a plain number or arithmetic')
                continue
            tol = use.get('tolerance', p.get('tolerance', 0.02))
            if 'value' in p and not close(got, p['value'], tol):
                R.error('param', f'{name}: {use["file"]} uses {got:.6g}, ledger says {p["value"]:.6g} '
                                 f'({100 * (got / p["value"] - 1):+.1f} %; source: {p.get("source")})')
    for name, n in L.get('networks', {}).items():
        refs = expand_refs(n['refs']) if isinstance(n.get('refs'), str) else n.get('refs', [])
        v, unit = network_value(parts, refs, n.get('topology', 'parallel'), name)
        if v is None:
            continue
        target = n.get('value', params.get(n.get('param', ''), {}).get('value'))
        tol = n.get('tolerance', 0.02)
        if target is None:
            R.warn('network', f'{name}: BOM builds {v:.6g} {unit}; no intended value in the ledger')
        elif not close(v, target, tol):
            R.error('network', f'{name}: BOM builds {v:.6g} {unit} from {",".join(refs)}, ledger intends '
                               f'{target:.6g} ({n.get("param", "value")}), {100 * (v / target - 1):+.1f} %')


def check_evidence(L, root):
    """One message for each file and problem, however many entries lean on it."""
    root = Path(root).resolve()
    root = root.parent if root.name == 'design' else root
    params, seen = L.get('params', {}), {}
    entries = [('param', name, p, [(name, p.get('value'), p.get('tolerance', 0.0))]) for name, p in params.items()]
    entries += [('stress', name, x, [(None, x.get('applied'), 0.0)]) for name, x in L.get('stress', {}).items()]
    for check, name, x, values in entries:
        if sourced(x):
            values = [(n, float(v), t) for n, v, t in values if isinstance(v, (int, float)) and v]
            for file, status, note in evidence.judge(x['source'], root, values, (), params):
                seen.setdefault((status, check, file, note), []).append(name)
    say = {'FAIL': R.error, 'UNVERIFIED': R.warn, 'STALE': R.stale}
    for (status, check, file, note), names in seen.items():
        say[status](check, f'{", ".join(names)}: {file} {note}')
    return evidence.kinds(x['source'] for _, _, x, _ in entries if x.get('source'))


def check_stress(L, policy, parts):
    entries = L.get('stress', {})
    if not entries:
        return
    if not policy:
        R.warn('stress', f'{len(entries)} stress entries but no --policy given; derating not checked')
        return
    profile_name = policy.get('project', {}).get('derating_profile', 'industrial')
    profile = policy.get('derating', {}).get(profile_name)
    if not profile:
        R.error('stress', f'policy has no [derating.{profile_name}] table')
        return
    for name, s in entries.items():
        ref = s.get('ref')
        if ref and ref not in parts:
            R.error('stress', f'{name}: {ref} not in BOM')
        if not sourced(s):
            R.warn('stress', f'{name}: no source for the applied value (analysis report, worksheet or measurement)')
        kind = s.get('kind')
        if kind == 'tj':
            limit, applied = profile.get('tj_max_c'), s.get('applied')
            if limit is None or applied is None:
                R.error('stress', f'{name}: needs ' + ('applied, the junction temperature in C' if applied is None else f'tj_max_c in [derating.{profile_name}]'))
            elif applied > limit:
                R.error('stress', f'{name}: Tj {applied} C exceeds {limit} C ({profile_name})')
            continue
        factor = profile.get(kind)
        if factor is None:
            R.error('stress', f'{name}: kind "{kind}" not in [derating.{profile_name}] ({", ".join(sorted(profile))})')
            continue
        applied, rated = s.get('applied'), s.get('rated')
        if not applied or not rated:
            R.error('stress', f'{name}: needs applied and rated')
            continue
        ratio = abs(applied) / abs(rated)
        if ratio > factor:
            R.error('stress', f'{name}: {ref or ""} at {ratio:.0%} of rating, {profile_name} limit {factor:.0%} '
                              f'(applied {applied:g}, rated {rated:g}; source: {s.get("source", "none")})')


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--bom', required=True)
    ap.add_argument('--ledger')
    ap.add_argument('--policy')
    ap.add_argument('--root', help='folder that used_in paths are relative to (default: the ledger folder)')
    ap.add_argument('--json', action='store_true', help='machine-readable output')
    a = ap.parse_args(argv)
    try:
        policy = tomllib.loads(Path(a.policy).read_text()) if a.policy else {}
        L = tomllib.loads(Path(a.ledger).read_text()) if a.ledger else {}
    except (OSError, tomllib.TOMLDecodeError) as e:
        print(f'cannot read input: {e}', file=sys.stderr)
        return 2
    try:
        parts = load_bom(a.bom, policy.get('bom', {}).get('ignore_designator_gaps', False))
    except OSError as e:
        print(f'cannot read BOM: {e}', file=sys.stderr)
        return 2
    kinds = ''
    if a.ledger:
        check_ledger(L, parts, a.root or str(Path(a.ledger).parent))
        kinds = check_evidence(L, a.root or Path(a.ledger).parent)
        check_stress(L, policy, parts)
    n_err, n_stale = len(R.errors), sum(i['level'] == 'STALE' for i in R.items)
    n_warn = len(R.items) - n_err - n_stale
    if a.json:
        print(json.dumps({'parts': len(parts), 'errors': n_err, 'warnings': n_warn, 'stale': n_stale, 'evidence': kinds, 'items': R.items}, indent=2))
    else:
        print(f'{len(parts)} references read from {a.bom}')
        for it in sorted(R.items, key=lambda i: i['level']):
            print(f'{it["level"]:<6} [{it["check"]}] {it["message"]}')
        if kinds:
            print(f'evidence: {kinds}')
        print(f'{n_err} error(s), {n_warn} warning(s)' + (f', {n_stale} STALE' if n_stale else ''))
    return 1 if n_err else 0


if __name__ == '__main__':
    sys.exit(main())
