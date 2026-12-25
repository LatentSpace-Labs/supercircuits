#!/usr/bin/env python3
"""mcu_check.py - crystals, supervisors, watchdogs and power sequencing around a processor.

    python3 <plugin>/scripts/mcu_check.py design/mcu.toml [--policy design/policy.toml] [--json]

One file (template: templates/mcu.toml) with any of:
  [[crystal]]     load capacitors, oscillator gain margin, drive level
  [[supervisor]]  threshold window against the rail tolerance and the processor's minimum
  [[watchdog]]    timeout over its oscillator tolerance against the feed interval and the
                  time the system may stay uncontrolled
  [[rail]] + [[order]]  power-up and power-down timing against the device's sequencing rules

Device limits (gm, Gm_crit_max, VDD min, sequencing rules) are entered with their datasheet
source. A row that would pass on an unsourced or placeholder value is UNVERIFIED, never PASS.

Exit code: 0 all PASS, 1 any FAIL, 2 bad input, 3 only UNVERIFIED rows left.
Python 3.11+, standard library only.
"""
import argparse, json, math, sys, tomllib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from converter_check import Sheet, render  # noqa: E402

DEFAULTS = {  # also in templates/policy.toml [mcu]
    'xtal_gain_margin': 5,         # oscillator gm / gm_crit, when the datasheet gives gm
    'watchdog_feed_margin': 1.5,   # shortest timeout >= this x the longest feed interval
}
P = dict(DEFAULTS)
PLACEHOLDER = ('placeholder', 'tbd', 'memory', 'from memory', 'typical', 'assumed')


def sourced(x, key='source'):
    src = str(x.get(key, '')).strip().lower()
    return bool(src) and not src.startswith(PLACEHOLDER)


def unverify(s, first, why):
    for r in s.rows[first:]:
        if r['status'] == 'PASS':
            r['status'] = 'UNVERIFIED'
            r['note'] = (r['note'] + '; ' if r['note'] else '') + why


def load_policy(path):
    p = dict(DEFAULTS)
    if not path:
        return p, 'defaults (no policy file)'
    data = tomllib.loads(Path(path).read_text())
    p.update({k: v for k, v in data.get('mcu', {}).items() if k in DEFAULTS})
    return p, f'{path}'


def crystal_rows(d, s):
    for x in d.get('crystal', []):
        n, f, cl = x['name'], float(x['f']), float(x['c_load'])
        cs = float(x['c_stray'])
        first = len(s.rows)
        c_ext = 2 * (cl - cs)
        s.row(f'{n}: load capacitor each (2 x (CL - Cstray))', round(c_ext * 1e12, 2), 'pF',
              note=f'Cstray {cs * 1e12:g} pF is an estimate until the frequency is measured on the board')
        if 'c_fitted' in x:
            cl_actual = float(x['c_fitted']) / 2 + cs
            ppm = float(x.get('pullability_ppm_per_pf', 0)) * (cl_actual - cl) * 1e12
            s.row(f'{n}: load with fitted caps', round(cl_actual * 1e12, 2), 'pF', f'CL {cl * 1e12:g} pF',
                  note=f'about {ppm:+.0f} ppm from pulling' if ppm else 'pullability not given')
        gmc = 4 * float(x['esr']) * (2 * math.pi * f) ** 2 * (float(x['c0']) + cl) ** 2
        if 'gm_crit_max' in x:
            s.row(f'{n}: gm_crit vs oscillator limit', round(gmc * 1e6, 3), 'uA/V', f'<= {float(x["gm_crit_max"]) * 1e6:g} uA/V',
                  gmc <= float(x['gm_crit_max']), 'gm_crit = 4 ESR (2 pi f)^2 (C0 + CL)^2, ESR and C0 at their maxima')
        elif 'gm_osc' in x:
            m = float(x['gm_osc']) / gmc
            s.row(f'{n}: gain margin', round(m, 2), 'x', f'>= {P["xtal_gain_margin"]}', m >= P['xtal_gain_margin'],
                  f'gm_crit {gmc * 1e6:.3f} uA/V')
        else:
            s.row(f'{n}: gm_crit', round(gmc * 1e6, 3), 'uA/V', 'gm_crit_max or gm_osc from the MCU datasheet', None)
        if 'v_pp' in x and 'dl_max' in x:
            irms = 2 * math.pi * f * float(x['v_pp']) * (float(x['c0']) + cl) / (2 * math.sqrt(2))
            dl = float(x['esr']) * irms ** 2
            s.row(f'{n}: drive level', round(dl * 1e6, 2), 'uW', f'<= {float(x["dl_max"]) * 1e6:g} uW', dl <= float(x['dl_max']),
                  'from the measured swing at the crystal; add a series R if it is over')
        if not sourced(x, 'xtal_source') or not sourced(x, 'mcu_source'):
            unverify(s, first, 'xtal_source (crystal datasheet: ESR max, C0 max, CL) and mcu_source (oscillator gm table) needed')


def supervisor_rows(d, s):
    for v in d.get('supervisor', []):
        n = v['name']
        first = len(s.rows)
        rail_min = float(v['rail_nom']) * (1 - float(v['rail_tol_pct']) / 100)
        th, tt = float(v['v_th_nom']), float(v['v_th_tol_pct']) / 100
        th_max, th_min = th * (1 + tt), th * (1 - tt)
        s.row(f'{n}: highest trip vs lowest rail', round(th_max, 3), 'V', f'< {rail_min:.3f} V', th_max < rail_min,
              'otherwise it resets on a rail that is in tolerance (add ripple and load steps to the rail tolerance)')
        s.row(f'{n}: lowest trip vs device minimum', round(th_min, 3), 'V', f'>= {v["device_v_min"]} V',
              th_min >= float(v['device_v_min']), 'otherwise the device runs below its rated supply before reset')
        if not sourced(v, 'device_source') or not sourced(v, 'supervisor_source'):
            unverify(s, first, 'device_source (VDD min at the clock used) and supervisor_source needed')


def watchdog_rows(d, s):
    for w in d.get('watchdog', []):
        n = w['name']
        first = len(s.rows)
        tol = float(w['osc_tol_pct']) / 100
        t_nom = float(w['timeout_nom'])
        t_min, t_max = t_nom / (1 + tol), t_nom / (1 - tol)
        lim = P['watchdog_feed_margin'] * float(w['feed_max'])
        s.row(f'{n}: shortest timeout vs longest feed', round(t_min * 1e3, 2), 'ms', f'>= {lim * 1e3:g} ms ({P["watchdog_feed_margin"]} x feed)',
              t_min >= lim, f'oscillator +/-{w["osc_tol_pct"]} %; longest feed includes flash writes and worst ISR load')
        if 'fault_time_max' in w:
            t_out = t_max + float(w.get('reset_to_safe', 0))
            s.row(f'{n}: longest time uncontrolled', round(t_out * 1e3, 2), 'ms', f'<= {float(w["fault_time_max"]) * 1e3:g} ms',
                  t_out <= float(w['fault_time_max']), 'longest timeout plus reset to safe output state')
        if not sourced(w, 'source'):
            unverify(s, first, 'source (watchdog oscillator tolerance from the datasheet) not given')


def sequence_rows(d, s):
    rails = {r['name']: r for r in d.get('rail', [])}
    for r in d.get('rail', []):
        if 'ramp_min' in r or 'ramp_max' in r:
            lo, hi = float(r.get('ramp_min', 0)), float(r.get('ramp_max', math.inf))
            ramp = float(r['ramp'])
            first = len(s.rows)
            s.row(f'{r["name"]}: ramp time', round(ramp * 1e3, 3), 'ms', f'{lo * 1e3:g} to {hi * 1e3:g} ms', lo <= ramp <= hi,
                  'monotonic ramp required by most processors and FPGAs')
            if not sourced(r, 'rule_source'):
                unverify(s, first, 'rule_source (device datasheet power-on section) not given')
    for o in d.get('order', []):
        a, b = rails[o['first']], rails[o['then']]
        gap = float(o.get('min_gap', 0))
        first = len(s.rows)
        if o.get('phase', 'up') == 'up':
            have = float(b['t_start']) - (float(a['t_start']) + float(a['ramp']))
            what = f'{b["name"]} starts after {a["name"]} is up'
        else:
            if 't_fall' not in a or 't_fall' not in b:
                s.row(f'power-down: {a["name"]} before {b["name"]}', None, 'ms', 'needs t_fall and fall for both rails', None,
                      'power-down order is not set by a power-good chain; estimate the decay or use a sequencer')
                continue
            have = float(b['t_fall']) - (float(a['t_fall']) + float(a['fall']))
            what = f'{b["name"]} starts falling after {a["name"]} is down'
        s.row(f'{o.get("phase", "up")}: {a["name"]} before {b["name"]}', round(have * 1e3, 3), 'ms', f'>= {gap * 1e3:g} ms', have >= gap, what)
        if not sourced(o, 'source'):
            unverify(s, first, 'source (device datasheet sequencing rule) not given')


def main(argv=None):
    global P
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('file')
    ap.add_argument('--policy')
    ap.add_argument('--json', action='store_true')
    a = ap.parse_args(argv)
    try:
        d = tomllib.loads(Path(a.file).read_text())
        P, pnote = load_policy(a.policy)
        s = Sheet()
        crystal_rows(d, s)
        supervisor_rows(d, s)
        watchdog_rows(d, s)
        sequence_rows(d, s)
        if not s.rows:
            raise ValueError('no [[crystal]], [[supervisor]], [[watchdog]] or [[rail]]/[[order]] entries')
    except (KeyError, ValueError, ZeroDivisionError, tomllib.TOMLDecodeError, FileNotFoundError) as e:
        print(f'mcu_check: bad input: {e!r}', file=sys.stderr)
        return 2
    text, c = render(d.get('name', Path(a.file).stem), s, pnote)
    text = text.replace('# Converter worksheet:', '# MCU worksheet:').replace('converter_check:', 'mcu_check:')
    print(json.dumps({'rows': s.rows, 'counts': c}, indent=1) if a.json else text)
    return 1 if c['FAIL'] else (3 if c['UNVERIFIED'] else 0)


if __name__ == '__main__':
    sys.exit(main())
