#!/usr/bin/env python3
"""fixture_run.py - test one board in its fixture, from the steps in design/fixture.toml.

    python3 <plugin>/scripts/fixture_run.py design/fixture.toml --serial 0042 --simulate          # no instruments: reads the predicted values
    python3 <plugin>/scripts/fixture_run.py design/fixture.toml --serial 0042 [--operator AB]     # real instruments, through PyVISA

Each step sends its `do` commands, waits, reads, compares with its limits, and writes a line. The first failed step ends the test
unless the step says go_on = true. However the test ends, also by Ctrl-C or a lost instrument, every instrument gets its `off` commands.
Results go to test/results/<serial>-<time>.csv, one file per run, never overwritten.

A real run needs fixture_check.py check without FAIL or UNVERIFIED, and [proven] in the file: who showed, with a good board and
with faults put in on purpose, that the fixture tells them apart. --engineering runs without these, and the record says so.
The program is no safety device: interlock, emergency stop and current limits must work without it.
Exit code: 0 board passed, 1 board failed, 2 test not run or broken off (the board is neither).
Python 3.11+; a real run also needs pyvisa.
"""
import argparse, csv, math, re, sys, time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import fixture_check  # noqa: E402
import worksheet  # noqa: E402


class Simulated:
    """Answers each reading with the step's prediction. It shows that the sequence runs, nothing about a board."""
    def __init__(self, name):
        self.name, self.sent = name, []

    def write(self, cmd):
        self.sent.append(cmd)

    def close(self):
        pass


def connect(tools, simulate):
    if simulate:
        return {t['name']: Simulated(t['name']) for t in tools}
    import pyvisa
    rm, got = pyvisa.ResourceManager(), {}
    try:
        for t in tools:
            got[t['name']] = rm.open_resource(t['visa'])
            got[t['name']].timeout = int(1000 * t.get('timeout', 5))
    except Exception:
        for dev in got.values():
            dev.close()
        raise
    return got


def switch_off(tools, devices):
    """Every off command to every instrument, whatever fails on the way."""
    trouble = []
    for t in tools:
        for cmd in t.get('off', []):
            try:
                devices[t['name']].write(cmd)
            except Exception as e:
                trouble.append(f'{t["name"]} did not take "{cmd}": {e}')
    return trouble


def one_step(st, devices, simulate, ask):
    """Returns (reading, passed)."""
    for name, cmd in st.get('do', []):
        devices[name].write(cmd)
    if not simulate:
        time.sleep(float(st.get('wait', 0)))
    if 'ask' in st:
        a = 'y' if simulate else ask(f'{st["name"]}: {st["ask"]} [y/n] ').strip().lower()
        return a, a in ('y', 'yes')
    if 'read' not in st:
        return '', True
    name, cmd = st['read']
    if simulate:
        value = float(st['expect'])
    else:
        value = float(devices[name].query(cmd).strip().split(',')[0]) * float(st.get('scale', 1))
    lo, hi = map(float, st['limits'])
    return value, not math.isnan(value) and lo <= value <= hi


def run(d, serial, simulate=False, ask=input, say=print, devices=None):
    """Returns (rows, verdict, trouble). verdict: PASS, FAIL or BROKEN OFF."""
    tools, rows, verdict = d.get('instrument', []), [], 'PASS'
    devices = devices if devices is not None else connect(tools, simulate)
    try:
        for st in d['step']:
            value, ok = one_step(st, devices, simulate, ask)
            lim = st.get('limits', ['', ''])
            rows.append([st['name'], value, st.get('unit', ''), lim[0], lim[1], 'PASS' if ok else 'FAIL'])
            say(f'{"PASS" if ok else "FAIL"}  {st["name"]}  {value} {st.get("unit", "")}' + ('' if ok else f'   looks for: {st.get("finds", "")}'))
            if not ok:
                verdict = 'FAIL'
                if not st.get('go_on'):
                    break
    except (Exception, KeyboardInterrupt) as e:
        verdict = 'BROKEN OFF'
        rows.append([d['step'][len(rows)]['name'], '', '', '', '', f'BROKEN OFF: {e!r}'])
    finally:
        trouble = switch_off(tools, devices)
        for dev in devices.values():
            try:
                dev.close()
            except Exception as e:
                trouble.append(f'closing: {e}')
    return rows, verdict, trouble


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('file')
    ap.add_argument('--serial', required=True)
    ap.add_argument('--operator', default='')
    ap.add_argument('--policy')
    ap.add_argument('--simulate', action='store_true')
    ap.add_argument('--engineering', action='store_true')
    ap.add_argument('--out', default='test/results')
    a = ap.parse_args(argv)
    if not re.fullmatch(r'[\w.-]+', a.serial):
        print('fixture_run: serial: letters, digits, dot, dash and underscore only', file=sys.stderr)
        return 2
    try:
        d = worksheet.read(a.file, fixture_check.KEYS, fixture_check.RANGES)
        fixture_check.P.update(fixture_check.load_policy(a.policy)[0])
        _, s = fixture_check.check(d, Path(a.file).resolve().parent)
        worksheet.finish(s, d)
        for st in d['step']:
            if 'read' in st and ('limits' not in st or a.simulate and 'expect' not in st):
                raise ValueError(f'step {st["name"]}: a reading needs limits, and expect to simulate')
        used = {n for st in d['step'] for n in [c[0] for c in st.get('do', [])] + ([st['read'][0]] if 'read' in st else [])}
        lost = used - {t['name'] for t in d.get('instrument', [])}
        if lost:
            raise ValueError(f'no [[instrument]] named {", ".join(sorted(lost))}')
    except worksheet.BAD_INPUT as e:
        return worksheet.bad_input('fixture_run', e)
    left = [r['row'] for r in s.rows if r['status'] in ('FAIL', 'UNVERIFIED', 'STALE')]
    proven = d.get('proven', {})
    why = ([f'{len(left)} rows of fixture_check.py not passed'] if left else []) + ([] if all(proven.get(k) for k in ('by', 'date', 'record')) else ['fixture not proven with a good and a bad board'])
    if why and not (a.simulate or a.engineering):
        print(f'fixture_run: not run: {"; ".join(why)}. --engineering runs it anyway and says so in the record.', file=sys.stderr)
        return 2
    mode = 'SIMULATED, no board was tested' if a.simulate else ('ENGINEERING, not a production result: ' + '; '.join(why) if why else 'production')
    print(f'{d.get("name", a.file)}, serial {a.serial}, {mode}')
    try:
        rows, verdict, trouble = run(d, a.serial, a.simulate)
    except Exception as e:
        print(f'fixture_run: not run: {e!r}', file=sys.stderr)
        return 2
    now = datetime.now()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    record = out / f'{a.serial}-{now:%Y%m%d-%H%M%S-%f}.csv'
    with record.open('x', newline='', encoding='utf-8') as fh:
        c = csv.writer(fh)
        for k, v in (('serial', a.serial), ('time', now.isoformat(timespec='seconds')), ('operator', a.operator), ('board', f'{d.get("board", "")} rev {d.get("rev", "?")}'),
                     ('fixture', d.get('name', '')), ('mode', mode), ('verdict', verdict)):
            c.writerow([k, v])
        c.writerow(['step', 'reading', 'unit', 'low', 'high', 'result'])
        c.writerows(rows)
        c.writerows(['switching off', t] for t in trouble)
    for t in trouble:
        print(f'SWITCH THE SUPPLIES OFF BY HAND: {t}')
    print(f'{verdict}  {record}')
    return 2 if trouble or verdict == 'BROKEN OFF' else 0 if verdict == 'PASS' else 1


if __name__ == '__main__':
    sys.exit(main())
