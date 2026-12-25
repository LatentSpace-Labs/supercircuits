#!/usr/bin/env python3
"""pdn_check.py - power distribution network impedance against a target, per rail.

    python3 <plugin>/scripts/pdn_check.py design/pdn/<rail>.toml [--policy design/policy.toml] [--json]

One file per rail (template: templates/pdn.toml):
  [rail]      voltage, allowed ripple and noise fraction, transient current step, the band
              the board must cover (f_max from the device vendor's PDN guide)
  [vrm]       regulator output as R + L (closed-loop resistance, inductance above crossover)
  [[cap]]     each capacitor group: count, effective C at the DC bias (with source), ESR,
              mounted ESL (part + pads + vias + spreading), as a layout constraint
  [plane]     optional plane-pair capacitance

Each capacitor is a series R-L-C; groups and the regulator are in parallel. The sweep finds
the highest |Z| in the band and where it sits. Nominal capacitance is not accepted: enter the
value at the DC bias and temperature from the maker's curve.

Exit code: 0 all PASS, 1 any FAIL, 2 bad input, 3 only UNVERIFIED rows left.
Python 3.11+, standard library only.
"""
import argparse, json, math, sys, tomllib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from converter_check import Sheet, render  # noqa: E402

DEFAULTS = {  # also in templates/policy.toml [pdn]
    'target_fraction': 0.8,       # peak |Z| <= this x the target impedance
    'points_per_decade': 200,
}
P = dict(DEFAULTS)
PLACEHOLDER = ('placeholder', 'tbd', 'memory', 'from memory', 'typical', 'assumed', 'nominal')


def sourced(x, key='source'):
    src = str(x.get(key, '')).strip().lower()
    return bool(src) and not src.startswith(PLACEHOLDER)


def load_policy(path):
    p = dict(DEFAULTS)
    if not path:
        return p, 'defaults (no policy file)'
    data = tomllib.loads(Path(path).read_text())
    p.update({k: v for k, v in data.get('pdn', {}).items() if k in DEFAULTS})
    return p, f'{path}'


def z_network(d, f):
    w = 2 * math.pi * f
    y = 0j
    v = d.get('vrm')
    if v:
        y += 1 / complex(float(v['r']), w * float(v.get('l', 0)))
    for c in d.get('cap', []):
        zc = complex(float(c['esr']), w * float(c['esl']) - 1 / (w * float(c['c_eff'])))
        y += int(c.get('count', 1)) / zc
    pl = d.get('plane')
    if pl:
        y += 1j * w * float(pl['c'])
    return 1 / y


def sweep(d, f_lo, f_hi):
    n = int(P['points_per_decade'] * math.log10(f_hi / f_lo)) + 1
    pts = [(abs(z_network(d, f)), f) for f in (f_lo * (f_hi / f_lo) ** (i / (n - 1)) for i in range(n))]
    return max(pts), pts


def local_peaks(pts):
    """Interior local maxima of |Z|, highest first."""
    return sorted((pts[i] for i in range(1, len(pts) - 1) if pts[i - 1][0] < pts[i][0] >= pts[i + 1][0]), reverse=True)


def rail_rows(d, s):
    r = d['rail']
    zt = float(r['voltage']) * float(r['ripple_fraction']) / float(r['i_step'])
    s.row('target impedance', round(zt * 1e3, 3), 'mohm', note=f'{r["voltage"]} V x {r["ripple_fraction"]} / {r["i_step"]} A step')
    (zmax, fmax), pts = sweep(d, float(r['f_min']), float(r['f_max']))
    lim = P['target_fraction'] * zt
    first = len(s.rows)
    s.row(f'peak |Z| {float(r["f_min"]):g} Hz to {float(r["f_max"]):g} Hz', round(zmax * 1e3, 3), 'mohm',
          f'<= {lim * 1e3:.3f} mohm ({P["target_fraction"]} x target)', zmax <= lim,
          f'at {fmax / 1e6:.3f} MHz; above f_max the device package must cover it (vendor PDN guide)')
    why = []
    if not sourced(r, 'f_max_source'):
        why.append('f_max_source (device vendor PDN guide) not given')
    if not sourced(r, 'source'):
        why.append('ripple and step source (device datasheet or spec) not given')
    bad = [c['name'] for c in d.get('cap', []) if not sourced(c)]
    if bad:
        why.append('capacitors without a DC-bias source: ' + ', '.join(bad))
    if why and s.rows[-1]['status'] == 'PASS':
        s.rows[-1]['status'] = 'UNVERIFIED'
        s.rows[-1]['note'] += '; ' + '; '.join(why)
    peaks = local_peaks(pts)
    if peaks:
        s.row('anti-resonance peaks in band', len(peaks), 'peaks',
              note='; '.join(f'{z * 1e3:.2f} mohm at {f / 1e6:.3f} MHz' for z, f in peaks[:4]) + '; damp each, do not only move it')
    for c in d.get('cap', []):
        f0 = 1 / (2 * math.pi * math.sqrt(float(c['esl']) * float(c['c_eff'])))
        s.row(f'{c["name"]}: series resonance', round(f0 / 1e6, 3), 'MHz',
              note=f'{c.get("count", 1)} x {float(c["c_eff"]) * 1e6:g} uF eff, ESL {float(c["esl"]) * 1e9:g} nH (layout constraint)')
    if 'r_path' in r and 'i_dc' in r and 'dc_drop_max' in r:
        drop = float(r['r_path']) * float(r['i_dc'])
        s.row('DC drop source to load', round(drop * 1e3, 2), 'mV', f'<= {float(r["dc_drop_max"]) * 1e3:g} mV',
              drop <= float(r['dc_drop_max']), 'plane and via resistance at temperature; remote sense moves it inside the loop')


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
        if 'rail' not in d or not (d.get('cap') or d.get('vrm')):
            raise ValueError('needs [rail] and at least one [[cap]] or [vrm]')
        rail_rows(d, s)
    except (KeyError, ValueError, ZeroDivisionError, tomllib.TOMLDecodeError, FileNotFoundError) as e:
        print(f'pdn_check: bad input: {e!r}', file=sys.stderr)
        return 2
    text, c = render(d.get('name', Path(a.file).stem), s, pnote)
    text = text.replace('# Converter worksheet:', '# PDN worksheet:').replace('converter_check:', 'pdn_check:')
    print(json.dumps({'rows': s.rows, 'counts': c}, indent=1) if a.json else text)
    return 1 if c['FAIL'] else (3 if c['UNVERIFIED'] else 0)


if __name__ == '__main__':
    sys.exit(main())
