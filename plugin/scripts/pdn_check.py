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
import math, sys
from functools import partial
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import worksheet  # noqa: E402
from worksheet import Sheet, sourced  # noqa: E402

DEFAULTS = {  # also in templates/policy.toml [pdn]
    'target_fraction': 0.8,       # peak |Z| <= this x the target impedance
    'points_per_decade': 200,
}
P = dict(DEFAULTS)
load_policy = partial(worksheet.load_policy, section='pdn', defaults=DEFAULTS)
KEYS = {
    '': 'name',
    'rail': 'voltage ripple_fraction i_step f_min f_max r_path i_dc dc_drop_max',
    'vrm': 'r l',
    'cap': 'name count c_eff esr esl',
    'plane': 'c',
}
RANGES = {     # kinds of worksheet.UNITS; every other number has to be 0 or more
    'share': 'rail.ripple_fraction',
    'henry': 'vrm.l cap.esl',
    'farad': 'cap.c_eff plane.c',
    'on-resistance': 'vrm.r cap.esr rail.r_path',
}


def z_network(d, f):
    w = 2 * math.pi * f
    y = 0j
    v = d.get('vrm')
    if v:
        y += 1 / complex(float(v['r']), w * float(v.get('l', 0)))       # without l the row does not pass: rail_rows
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
    why += [f'[{k}] without a source' for k in ('vrm', 'plane') if k in d and not sourced(d[k])]
    if 'vrm' in d and 'l' not in d['vrm']:
        why.append('vrm.l not given')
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
    drop_keys = ['r_path', 'i_dc', 'dc_drop_max']
    if any(k in r for k in drop_keys) and s.need('DC drop source to load', r, drop_keys):
        drop = float(r['r_path']) * float(r['i_dc'])
        s.row('DC drop source to load', round(drop * 1e3, 2), 'mV', f'<= {float(r["dc_drop_max"]) * 1e3:g} mV',
              drop <= float(r['dc_drop_max']), 'plane and via resistance at temperature; remote sense moves it inside the loop')
        if not sourced(r, 'r_path_source'):
            s.unverify(len(s.rows) - 1, 'r_path_source (stackup and layout) not given')


def check(d):
    s = Sheet()
    if 'rail' not in d or not (d.get('cap') or d.get('vrm')):
        raise ValueError('needs [rail] and at least one [[cap]] or [vrm]')
    rail_rows(d, s)
    return s


def main(argv=None):
    return worksheet.run('pdn_check', 'PDN worksheet', __doc__, KEYS, RANGES, P, load_policy, check, argv)


if __name__ == '__main__':
    sys.exit(main())
