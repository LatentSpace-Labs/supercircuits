"""hwcalc.py - small, tested hardware calculators the skills share, so numbers are not retyped
or re-derived in chat. Every input takes SI prefixes (4.7u, 2n2, 10k, 1M5, 330p).

    python3 hwcalc.py parallel 0.1 0.1 0.1 0.1            # ohm, 4 in parallel -> 0.025
    python3 hwcalc.py divider --top 100k --bottom 10k (--vin 24 | --vref 0.8) [--tol 0.01] [--vref-tol 0.01]
    python3 hwcalc.py lc --l 2.6n --c 300p                  # resonance and Z0
    python3 hwcalc.py ringing --f1 180M --f2 112M --cadd 470p [--v 24 --fsw 500k]
    python3 hwcalc.py rc --r 10k --c 10n                    # corner frequency and tau
    python3 hwcalc.py tj --p 0.255 --rth 160 --ta 60 [--tj-max 125 --fraction 0.92]
    python3 hwcalc.py overshoot --zeta 0.5 | --pm 52 | --os 0.12
    python3 hwcalc.py ipc2221 --i 3 --dt 10 --oz 1 [--internal]
    python3 hwcalc.py units 4u7 2n2 1M5

Add --json for machine-readable output. Exit 0, or 2 on bad input.
Python 3.11+, standard library only.
"""
import argparse
import json
import math
import re
import sys

PREFIX = {'f': 1e-15, 'p': 1e-12, 'n': 1e-9, 'u': 1e-6, 'µ': 1e-6, 'm': 1e-3, '': 1.0,
          'k': 1e3, 'K': 1e3, 'M': 1e6, 'G': 1e9, 'R': 1.0, 'r': 1.0}
_NUM = re.compile(r'^\s*([+-]?)(\d*)(?:\.(\d+))?([fpnuµmkKMGRr]?)(\d*)\s*(?:[a-zA-ZΩ]*)\s*$')


def si(text):
    """'4.7u' -> 4.7e-6; '4u7' -> 4.7e-6; '2n2' -> 2.2e-9; '1M5' -> 1.5e6; '0R1' -> 0.1; '1e-6' ok.
    A trailing unit word (F, H, ohm, V) is ignored; 'm' is milli, 'M' is mega."""
    if isinstance(text, (int, float)):
        return float(text)
    s = str(text).strip()
    try:
        return float(s)
    except ValueError:
        pass
    m = _NUM.match(s)
    if not m or not (m.group(2) or m.group(3) or m.group(5)):
        raise ValueError(f'not a number: {text!r}')
    sign, whole, frac, pre, tail = m.groups()
    if tail and frac:
        raise ValueError(f'not a number: {text!r}')
    digits = f"{whole or '0'}.{frac or tail or '0'}"
    v = float(digits) * PREFIX[pre]
    return -v if sign == '-' else v


def eng(v, unit=''):
    if v == 0 or not math.isfinite(v):
        return f'{v:g} {unit}'.strip()
    exp = int(math.floor(math.log10(abs(v)) / 3) * 3)
    exp = max(-15, min(9, exp))
    p = {-15: 'f', -12: 'p', -9: 'n', -6: 'u', -3: 'm', 0: '', 3: 'k', 6: 'M', 9: 'G'}[exp]
    return f'{v / 10 ** exp:.4g} {p}{unit}'.strip()


def parallel(*rs):
    return 1.0 / sum(1.0 / r for r in rs)


def divider(top, bottom, vin=None, vref=None, tol=0.0, vref_tol=0.0):
    """Resistive divider, with worst-case extremes over resistor tolerance (EVA).
    vin: Vout = Vin*Rb/(Rt+Rb).  vref: feedback divider, Vset = Vref*(1+Rt/Rb)."""
    out = {'ratio': bottom / (top + bottom)}
    if vin is not None:
        out.update({'vout': vin * bottom / (top + bottom),
                    'vout_min': vin * bottom * (1 - tol) / (top * (1 + tol) + bottom * (1 - tol)),
                    'vout_max': vin * bottom * (1 + tol) / (top * (1 - tol) + bottom * (1 + tol))})
    if vref is not None:
        out.update({'vset': vref * (1 + top / bottom),
                    'vset_min': vref * (1 - vref_tol) * (1 + top * (1 - tol) / (bottom * (1 + tol))),
                    'vset_max': vref * (1 + vref_tol) * (1 + top * (1 + tol) / (bottom * (1 - tol)))})
    if len(out) == 1:
        raise ValueError('give --vin or --vref')
    return out


def lc(l, c):
    return {'f_res': 1 / (2 * math.pi * math.sqrt(l * c)), 'z0': math.sqrt(l / c)}


def ringing(f1, f2, cadd, v=None, fsw=None):
    """Parasitic C and L from the frequency shift when a known C is added; RC snubber start."""
    if not f2 < f1:
        raise ValueError('f2 (with the added capacitor) must be below f1')
    cpar = cadd / ((f1 / f2) ** 2 - 1)
    l = 1 / ((2 * math.pi * f1) ** 2 * cpar)
    z0 = math.sqrt(l / cpar)
    out = {'c_par': cpar, 'l_par': l, 'z0': z0, 'snub_r': z0, 'snub_c_min': 3 * cpar, 'snub_c_max': 4 * cpar}
    if v is not None and fsw is not None:
        out['snub_loss_at_c_min'] = 3 * cpar * v ** 2 * fsw
        out['snub_loss_at_c_max'] = 4 * cpar * v ** 2 * fsw
    return out


def rc(r, c):
    return {'f_c': 1 / (2 * math.pi * r * c), 'tau': r * c}


def tj(p, rth, ta, tj_max=None, fraction=None):
    t = ta + p * rth
    out = {'tj': t, 'rise': p * rth}
    if tj_max is not None:
        lim = tj_max * (fraction if fraction is not None else 1.0)
        out.update({'limit': lim, 'margin': lim - t, 'pass': t <= lim,
                    'rth_max_for_limit': (lim - ta) / p if p > 0 else math.inf})
    return out


def overshoot(zeta=None, pm=None, os=None):
    """Second-order relations. PM -> zeta uses the standard approximation zeta ~ PM/100 (PM < 65 deg)
    and the exact closed-loop relation for a two-pole open loop."""
    if pm is not None:
        # exact for the standard 2nd-order loop: PM = atan(2 zeta / sqrt(sqrt(1+4 zeta^4) - 2 zeta^2))
        lo, hi = 1e-4, 2.0
        for _ in range(100):
            mid = (lo + hi) / 2
            p = math.degrees(math.atan(2 * mid / math.sqrt(math.sqrt(1 + 4 * mid ** 4) - 2 * mid ** 2)))
            lo, hi = (mid, hi) if p < pm else (lo, mid)
        zeta = (lo + hi) / 2
    if os is not None:
        if not 0 < os < 1:
            raise ValueError('overshoot fraction must be between 0 and 1')
        ln = math.log(os)
        zeta = -ln / math.sqrt(math.pi ** 2 + ln ** 2)
    if zeta is None:
        raise ValueError('give --zeta, --pm or --os')
    o = math.exp(-zeta * math.pi / math.sqrt(1 - zeta ** 2)) if zeta < 1 else 0.0
    pmv = math.degrees(math.atan(2 * zeta / math.sqrt(math.sqrt(1 + 4 * zeta ** 4) - 2 * zeta ** 2)))
    return {'zeta': zeta, 'overshoot': o, 'phase_margin_deg': pmv}


def ipc2221(i, dt, oz=1.0, internal=False):
    """IPC-2221 trace width for current I (A) and temperature rise dt (C).
    A[mil^2] = (I / (k dt^0.44))^(1/0.725); k = 0.048 external, 0.024 internal.
    IPC-2221 is conservative and superseded by IPC-2152 for final sizing: use this as a first pass."""
    k = 0.024 if internal else 0.048
    area_mil2 = (i / (k * dt ** 0.44)) ** (1 / 0.725)
    thick_mil = 1.378 * oz
    w_mil = area_mil2 / thick_mil
    return {'area_mil2': area_mil2, 'width_mil': w_mil, 'width_mm': w_mil * 0.0254,
            'note': 'IPC-2221 first pass; size final widths with IPC-2152 charts or a field solver'}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--json', action='store_true')
    sub = ap.add_subparsers(dest='cmd', required=True)
    sp = sub.add_parser('parallel'); sp.add_argument('values', nargs='+')
    sp = sub.add_parser('divider')
    sp.add_argument('--top', required=True); sp.add_argument('--bottom', required=True)
    sp.add_argument('--vin'); sp.add_argument('--vref')
    sp.add_argument('--tol', default='0'); sp.add_argument('--vref-tol', default='0')
    sp = sub.add_parser('lc'); sp.add_argument('--l', required=True); sp.add_argument('--c', required=True)
    sp = sub.add_parser('ringing')
    for k in ('f1', 'f2', 'cadd'):
        sp.add_argument('--' + k, required=True)
    sp.add_argument('--v'); sp.add_argument('--fsw')
    sp = sub.add_parser('rc'); sp.add_argument('--r', required=True); sp.add_argument('--c', required=True)
    sp = sub.add_parser('tj')
    for k in ('p', 'rth', 'ta'):
        sp.add_argument('--' + k, required=True)
    sp.add_argument('--tj-max'); sp.add_argument('--fraction')
    sp = sub.add_parser('overshoot'); g = sp.add_mutually_exclusive_group(required=True)
    g.add_argument('--zeta'); g.add_argument('--pm'); g.add_argument('--os')
    sp = sub.add_parser('ipc2221')
    sp.add_argument('--i', required=True); sp.add_argument('--dt', required=True)
    sp.add_argument('--oz', default='1'); sp.add_argument('--internal', action='store_true')
    sp = sub.add_parser('units'); sp.add_argument('values', nargs='+')
    a = ap.parse_args(argv)

    def opt(x):
        return None if x is None else si(x)
    try:
        if a.cmd == 'parallel':
            r = {'parallel': parallel(*[si(v) for v in a.values])}
        elif a.cmd == 'divider':
            r = divider(si(a.top), si(a.bottom), opt(a.vin), opt(a.vref), si(a.tol), si(a.vref_tol))
        elif a.cmd == 'lc':
            r = lc(si(a.l), si(a.c))
        elif a.cmd == 'ringing':
            r = ringing(si(a.f1), si(a.f2), si(a.cadd), opt(a.v), opt(a.fsw))
        elif a.cmd == 'rc':
            r = rc(si(a.r), si(a.c))
        elif a.cmd == 'tj':
            r = tj(si(a.p), si(a.rth), si(a.ta), opt(a.tj_max), opt(a.fraction))
        elif a.cmd == 'overshoot':
            r = overshoot(opt(a.zeta), opt(a.pm), opt(a.os))
        elif a.cmd == 'ipc2221':
            r = ipc2221(si(a.i), si(a.dt), si(a.oz), a.internal)
        else:
            r = {v: si(v) for v in a.values}
    except (ValueError, ZeroDivisionError) as e:
        print(f'hwcalc: bad input: {e}', file=sys.stderr)
        return 2
    if a.json:
        print(json.dumps(r, indent=2))
    else:
        for k, v in r.items():
            print(f'{k:<22}{eng(v) if isinstance(v, float) and not isinstance(v, bool) else v}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
