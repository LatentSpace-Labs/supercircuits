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
import math, sys
from functools import partial
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import worksheet  # noqa: E402
from worksheet import Sheet, sourced  # noqa: E402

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
load_policy = partial(worksheet.load_policy, section='hv_emc', defaults=DEFAULTS)
KEYS = {
    '': 'name',
    'standard': 'name edition insulation_basis',
    'environment': 'altitude_m pollution_degree material_group overvoltage_category',
    'barrier': 'name grade v_working_peak v_transient altitude_m clearance clearance_req creepage creepage_req creepage_req_coated '
               'coated coating_qualification all_layers_checked',
    'crossing': 'name barrier viorm viotm package_creepage rated_grade',
    'string': 'name v_max n r_each v_rating p_rating pad_gap_mm creepage_per_part_req',
    'filter': 'p_in v_in_min zout_peak l c r_damp',
    'emission': 'test freq source_dbuv source_evidence atten_db limit_dbuv',
}
RANGES = {     # kinds of worksheet.UNITS; every other number has to be 0 or more
    'altitude': 'environment.altitude_m barrier.altitude_m',
    'henry': 'filter.l',
    'farad': 'filter.c',
    'any': 'emission.source_dbuv emission.limit_dbuv emission.atten_db',
}


def altitude_factor(h):
    if h <= ALTITUDE[0][0]:
        return 1.0
    for (h0, f0), (h1, f1) in zip(ALTITUDE, ALTITUDE[1:]):
        if h <= h1:
            return f0 + (f1 - f0) * (h - h0) / (h1 - h0)
    raise ValueError(f'altitude {h} m beyond the table')


def barrier_rows(d, s):
    std = d.get('standard', {})
    if not std.get('name') or not std.get('edition'):
        s.missing('governing standard', 'standard.name and standard.edition (the spacing tables depend on both)')
    altitude = d.get('environment', {}).get('altitude_m')
    if altitude is None and any('altitude_m' not in b for b in d.get('barrier', [])):
        altitude = 2000
        s.assume('altitude', altitude, 'm', 'environment.altitude_m: clearances grow above 2000 m')
    for b in d.get('barrier', []):
        n = b['name']
        g = b.get('grade', '?')
        if 'grade' not in b:
            s.missing(f'{n}: insulation grade', 'grade = functional, basic, supplementary, reinforced or double')
        if 'clearance_req' not in b or not sourced(b, 'clearance_req_source'):
            s.missing(f'{n}: clearance', 'clearance_req and clearance_req_source (standard, edition, table, row)')
        else:
            h = float(b.get('altitude_m', altitude))
            f = altitude_factor(h)
            req = float(b['clearance_req']) * f
            if 'clearance' in b:
                s.row(f'{n}: clearance ({g})', float(b['clearance']), 'mm', f'>= {math.ceil(req * 100) / 100:.2f} mm', float(b['clearance']) >= req,
                      f'{b["clearance_req"]} mm x {f:.2f} altitude factor at {h:g} m; {b["clearance_req_source"]}')
            else:
                s.missing(f'{n}: clearance', f'clearance (layout value; required {req:.2f} mm)')
        if 'creepage_req' not in b or not sourced(b, 'creepage_req_source'):
            s.missing(f'{n}: creepage', 'creepage_req and creepage_req_source (standard, edition, table, row)')
        else:
            req = float(b['creepage_req'])
            coated = b.get('coated')
            if coated and 'creepage_req_coated' in b:
                if sourced(b, 'coating_qualification'):
                    req = float(b['creepage_req_coated'])
                else:
                    s.row(f'{n}: coating credit', 'claimed', '', 'named qualification (e.g. IEC 60664-3 type, test report)', False,
                          'a coating counts only as a qualified system covering the whole path')
            if 'creepage' in b:
                s.row(f'{n}: creepage ({g})', float(b['creepage']), 'mm', f'>= {req:g} mm', float(b['creepage']) >= req,
                      b['creepage_req_source'])
            else:
                s.missing(f'{n}: creepage', f'creepage (layout value; required {req:g} mm)')
        if not sourced(b, 'all_layers_checked'):
            s.missing(f'{n}: every layer and under parts', 'all_layers_checked = "<how>" (inner layers, vias, pads under bodies, slot ends)')


def crossing_rows(d, s):
    bars = {b['name']: b for b in d.get('barrier', [])}
    for c in d.get('crossing', []):
        b = bars.get(c.get('barrier'))
        n = f'{c["name"]} across {c.get("barrier")}'
        if not b:
            s.missing(n, 'barrier = name of a [[barrier]]')
            continue
        first = len(s.rows)
        if 'v_working_peak' in b and 'viorm' in c:
            s.row(f'{n}: VIORM', float(c['viorm']), 'V pk', f'>= {b["v_working_peak"]} V pk',
                  float(c['viorm']) >= float(b['v_working_peak']))
        else:
            s.missing(f'{n}: VIORM', 'crossing.viorm and barrier.v_working_peak')
        if s.need(f'{n}: VIOTM', {**b, **c}, ['v_transient', 'viotm']):
            s.row(f'{n}: VIOTM', float(c['viotm']), 'V pk', f'>= {b["v_transient"]} V pk', float(c['viotm']) >= float(b['v_transient']))
        if s.need(f'{n}: package creepage', {**b, **c}, ['creepage_req', 'package_creepage']):
            req = float(b['creepage_req'])
            s.row(f'{n}: package creepage', float(c['package_creepage']), 'mm', f'>= {req:g} mm', float(c['package_creepage']) >= req,
                  'package creepage assumes its own material group; the board under it must meet the barrier separately')
        grade_need = b.get('grade')
        if grade_need == 'reinforced' and c.get('rated_grade') != 'reinforced':
            s.row(f'{n}: insulation grade', c.get('rated_grade', 'not stated'), '', 'reinforced', False,
                  'certificate or datasheet must state reinforced at this working voltage')
        if not sourced(c):
            s.unverify(first, 'source (MPN, datasheet or certificate) not given')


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
        if s.need(f'{n}: power per part', st, ['r_each', 'p_rating']):
            p_each = per ** 2 / float(st['r_each'])
            s.row(f'{n}: power per part', round(p_each * 1e3, 1), 'mW', f'<= 0.5 x {float(st["p_rating"]) * 1e3:g} mW',
                  p_each <= 0.5 * float(st['p_rating']), 'self-heating shifts the ratio; derate further for accuracy')
        gap = ['pad_gap_mm', 'creepage_per_part_req']
        if any(k in st for k in gap) and s.need(f'{n}: creepage across each part', st, gap):
            s.row(f'{n}: creepage across each part', float(st['pad_gap_mm']), 'mm', f'>= {st["creepage_per_part_req"]} mm',
                  float(st['pad_gap_mm']) >= float(st['creepage_per_part_req']), st.get('creepage_per_part_req_source', ''))
            if not sourced(st, 'creepage_per_part_req_source'):
                s.unverify(len(s.rows) - 1, 'creepage_per_part_req_source not given')
        # Ratings typed from memory or "typical" are not evidence: a pass needs the part's datasheet.
        if not sourced(st, 'rating_source'):
            for r in s.rows[first:]:
                if r['status'] == 'PASS' and any(w in r['row'] for w in ('voltage', 'shorted', 'power')):
                    r['status'] = 'UNVERIFIED'
                    r['note'] = (r.get('note') or '') + '; rating_source (MPN + datasheet revision) not given'


def filter_rows(d, s):
    f = d.get('filter')
    if not f:
        return
    if s.need('filter |Zout| peak vs converter |Zin|', f, ['p_in', 'v_in_min']):
        zin = f['v_in_min'] ** 2 / f['p_in']
        s.row('converter |Zin| (negative) at Vin min', round(zin, 3), 'ohm', note='Vin_min^2 / Pin, valid below the converter loop crossover')
        if 'zout_peak' in f:
            m = 20 * math.log10(zin / float(f['zout_peak']))
            src = f['zout_peak_source'] if sourced(f, 'zout_peak_source') else ''
            ok = m >= P['filter_impedance_margin_db']
            s.row('filter |Zout| peak vs converter |Zin|', round(m, 1), 'dB', f'>= {P["filter_impedance_margin_db"]} dB', ok,
                  f'Middlebrook; {src or "source not given"}; check at cold and hot for damping-cap ESR')
            if not src:
                s.unverify(len(s.rows) - 1, 'zout_peak_source needed')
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
        if ok and not sourced(e, 'limit_source'):
            s.rows[-1]['status'] = 'UNVERIFIED'
            s.rows[-1]['note'] += '; limit needs its source (standard, figure, curve)'
        elif ok and not evidence.startswith(('measured', 'pre-scan', 'prescan', 'lisn')):
            s.rows[-1]['status'] = 'UNVERIFIED'
            s.rows[-1]['note'] += '; an estimated noise source makes this a design input until a LISN pre-scan'


def check(d):
    s = Sheet()
    if d.get('barrier') or d.get('crossing'):
        barrier_rows(d, s)
        crossing_rows(d, s)
    string_rows(d, s)
    filter_rows(d, s)
    emission_rows(d, s)
    if not s.rows:
        raise ValueError('no [[barrier]], [[string]], [filter] or [[emission]] entries')
    return s


def main(argv=None):
    return worksheet.run('hv_emc_check', 'HV and EMC worksheet', __doc__, KEYS, RANGES, P, load_policy, check, argv)


if __name__ == '__main__':
    sys.exit(main())
