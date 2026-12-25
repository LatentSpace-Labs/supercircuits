#!/usr/bin/env python3
"""analog_check.py - error budgets, ADC drive, transimpedance stages and signal range.

    python3 <plugin>/scripts/analog_check.py design/analog/<channel>.toml [--policy design/policy.toml] [--json]

One file per channel (template: templates/analog.toml) with any of:
  [[budget]] + [[budget.term]]  accuracy spec and every error term, with kind and source
  [[sar_drive]]                 RC between driver and a SAR ADC: settling and kickback
  [[tia]]                       transimpedance stage: feedback C for stability, bandwidth, Nyquist
  [[range]]                     resolution at the bottom of the signal range

A term or spec without a source is a guess: a budget that passes on guesses is UNVERIFIED.
A one-temperature calibration removes static terms (tolerance, offset at 25 C), never drift;
a drift term marked calibrated is a FAIL.

Exit code: 0 all PASS, 1 any FAIL, 2 bad input, 3 only UNVERIFIED rows left.
Python 3.11+, standard library only.
"""
import argparse, json, math, sys, tomllib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from converter_check import Sheet, render  # noqa: E402

DEFAULTS = {  # also in templates/policy.toml [analog]
    'budget_fraction': 0.8,        # worst-case sum <= this x the spec (margin for what was missed)
    'sar_cap_ratio': 20,           # RC filter capacitor >= this x the ADC sampling capacitor
    'tia_cf_margin': 1.5,          # feedback C >= this x the minimum for 45 deg phase margin
}
P = dict(DEFAULTS)
PLACEHOLDER = ('placeholder', 'tbd', 'memory', 'from memory', 'typical', 'assumed')


def sourced(x, key='value'):
    src = str(x.get(f'{key}_source' if key != 'value' else 'source', '')).strip().lower()
    return bool(src) and not src.startswith(PLACEHOLDER)


def load_policy(path):
    p = dict(DEFAULTS)
    if not path:
        return p, 'defaults (no policy file)'
    data = tomllib.loads(Path(path).read_text())
    p.update({k: v for k, v in data.get('analog', {}).items() if k in DEFAULTS})
    return p, f'{path}'


def budget_rows(d, s):
    for b in d.get('budget', []):
        n, spec, unit = b['name'], float(b['spec']), b.get('unit', '% FS')
        live, guesses = [], []
        for t in b.get('term', []):
            kind = t.get('kind', 'static')
            if t.get('calibrated', False):
                if kind == 'drift':
                    s.row(f'{n}: {t["name"]}', float(t['value']), unit, 'not removable by a one-point calibration', False,
                          'drift is measured from the calibration temperature; only static terms calibrate out')
                    live.append(float(t['value']))
                else:
                    s.row(f'{n}: {t["name"]} (calibrated out)', float(t['value']), unit,
                          note=f'removed by calibration; check the trim range covers it. Residual: {t.get("residual", 0)}')
                    live.append(float(t.get('residual', 0)))
            else:
                live.append(float(t['value']))
            if not sourced(t):
                guesses.append(t['name'])
        wc = sum(live)
        rss = math.sqrt(sum(v * v for v in live))
        lim = P['budget_fraction'] * spec
        s.row(f'{n}: worst-case sum', round(wc, 4), unit, f'<= {lim:g} {unit} ({P["budget_fraction"]} x spec {spec:g})', wc <= lim,
              f'RSS {rss:.4f}; {len(live)} terms')
        if (guesses or not sourced(b, 'spec')) and s.rows[-1]['status'] == 'PASS':
            s.rows[-1]['status'] = 'UNVERIFIED'
            why = []
            if not sourced(b, 'spec'):
                why.append('spec_source not given')
            if guesses:
                why.append('unsourced terms: ' + ', '.join(guesses))
            s.rows[-1]['note'] += '; ' + '; '.join(why)


def sar_rows(d, s):
    for a in d.get('sar_drive', []):
        n = a['name']
        tau = float(a['r']) * float(a['c'])
        bits = int(a['bits'])
        if 'v_ref' in a and 'c_sample' in a:
            # kickback step with the sampling cap fully reset (conservative), settled to 1/2 LSB
            step = float(a['v_ref']) * float(a['c_sample']) / (float(a['c']) + float(a['c_sample']))
            need = math.log(step / (float(a['v_ref']) / 2 ** bits / 2))
            what = f'kickback {step * 1e3:.2f} mV to 1/2 LSB'
        else:
            need = math.log(2 ** (bits + 1))
            what = f'full-scale step to 1/2 LSB at {bits} bits'
        have = float(a['t_acq']) / tau
        first = len(s.rows)
        ok = have >= need
        note = f'tau = {tau * 1e9:.1f} ns, t_acq = {float(a["t_acq"]) * 1e9:.0f} ns; {what}'
        if not ok and a.get('datasheet_recommended') and sourced(a, 'adc'):
            ok = None
            note += '; RC is the ADC datasheet recommendation and the model assumes a full reset: confirm by measurement'
        s.row(f'{n}: settling time constants in acquisition', round(have, 2), 'tau', f'>= {need:.2f}', ok, note)
        if 'c_sample' in a:
            ratio = float(a['c']) / float(a['c_sample'])
            s.row(f'{n}: filter C over sampling C', round(ratio, 1), 'x', f'>= {P["sar_cap_ratio"]}', ratio >= P['sar_cap_ratio'],
                  'C0G at the pin, returned to the ADC ground')
        if not sourced(a, 'adc'):
            for r in s.rows[first:]:
                if r['status'] == 'PASS':
                    r['status'] = 'UNVERIFIED'
                    r['note'] += '; adc_source (t_acq, c_sample from the ADC datasheet) not given'


def tia_rows(d, s):
    for t in d.get('tia', []):
        n = t['name']
        rf, cf, cin, gbw = float(t['rf']), float(t['cf']), float(t['c_in']), float(t['gbw'])
        first = len(s.rows)
        cf_min = math.sqrt(cin / (2 * math.pi * rf * gbw))
        lim = P['tia_cf_margin'] * cf_min
        s.row(f'{n}: feedback C for stability', round(cf * 1e12, 2), 'pF', f'>= {lim * 1e12:.2f} pF ({P["tia_cf_margin"]} x {cf_min * 1e12:.2f} pF)',
              cf >= lim, 'Cf_min = sqrt(Cin / (2 pi Rf GBW)); Cin = diode + op-amp input + stray')
        bw = 1 / (2 * math.pi * rf * cf)
        if 'bw_req' in t:
            s.row(f'{n}: bandwidth', round(bw / 1e3, 1), 'kHz', f'>= {float(t["bw_req"]) / 1e3:g} kHz', bw >= float(t['bw_req']),
                  f'max for this Rf and op-amp about {math.sqrt(gbw / (2 * math.pi * rf * cin)) / 1e3:.0f} kHz')
        if 'fs' in t:
            nyq = float(t['fs']) / 2
            s.row(f'{n}: bandwidth vs ADC Nyquist', round(bw / 1e3, 1), 'kHz', f'<= {nyq / 1e3:g} kHz', bw <= nyq,
                  'content above fs/2 aliases; filter lower or sample faster, or state why it cannot occur')
        if not sourced(t, 'gbw') or not sourced(t, 'c_in'):
            for r in s.rows[first:]:
                if r['status'] == 'PASS':
                    r['status'] = 'UNVERIFIED'
                    r['note'] += '; gbw_source and c_in_source (datasheets) needed'


def range_rows(d, s):
    for r in d.get('range', []):
        n = r['name']
        lsb = float(r['full_scale']) / 2 ** int(r['bits'])
        codes = float(r['signal_min']) / lsb
        res = 100 / codes if codes else float('inf')
        if 'resolution_req_pct' in r:
            s.row(f'{n}: one LSB at signal minimum', round(res, 3), '% of reading', f'<= {r["resolution_req_pct"]} %',
                  res <= float(r['resolution_req_pct']), f'{codes:.1f} codes at the minimum; consider a second gain range')
        else:
            s.row(f'{n}: one LSB at signal minimum', round(res, 3), '% of reading', note=f'{codes:.1f} codes; no requirement given')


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
        budget_rows(d, s)
        sar_rows(d, s)
        tia_rows(d, s)
        range_rows(d, s)
        if not s.rows:
            raise ValueError('no [[budget]], [[sar_drive]], [[tia]] or [[range]] entries')
    except (KeyError, ValueError, ZeroDivisionError, tomllib.TOMLDecodeError, FileNotFoundError) as e:
        print(f'analog_check: bad input: {e!r}', file=sys.stderr)
        return 2
    text, c = render(d.get('name', Path(a.file).stem), s, pnote)
    text = text.replace('# Converter worksheet:', '# Analog worksheet:').replace('converter_check:', 'analog_check:')
    print(json.dumps({'rows': s.rows, 'counts': c}, indent=1) if a.json else text)
    return 1 if c['FAIL'] else (3 if c['UNVERIFIED'] else 0)


if __name__ == '__main__':
    sys.exit(main())
