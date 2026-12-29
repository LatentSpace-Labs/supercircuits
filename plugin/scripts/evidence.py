"""evidence.py - is the evidence that a source names really there, does it hold the value, and is it still current?

    python3 evidence.py stamp analysis/reports/T4.md analysis/loop.py L:Vin_max_v L:Iout_max_a     record what a report was made from
    python3 evidence.py check analysis/reports/*.md                                               which reports are out of date
    (both: --root <project folder>, default the current folder)

A source is one line of text in the ledger or a worksheet. This module reads it, for every checker, and never takes its word:
  Kind       measured, simulated, calculated, datasheet, assumed, or "not said". From its first word (measurement: simulation:
             calc: analysis: extracted: datasheet: assumption:), else from what it names. Shown, not judged
  File       a project file that the source names has to exist
  Value      a report has to contain the number. 0.05 is found in "50 mOhm" and in "0.0500"; rounding to the printed digits is
             fine. Where the report writes "<name> = <number>", that number decides
  Inputs     a report that a calculation or simulation wrote records what it was made from, in one line:
                 Inputs recorded 2026-12-28: analysis/loop.py sha256 12ab34cd5678; L:Vin_max_v = 36.0
             If a file or a ledger value in it has changed since, the report is STALE: run the analysis again, then stamp it.
             Stamping a report without running the analysis again hides the change that the line is there to show.
A datasheet, a standard or a web page is outside the project: whether it says so is for the reviewer.
Exit codes: 0 current, 1 an input is missing or changed, 2 bad input, 3 a report has no recorded inputs.
Python 3.11+, standard library only.
"""
import argparse
import datetime
import hashlib
import math
import re
import sys
import tomllib
from pathlib import Path

KIND_WORDS = (     # the first that fits
    ('assumed', r'^\W*(assum|estimat|guess)'), ('measured', r'^\W*(measure|test\b)'), ('simulated', r'^\W*simulat'),
    ('calculated', r'^\W*(calc|analysis|extracted|hand\b)'), ('datasheet', r'^\W*(datasheet|standard)'),
    ('measured', r'\bmeasure[dm]|\bbench\b|\boscilloscope\b|(^|\s)test/'), ('simulated', r'spice\b|simulat|\.(cir|asc|raw)\b'),
    ('calculated', r'\bcalc|\banalysis\b|\bhand\b|\.py\b'),
    ('datasheet', r'datasheet|\brev\b|\bp\.? ?\d|\bpage\b|\btable\b|\bfig|\b(IEC|IPC|UL|EN|MIL|ISO|CISPR)\b'))
FILE = re.compile(r'(?<![\w/:.-])((?:[\w.-]+/)*[\w-][\w.-]*\.(?:md|csv|tsv|txt|log|json|toml|cir|asc|raw|py|ipynb|pdf|xlsx|html|s\dp|kicad_\w+))(?![\w/])')
TEXT = {'.md', '.csv', '.tsv', '.txt', '.log', '.json', '.html'}          # a result can be read in these; a script or model only makes one
ELSEWHERE = re.compile(r'\bdatasheet\b|\brev\b|\bp\.? ?\d|https?://', re.I)
SI = {'p': -12, 'n': -9, 'u': -6, 'µ': -6, 'μ': -6, 'm': -3, 'k': 3, 'K': 3, 'M': 6, 'G': 9}
NUMBER = r'(?<![\w.])[+-]?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?'
PREFIX = re.compile(r'(?<=[\d\s])([pnuµμmkKMG])(?=(?:V|A|W|Hz|[Oo]hm|OHM|Ω|F|H|s|C|J|S|T)\b)')
RECORD = re.compile(r'^Inputs recorded\b[^:\n]*:[ \t]*(.*)$', re.M)
PARAM = re.compile(r'L:([A-Za-z0-9_.-]+)')


def kind(source):
    return next((k for k, words in KIND_WORDS if re.search(words, str(source), re.I)), 'not said')


def kinds(sources):
    """'datasheet 3, simulated 1', in the order of KIND_WORDS"""
    got = [kind(x) for x in sources]
    return ', '.join(f'{k} {got.count(k)}' for k in ('measured', 'simulated', 'calculated', 'datasheet', 'assumed', 'not said') if k in got)


def project(path):
    """The project folder of a file in it: the one that holds design/, else the folder of the file."""
    p = Path(path).resolve()
    return next((d.parent for d in p.parents if d.name == 'design'), p.parent)


def cited(source):
    """Project files that a source names. A PDF or a spreadsheet without a folder is a document of somebody else, not a path."""
    found = FILE.findall(re.sub(r'https?://\S+', ' ', str(source)))
    return [f for f in dict.fromkeys(found) if '/' in f or not f.lower().endswith(('.pdf', '.xlsx', '.html'))]


def locate(name, root, *beside):
    root = Path(root).resolve()
    for base in (root, root / 'design', *beside):
        f = (Path(base) / name).resolve()
        if f.is_file() and f.is_relative_to(root):
            return f
    return None


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()[:12]


def fits(printed, value, exponent=0, tolerance=0.0):
    """Is the printed number this value? Exact, within the tolerance, or rounded to at least two digits."""
    x, scale = float(printed), 10.0 ** exponent
    if math.isclose(x * scale, value, rel_tol=max(tolerance, 1e-9)):
        return True
    mantissa, _, power = printed.lower().partition('e')
    digits = mantissa.lstrip('+-').replace('.', '').lstrip('0')
    step = 10.0 ** (int(power or 0) - len(mantissa.partition('.')[2])) * scale
    return len(digits) >= 2 and abs(x * scale - value) <= step * 0.5000001


def holds(text, value, name=None, tolerance=0.0):
    """True if the text has the value; False if it gives the name another number; None if the value is nowhere."""
    said = None
    for ln in text.splitlines():
        if ln.startswith('Inputs recorded'):
            continue
        powers = {0} | {SI[p] for p in PREFIX.findall(ln)} | ({-2} if '%' in ln else set())
        if name:
            for m in re.finditer(rf'(?<![\w.]){re.escape(name)}`?\s*[=:|]\s*({NUMBER})', ln):
                if any(fits(m[1], value, p, tolerance) for p in powers):
                    return True
                said = False
        if said is None and any(fits(n, value, p, tolerance) for n in re.findall(NUMBER, ln) for p in powers):
            said = True
    return said


def params(root):
    f = Path(root) / 'design' / 'ledger.toml'
    f = f if f.exists() else Path(root) / 'ledger.toml'
    return tomllib.loads(f.read_text(encoding='utf-8')).get('params', {}) if f.exists() else {}


def changes(text, root, ledger=None):
    """What differs from the inputs that a report recorded, one sentence each; None if it recorded none."""
    lines = RECORD.findall(text)
    if not lines:
        return None
    ledger = params(root) if ledger is None else ledger
    out = []
    for item in filter(None, (x.strip(' `.') for x in lines[-1].split(';'))):
        m = re.fullmatch(r'(\S+) sha256 ([0-9a-f]{12})', item)
        n = re.fullmatch(r'L:(\S+) = (\S+)', item)
        if m:
            f = locate(m[1], root)
            if f is None:
                out.append(f'{m[1]} is gone')
            elif digest(f) != m[2]:
                out.append(f'{m[1]} changed')
        elif n:
            now = ledger.get(n[1], {}).get('value')
            if now is None:
                out.append(f'{n[1]} is no longer in the ledger')
            elif str(now) != n[2]:
                out.append(f'{n[1]} was {n[2]}, is {now}')
        else:
            out.append(f'cannot read "{item}"')
    return out if any(x.strip() for x in lines[-1].split(';')) else None


def stamp(report, inputs, root='.', date=None):
    """Write the line that records what the report was made from; it replaces an earlier one."""
    root, report, ledger, items = Path(root), Path(report), None, []
    if not inputs:
        raise ValueError('name what the report was made from: files, and ledger values as L:<name>')
    for x in inputs:
        m = PARAM.fullmatch(str(x))
        if m:
            ledger = params(root) if ledger is None else ledger
            if 'value' not in ledger.get(m[1], {}):
                raise ValueError(f'{m[1]} is not in the ledger')
            items.append(f'L:{m[1]} = {ledger[m[1]]["value"]}')
            continue
        f = Path(x).resolve() if Path(x).is_absolute() else locate(x, root)
        if f is None or not f.is_file() or not f.is_relative_to(root.resolve()):
            raise ValueError(f'{x} is not a file of the project {root}')
        items.append(f'{f.relative_to(root.resolve()).as_posix()} sha256 {digest(f)}')
    line = f'Inputs recorded {date or datetime.date.today().isoformat()}: ' + '; '.join(items)
    text = RECORD.sub('', report.read_text(encoding='utf-8')).rstrip('\n')
    report.write_text(f'{text}\n\n{line}\n', encoding='utf-8')
    return line


def judge(source, root, values=(), beside=(), ledger=None):
    """[(file, status, sentence)] for what a source names in the project. values: [(name in the report or None, number, tolerance)].
    A report that is not there FAILs: somebody claims a result that nobody can read. Another file may still be on its way."""
    out, texts, how = [], [], kind(source)
    files = cited(source)
    for name in files:
        f = locate(name, root, *beside)
        if f is None:
            out.append((name, 'FAIL' if Path(name).suffix.lower() in TEXT else 'UNVERIFIED', 'does not exist in the project'))
            continue
        if f.suffix.lower() not in TEXT:
            continue
        text = f.read_text(encoding='utf-8', errors='replace')
        texts.append((name, text))
        old = changes(text, root, ledger)
        if old:
            out.append((name, 'STALE', f'{"; ".join(old)} since it was written: run it again'))
        elif old is None and how in ('calculated', 'simulated'):
            out.append((name, 'UNVERIFIED', 'does not record its inputs (evidence.py stamp)'))
    if any('exist' in note for _, _, note in out) or not files or ELSEWHERE.search(str(source)):
        return out
    if not texts:
        if how in ('calculated', 'simulated') and values and all(f.lower().endswith(('.py', '.cir', '.asc', '.ipynb')) for f in files):
            out.append((files[0], 'UNVERIFIED', 'makes the result and does not hold it: name the report'))
        return out
    lost = []
    for name, value, tolerance in values:
        found = [holds(t, value, name, tolerance) for _, t in texts]
        if True not in found:
            if False in found:
                out.append((texts[found.index(False)][0], 'FAIL', f'gives {name} another value than {value:g}'))
            else:
                lost.append(f'{name + " = " if name else ""}{value:g}')
    if lost:
        out.append((texts[0][0], 'UNVERIFIED', f'does not show {", ".join(lost)}' + (f', nor does {", ".join(n for n, _ in texts[1:])}' if texts[1:] else '')))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('cmd', choices=['stamp', 'check'])
    ap.add_argument('report')
    ap.add_argument('more', nargs='*', help='stamp: the inputs; check: more reports')
    ap.add_argument('--root', default='.')
    a = ap.parse_args(argv)
    try:
        if a.cmd == 'stamp':
            print(stamp(a.report, a.more, a.root))
            return 0
        code = 0
        for r in (a.report, *a.more):
            old = changes(Path(r).read_text(encoding='utf-8'), a.root)
            print(f'{"UNVERIFIED" if old is None else "STALE" if old else "current":<11}{r}: ' + ('no recorded inputs' if old is None else '; '.join(old) or 'inputs unchanged'))
            code = 1 if old else code or (3 if old is None else 0)
        return code
    except (OSError, ValueError) as e:
        print(f'evidence: bad input: {e}', file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
