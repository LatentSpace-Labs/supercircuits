#!/usr/bin/env python3
"""hv_emc_check.py - insulation barriers, high-voltage strings and input-filter checks.

    python3 <plugin>/scripts/hv_emc_check.py design/hv-emc.toml [--policy design/policy.toml] [--json]

One file (template: templates/hv-emc.toml) with any of: [[barrier]], [[crossing]], [[string]],
[filter], [[emission]]. Required spacings are NOT built in: they come from the governing standard
(edition, table, row) and are entered with that source, because the right table depends on the
standard, its edition, the insulation grade, the voltage, the overvoltage category, the pollution
degree and the material group. The checker applies the altitude factor, compares the layout,
and refuses coating credit without a named qualification. A value without a source is UNVERIFIED.

Exit code: 0 all PASS, 1 any FAIL, 2 bad input, 3 only UNVERIFIED rows left.
Python 3.11+, standard library only.
"""
import argparse, json, math, sys, tomllib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from converter_check import Sheet, render  # noqa: E402

# Clearance multiplier for altitude above 2000 m (IEC 60664-1 Table A.2). Linear between rows.
# Verify against the edition you design to; some product standards give their own table.
ALTITUDE = [(2000, 1.00), (3000, 1.14), (4000, 1.29), (5000, 1.48), (6000, 1.70), (7000, 1.95),
            (8000, 2.25), (9000, 2.62), (10000, 3.02), (15000, 6.67), (20000, 14.5)]

DEFAULTS = {  # also in templates/policy.toml [hv_emc]
    'resistor_voltage': 0.8,        # working voltage per resistor <= this x its limiting element voltage
    'filter_impedance_margin_db': 6,  # converter |Zin| over filter |Zout| peak (Middlebrook)
    'emission_margin_db': 6,        # below the limit at every frequency checked
}
P = dict(DEFAULTS)


def altitude_factor(h):
    if h <= ALTITUDE[0][0]:
        return 1.0
    for (h0, f0), (h1, f1) in zip(ALTITUDE, ALTITUDE[1:]):
        if h <= h1:
            return f0 + (f1 - f0) * (h - h0) / (h1 - h0)
    raise ValueError(f'altitude {h} m beyond the table')


def load_policy(path):
    p = dict(DEFAULTS)
    if not path:
        return p, 'defaults (no policy file)'
    data = tomllib.loads(Path(path).read_text())
    p.update({k: v for k, v in data.get('hv_emc', {}).items() if k in DEFAULTS})
    return p, f'{path}'


def sourced(x, key):
    """A required value counts only with a '<key>_source' naming the standard, edition and table."""
    src = str(x.get(f'{key}_source', '')).strip()
    return key in x and bool(src) and not src.lower().startswith(('placeholder', 'test placeholder', 'tbd', 'memory', 'from memory'))


def barrier_rows(d, s):
    std = d.get('standard', {})
    if not std.get('name') or not std.get('edition'):
        s.missing('governing standard', 'standard.name and standard.edition (the spacing tables depend on both)')
    for b in d.get('barrier', []):
        n = b['name']
        g = b.get('grade', '?')
        if not sourced(b, 'clearance_req'):
            s.missing(f'{n}: clearance', 'clearance_req and clearance_req_source (standard, edition, table, row)')
        else:
            h = float(b.get('altitude_m', d.get('environment', {}).get('altitude_m', 2000)))
            f = altitude_factor(h)
            req = float(b['clearance_req']) * f
            if 'clearance' in b:
                s.row(f'{n}: clearance ({g})', float(b['clearance']), 'mm', f'>= {math.ceil(req * 100) / 100:.2f} mm', float(b['clearance']) >= req,
                      f'{b["clearance_req"]} mm x {f:.2f} altitude factor at {h:g} m; {b["clearance_req_source"]}')
            else:
                s.missing(f'{n}: clearance', f'clearance (layout value; required {req:.2f} mm)')
        if not sourced(b, 'creepage_req'):
            s.missing(f'{n}: creepage', 'creepage_req and creepage_req_source (standard, edition, table, row)')
        else:
            req = float(b['creepage_req'])
            coated = b.get('coated')
            if coated and 'creepage_req_coated' in b:
                if b.get('coating_qualification'):
                    req = float(b['creepage_req_coated'])
                else:
                    s.row(f'{n}: coating credit', 'claimed', '', 'named qualification (e.g. IEC 60664-3 type, test report)', False,
                          'a coating counts only as a qualified system covering the whole path')
            if 'creepage' in b:
                s.row(f'{n}: creepage ({g})', float(b['creepage']), 'mm', f'>= {req:g} mm', float(b['creepage']) >= req,
                      b['creepage_req_source'])
            else:
                s.missing(f'{n}: creepage', f'creepage (layout value; required {req:g} mm)')
        if not b.get('all_layers_checked'):
            s.missing(f'{n}: every layer and under parts', 'all_layers_checked = "<how>" (inner layers, vias, pads under bodies, slot ends)')


def crossing_rows(d, s):
    bars = {b['name']: b for b in d.get('barrier', [])}
    for c in d.get('crossing', []):
        b = bars.get(c.get('barrier'))
        n = f'{c["name"]} across {c.get("barrier")}'
        if not b:
            s.missing(n, 'barrier = name of a [[barrier]]')
            continue
        if 'v_working_peak' in b and 'viorm' in c:
            s.row(f'{n}: VIORM', float(c['viorm']), 'V pk', f'>= {b["v_working_peak"]} V pk',
                  float(c['viorm']) >= float(b['v_working_peak']))
        else:
            s.missing(f'{n}: VIORM', 'crossing.viorm and barrier.v_working_peak')
        if 'v_transient' in b and 'viotm' in c:
            s.row(f'{n}: VIOTM', float(c['viotm']), 'V pk', f'>= {b["v_transient"]} V pk', float(c['viotm']) >= float(b['v_transient']))
        if 'creepage_req' in b and 'package_creepage' in c:
            req = float(b['creepage_req'])
            s.row(f'{n}: package creepage', float(c['package_creepage']), 'mm', f'>= {req:g} mm', float(c['package_creepage']) >= req,
                  'package creepage assumes its own material group; the board under it must meet the barrier separately')
        grade_need = b.get('grade')
        if grade_need == 'reinforced' and c.get('rated_grade') != 'reinforced':
            s.row(f'{n}: insulation grade', c.get('rated_grade', 'not stated'), '', 'reinforced', False,
                  'certificate or datasheet must state reinforced at this working voltage')


def string_rows(d, s):
    for st in d.get('string', []):
        n, v, k = st['name'], float(st['v_max']), int(st['n'])
        per = v / k
        first = len(s.rows)
        if 'v_rating' in st:
            lim = P['resistor_voltage'] * float(st['v_rating'])
            s.row(f'{n}: voltage per part', round(per, 1), 'V', f'<= {lim:g} V ({P["resistor_voltage"]} x rating)', per <= lim)
            if k > 1:
                one_short = v / (k - 1)
                s.row(f'{n}: one part shorted', round(one_short, 1), 'V', f'<= {st["v_rating"]} V rating',
                      one_short <= float(st['v_rating']), 'single fault: the others must not cascade')
        else:
            s.missing(f'{n}: voltage per part', f'v_rating (limiting element voltage; {per:.0f} V per part here)')
        if 'r_each' in st:
            p_each = per ** 2 / float(st['r_each'])
            if 'p_rating' in st:
                s.row(f'{n}: power per part', round(p_each * 1e3, 1), 'mW', f'<= 0.5 x {float(st["p_rating"]) * 1e3:g} mW',
                      p_each <= 0.5 * float(st['p_rating']), 'self-heating shifts the ratio; derate further for accuracy')
        if 'pad_gap_mm' in st and 'creepage_per_part_req' in st:
            s.row(f'{n}: creepage across each part', float(st['pad_gap_mm']), 'mm', f'>= {st["creepage_per_part_req"]} mm',
                  float(st['pad_gap_mm']) >= float(st['creepage_per_part_req']), st.get('creepage_per_part_source', ''))
            if not sourced(st, 'creepage_per_part_req') and s.rows[-1]['status'] == 'PASS':
                s.rows[-1]['status'] = 'UNVERIFIED'
        # Ratings typed from memory or "typical" are not evidence: a pass needs the part's datasheet.
        if not sourced({**st, 'rating': True}, 'rating'):
            for r in s.rows[first:]:
                if r['status'] == 'PASS' and any(w in r['row'] for w in ('voltage', 'shorted', 'power')):
                    r['status'] = 'UNVERIFIED'
                    r['note'] = (r.get('note') or '') + '; rating_source (MPN + datasheet revision) not given'


def filter_rows(d, s):
    f = d.get('filter')
    if not f:
        return
    if all(k in f for k in ('p_in', 'v_in_min')):
        zin = f['v_in_min'] ** 2 / f['p_in']
        s.row('converter |Zin| (negative) at Vin min', round(zin, 3), 'ohm', note='Vin_min^2 / Pin, valid below the converter loop crossover')
        if 'zout_peak' in f:
            m = 20 * math.log10(zin / float(f['zout_peak']))
            src = f.get('zout_peak_source', '')
            src = '' if src.lower().startswith(('placeholder', 'tbd')) else src
            ok = m >= P['filter_impedance_margin_db']
            s.row('filter |Zout| peak vs converter |Zin|', round(m, 1), 'dB', f'>= {P["filter_impedance_margin_db"]} dB', ok,
                  f'Middlebrook; {src or "source not given"}; check at cold and hot for damping-cap ESR')
            if not src:
                s.rows[-1]['status'] = 'UNVERIFIED'
        else:
            s.missing('filter |Zout| peak vs converter |Zin|', 'filter.zout_peak from a simulation with tolerances and temperature')
    if 'l' in f and 'c' in f:
        f0 = 1 / (2 * math.pi * math.sqrt(float(f['l']) * float(f['c'])))
        s.row('filter resonance (main LC)', round(f0, 1), 'Hz', note='keep below the converter crossover / 3 and away from immunity test peaks')
        if 'r_damp' in f:
            z0 = math.sqrt(float(f['l']) / float(f['c']))
            s.row('characteristic impedance sqrt(L/C)', round(z0, 3), 'ohm', note=f'damping R {f["r_damp"]} ohm; optimum is near this')


def emission_rows(d, s):
    for e in d.get('emission', []):
        n = f'{e.get("test", "emission")} at {e["freq"] / 1e3:g} kHz'
        if not all(k in e for k in ('source_dbuv', 'limit_dbuv', 'atten_db')):
            s.missing(n, 'source_dbuv, limit_dbuv (with limit_source), atten_db')
            continue
        level = float(e['source_dbuv']) - float(e['atten_db'])
        margin = float(e['limit_dbuv']) - level
        evidence = str(e.get('source_evidence', 'estimate')).lower()
        ok = margin >= P['emission_margin_db']
        s.row(n, round(margin, 1), 'dB margin', f'>= {P["emission_margin_db"]} dB', ok,
              f'predicted {level:.1f} dBuV vs limit {e["limit_dbuv"]} dBuV ({e.get("limit_source") or "limit source not given"}); '
              f'source evidence: {evidence}')
        lim_src = str(e.get('limit_source', '')).lower()
        if ok and (not lim_src or lim_src.startswith('placeholder')):
            s.rows[-1]['status'] = 'UNVERIFIED'
            s.rows[-1]['note'] += '; limit needs its source (standard, figure, curve)'
        elif ok and not evidence.startswith(('measured', 'pre-scan', 'prescan', 'lisn')):
            s.rows[-1]['status'] = 'UNVERIFIED'
            s.rows[-1]['note'] += '; an estimated noise source makes this a design input until a LISN pre-scan'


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
        if d.get('barrier') or d.get('crossing'):
            barrier_rows(d, s)
            crossing_rows(d, s)
        string_rows(d, s)
        filter_rows(d, s)
        emission_rows(d, s)
        if not s.rows:
            raise ValueError('no [[barrier]], [[string]], [filter] or [[emission]] entries')
    except (KeyError, ValueError, tomllib.TOMLDecodeError, FileNotFoundError) as e:
        print(f'hv_emc_check: bad input: {e!r}', file=sys.stderr)
        return 2
    text, c = render(d.get('name', Path(a.file).stem), s, pnote)
    text = text.replace('# Converter worksheet:', '# HV and EMC worksheet:').replace('converter_check:', 'hv_emc_check:')
    print(json.dumps({'rows': s.rows, 'counts': c}, indent=1) if a.json else text)
    return 1 if c['FAIL'] else (3 if c['UNVERIFIED'] else 0)


if __name__ == '__main__':
    sys.exit(main())
