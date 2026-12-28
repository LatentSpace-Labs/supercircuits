#!/usr/bin/env python3
"""thermal_check.py - where the heat goes, from each part to the outside air, and how hot each part gets.

    python3 <plugin>/scripts/thermal_check.py design/thermal.toml [--policy design/policy.toml] [--json]

One file (template: templates/thermal.toml):
  [ambient]   highest air temperature, altitude
  [box]       sealed box: outside size, faces that give off heat, finish, sun, touch limit; or
  [plate]     a cold plate or baseplate at a given temperature; or neither: a board in open air
  [heat]      power in and power that leaves the box as something else than heat, for the balance
  [[board]]   a circuit board, or a zone of one, whose parts heat it together: size_mm and h, or k_w to the air
  [[part]]    power, path ("box", "plate", "air" or "board"), thermal resistances in series, limit (junction, air, life);
              count = 10 for ten equal parts, with the power and the resistances of one
  [[sink]]    heatsink outside the box

--set box.finish=0.1 --set PS1.power=0.7 tries a change without touching the file; the output says so.

Hand calculation, evidence level 0: box wall at one temperature (natural convection and radiation from the outside
faces), one air temperature inside, a spreading term where a part is screwed to the wall, one temperature per board.
On a board, all its parts add up to one rise, and each part adds its own rise above the board. Rows closer to a limit than
the policy's margin are UNVERIFIED until something better than a hand calculation stands behind them:
evidence = "simulation: ..." or "measured: ..." with the temperature in t_found.

Exit code: 0 all PASS, 1 any FAIL, 2 bad input, 3 only UNVERIFIED rows left.
Python 3.11+, standard library only.
"""
import argparse, copy, math, re, sys, tomllib
from functools import partial
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import worksheet  # noqa: E402
from worksheet import Sheet, sourced, tri  # noqa: E402

DEFAULTS = {  # also in templates/policy.toml [thermal]; tj_max_c comes from the derating profile
    'tj_max_c': 115,
    'hand_margin_k': 15,          # closer than this to a limit, a hand calculation does not count as a pass
    'h_board': 10,                # W/m2K from a board to still air, convection and radiation, if [[board]] gives no h
    'heat_missing': 0.05,         # part powers add up to the heat in the box within this fraction
}
P = dict(DEFAULTS)
load_policy = partial(worksheet.load_policy, section='thermal', defaults=DEFAULTS, derating={'tj_max_c': 'tj_max_c'})
KEYS = {
    '': 'name',
    'ambient': 'max_c altitude_m',
    'heat': 'in_w leaves_w',
    'box': 'material finish outside wall mounted covered touch_max_c conductivity h_factor h_inside sun_w_m2 sun_area_m2 sun_absorbed '
           'evidence t_found',
    'plate': 'max_c air_c',
    'sink': 'rth',
    'board': 'ref size_mm sides h h_factor k_w',
    'part': 'ref power count path board spot_mm tj_max air_max what not_silicon evidence t_found',
    'part.rth': 'what k_w',
    'part.derate': 'full_to_c load pct_per_k max_c',
    'part.life': 'hours at_c need_hours ripple_rise_k',
    'part.pulse': 'power zth',
}
RANGES = {     # kinds of worksheet.UNITS; every other number has to be 0 or more
    'altitude': 'ambient.altitude_m',
    'share': 'box.sun_absorbed part.derate.load',
    'celsius': 'ambient.max_c box.touch_max_c plate.max_c plate.air_c part.tj_max part.air_max part.derate.full_to_c part.derate.max_c part.life.at_c',
    'kelvin per watt': 'sink.rth board.k_w part.rth.k_w',
}
EMISSIVITY = {'painted': 0.9, 'powder coat': 0.9, 'anodised': 0.8, 'plastic': 0.9, 'bare aluminium': 0.1, 'bare steel': 0.25}
CONDUCTIVITY = {'aluminium': 130.0, 'steel': 45.0, 'stainless': 15.0, 'plastic': 0.2}
SB = 5.67e-8


def pressure_ratio(alt):
    return (1 - 2.25577e-5 * alt) ** 5.2559


def faces(box):
    """name -> (area m2, characteristic length m, kind) for the faces that give off heat."""
    w, h, d = (float(v) / 1e3 for v in box['outside'])        # width, height, depth from the wall as mounted
    all_ = {'front': (w * h, h, 'side'), 'back': (w * h, h, 'side'), 'left': (h * d, h, 'side'), 'right': (h * d, h, 'side'),
            'top': (w * d, w * d / (2 * (w + d)), 'up'), 'bottom': (w * d, w * d / (2 * (w + d)), 'down')}
    if box.get('mounted', 'upright') == 'flat':               # lying on its back: front looks up
        all_['front'], all_['back'] = (w * h, w * h / (2 * (w + h)), 'up'), (w * h, w * h / (2 * (w + h)), 'down')
        for n, a in (('top', w * d), ('bottom', w * d), ('left', h * d), ('right', h * d)):
            all_[n] = (a, d, 'side')
    for n in box.get('covered', []):
        all_.pop(n)
    return all_


def emissivity(box):
    f = box['finish']
    return float(f) if isinstance(f, (int, float)) else EMISSIVITY[f]


def box_heat(tw, ta, box, alt):
    """W given off by the outside of the box at wall temperature tw. Laminar plates: h = C (dT / L)^0.25, L in m."""
    dt = max(tw - ta, 0.0)
    q = 0.0
    for area, length, kind in faces(box).values():
        hc = {'side': 1.42, 'up': 1.32, 'down': 0.59}[kind] * (dt / length) ** 0.25 * math.sqrt(pressure_ratio(alt))
        q += area * (hc * dt + emissivity(box) * SB * ((tw + 273.15) ** 4 - (ta + 273.15) ** 4))
    return q * float(box.get('h_factor', 1))


def heat(p):
    return float(p['power']) * int(p.get('count', 1))


def board_of(d, p):
    boards = d.get('board', [])
    b = next((b for b in boards if b['ref'] == p['board']), None) if 'board' in p else boards[0] if len(boards) == 1 else None
    if b is None:
        raise ValueError(f'{p["ref"]}: path board needs a [[board]]' + (f' called {p["board"]!r}' if 'board' in p else ', and board = "its ref" if there are several'))
    return b


def board_rth(b):
    """K/W from a board at one temperature to the air around it."""
    if 'k_w' in b:
        k = float(b['k_w'])
    else:
        w, h = (float(v) / 1e3 for v in b['size_mm'])
        k = 1 / (float(b.get('h', P['h_board'])) * w * h * int(b.get('sides', 2)))
    return k / float(b.get('h_factor', 1))


def solve(d):
    """Temperatures: wall, inside air, and each part's list of steps."""
    ta, alt = float(d['ambient']['max_c']), float(d['ambient'].get('altitude_m', 0))
    parts = d['part']
    p_all = sum(heat(p) for p in parts)
    p_air = sum(heat(p) for p in parts if p['path'] in ('air', 'board'))
    box, out = d.get('box'), {}
    if box:
        sun = float(box.get('sun_w_m2', 0)) * float(box.get('sun_area_m2', 0)) * float(box.get('sun_absorbed', 0.9))
        g_sink = sum(1 / float(k['rth']) for k in d.get('sink', []))
        lo, hi = ta, ta + 400
        for _ in range(60):
            mid = (lo + hi) / 2
            if box_heat(mid, ta, box, alt) + g_sink * (mid - ta) < p_all + sun:
                lo = mid
            else:
                hi = mid
        wall = hi
        w, h, dd = (float(v) / 1e3 for v in box['outside'])
        inside = 2 * (w * h + w * dd + h * dd) * 0.9           # walls seen by the air inside, less what the board hides
        air = wall + p_air / (float(box.get('h_inside', 7)) * math.sqrt(pressure_ratio(alt)) * inside)
        out.update(wall=wall, sun=sun)
    elif 'plate' in d:
        wall = float(d['plate']['max_c'])
        air = float(d['plate'].get('air_c', wall))
        out['wall'] = wall
    else:
        wall, air = None, ta
    out['air'] = air
    out['parts'], out['boards'] = {}, {}
    for b in d.get('board', []):
        q = sum(heat(p) for p in parts if p['path'] == 'board' and board_of(d, p) is b)
        out['boards'][b['ref']] = {'t': air + q * board_rth(b), 'q': q, 'k_w': board_rth(b)}
    for p in parts:
        steps = []
        if p['path'] == 'air':
            t = air
        elif p['path'] == 'board':
            t = out['boards'][board_of(d, p)['ref']]['t']
        else:
            if wall is None:
                raise ValueError(f'{p["ref"]}: path {p["path"]} needs [box] or [plate]')
            t = wall
            if box and p['path'] == 'box' and 'spot_mm' in p:
                r = spreading(box, float(p['spot_mm']) / 1e3)
                steps.append(('spreading in the wall (estimate)', r))
        steps += [(r['what'], float(r['k_w'])) for r in p.get('rth', [])]
        spot = t + sum(k for what, k in steps if what.startswith('spreading')) * float(p['power'])
        tj = t + sum(k for _, k in steps) * float(p['power'])
        if 'pulse' in p:
            tj += float(p['pulse']['power']) * float(p['pulse']['zth'])
        out['parts'][p['ref']] = {'t': tj, 'steps': steps, 'spot': spot, 'base': t}
    return out


def spreading(box, spot):
    """Round source of diameter spot on a thin wall, out to a circle with the area of the largest face."""
    k = float(box.get('conductivity', CONDUCTIVITY[box['material']]))
    w, h, _ = (float(v) / 1e3 for v in box['outside'])
    r2 = math.sqrt(w * h / math.pi)
    return max(0.0, math.log(r2 / (spot / 2)) / (2 * math.pi * k * float(box['wall']) / 1e3))


def soften(ok, known_limit, note):
    """Over a limit that nobody has confirmed is an open question, not a failure."""
    return (None, '; '.join(x for x in (note, 'misses a limit that has no source') if x)) if ok is False and not known_limit else (ok, note)


def judge(value, limit, known, x):
    """PASS, FAIL or None, and a note, for a temperature against its limit."""
    ev = str(x.get('evidence', '')).lower()
    if ev.startswith(('measured', 'simulation')) and 't_found' in x:
        value = float(x['t_found'])
        return value, (value <= limit if known else (None if value <= limit else False)), x['evidence']
    if value > limit:
        return value, False, ''
    left = limit - value
    if left < P['hand_margin_k']:
        return value, None, f'only {left:.0f} K left on a hand calculation: simulate or measure, or lower it'
    return value, True if known else None, '' if known else 'a value on this path has no source'


def limits(d, p, r):
    """(what, temperature, limit) of one part."""
    out = []
    around, near = ('board under it', r['parts'][p['ref']]['base']) if p['path'] == 'board' else ('air around it', r['air'])
    if 'tj_max' in p:
        lim = min(float(p['tj_max']), float(P['tj_max_c'])) if not p.get('not_silicon') else float(p['tj_max'])
        out.append((p.get('what', 'junction'), r['parts'][p['ref']]['t'], lim, f'part {p["tj_max"]:g}, policy {P["tj_max_c"]:g}' if not p.get('not_silicon') else ''))
    if 'air_max' in p:
        out.append((around, near, float(p['air_max']), 'at its load'))
    if 'derate' in p:
        g = p['derate']
        end = float(g['full_to_c']) + (1 - float(g['load'])) * 100 / float(g['pct_per_k'])
        lim = min(end, float(g.get('max_c', end)))
        out.append((around, near, lim, f'{100 * float(g["load"]):.0f} % load on its derating curve'))
    return out


def rows(d, s):
    r = solve(d)
    parts = d['part']
    total = sum(heat(p) for p in parts)
    amb = sourced(d['ambient'])
    if 'altitude_m' not in d['ambient']:
        s.assume('altitude', 0, 'm', 'ambient.altitude_m: thin air carries less heat away')
    h = d.get('heat')
    if h:
        real = float(h['in_w']) - float(h.get('leaves_w', 0))
        s.row('heat of all parts against the balance', round(total, 2), 'W', f'{real:g} W +/-{100 * P["heat_missing"]:g} %',
              tri(abs(total - real) <= P['heat_missing'] * real, sourced(h)),
              'in minus what leaves the box; what a supply delivers inside the box ends up as heat inside the box')
    else:
        s.missing('heat balance', '[heat] in_w and leaves_w: otherwise nobody notices heat that is in no part')
    around = amb
    if 'box' in d:
        b = d['box']
        around = amb and sourced(b) and ('finish_source' not in b or sourced(b, 'finish_source'))
        s.row('box wall, average', round(r['wall'], 1), 'C', note=f'{total:g} W' + (f' and {r["sun"]:.0f} W of sun' if r['sun'] else '') + f', finish {b["finish"]}, covered: {", ".join(b.get("covered", [])) or "no face"}')
        s.row('air inside', round(r['air'], 1), 'C')
        spots = [(v['spot'], k) for k, v in r['parts'].items() if any(w.startswith('spreading') for w, _ in v['steps'])]
        hot, where = max(spots + [(r['wall'], 'average')])
        if 'touch_max_c' in b:
            v, ok, note = judge(hot, float(b['touch_max_c']), around and sourced(b, 'touch_source'), b)
            ok, note = soften(ok, sourced(b, 'touch_source'), note)
            s.row('hottest place outside', round(v, 1), 'C', f'<= {b["touch_max_c"]:g}', ok, (f'at {where}' if where != 'average' else '') + ('; ' + note if note else ''))
        else:
            s.missing('touch temperature', f'touch_max_c from the safety standard, for this surface material (hottest place: {hot:.0f} C)')
    elif 'plate' in d:
        around = sourced(d['plate'])
        s.row('plate', round(r['wall'], 1), 'C', note='held by someone else: interface agreed? ' + str(d['plate'].get('source', '')))
    for b in d.get('board', []):
        v = r['boards'][b['ref']]
        if not v['q']:
            s.missing(f'{b["ref"]}: average', 'parts with path = "board"')
            continue
        how = 'given' if 'k_w' in b else f'{b["size_mm"][0]:g} x {b["size_mm"][1]:g} mm, {b.get("sides", 2)} side(s), {b.get("h", P["h_board"]):g} W/m2K' + ('' if 'h' in b else ' assumed')
        s.row(f'{b["ref"]}: average', round(v['t'], 1), 'C', note=f'{v["q"]:.3g} W from all its parts, {v["k_w"]:.3g} K/W to the air ({how}). Hotter near its heat sources')
    for p in parts:
        known = around and sourced(p) and all(sourced(x) for x in p.get('rth', []))
        twice = ''
        if p['path'] == 'board':
            known = known and sourced(board_of(d, p))
            if any(re.search(r'to (the )?(air|ambient)|\bj-?a\b', x['what'], re.I) for x in p.get('rth', [])):
                known, twice = False, 'a resistance to air already contains a board: use junction to board here'
        got = limits(d, p, r)
        chain = ' + '.join(f'{w} {k:.2g}' for w, k in r['parts'][p['ref']]['steps'])
        for what, t, lim, why in got:
            own = what not in ('air around it', 'board under it')
            v, ok, note = judge(t, lim, known, p if own else {})
            note = '; '.join(x for x in (note, twice) if x)
            text = f'{p["power"]:g} W{" each, " + str(p["count"]) + " of them" if "count" in p else ""}; from the {p["path"]} at {r["parts"][p["ref"]]["base"]:.0f} C' + (f' + ({chain}) K/W' if chain and own else '')
            s.row(f'{p["ref"]}: {what}', round(v, 1), 'C', f'<= {lim:.0f} ({why})' if why else f'<= {lim:.0f}', ok, '; '.join(x for x in (text, note) if x))
        if 'life' in p:
            g = p['life']
            at = (r['parts'][p['ref']]['base'] if p['path'] == 'board' else r['air']) + float(g.get('ripple_rise_k', 0))
            hours = float(g['hours']) * 2 ** ((float(g['at_c']) - at) / 10)
            ok, note = soften(tri(hours >= float(g['need_hours']), known and 'ripple_rise_k' in g, sourced(g, 'need_source')), sourced(g, 'need_source'), '')
            s.row(f'{p["ref"]}: life', round(hours, -2), 'h', f'>= {g["need_hours"]:g}', ok,
                  (note + '; ' if note else '') + f'doubles every 10 K below {g["at_c"]:g} C, core at {at:.0f} C' + ('' if 'ripple_rise_k' in g else '; ripple_rise_k not given'))
        if not got and 'life' not in p:
            s.missing(f'{p["ref"]}: limit', 'tj_max, air_max, derate or life')
    sense(d, r, s)
    if any(x['status'] == 'FAIL' and x['unit'] == 'C' for x in s.rows) and 'box' in d:
        cure(d, s)


def tightest(d, r):
    out = []
    for p in d['part']:
        out += [(lim - t, p['ref'], what) for what, t, lim, _ in limits(d, p, r)]
    b = d.get('box', {})
    if 'touch_max_c' in b and sourced(b, 'touch_source'):
        out.append((float(b['touch_max_c']) - max([v['spot'] for v in r['parts'].values() if v['steps'] and v['steps'][0][0].startswith('spreading')] + [r['wall']]), 'box', 'touch'))
    return min(out) if out else None


def sense(d, r, s):
    """What the tightest margin does when an input is wrong."""
    base = tightest(d, r)
    if not base:
        return
    cases = []
    e = copy.deepcopy(d)
    for p in e['part']:
        p['power'] = float(p['power']) * 1.2
    cases.append(('all powers +20 %', e))
    if 'box' in d:
        e = copy.deepcopy(d)
        e['box']['h_factor'] = 0.8
        cases.append(('box gives off 20 % less', e))
        if emissivity(d['box']) > 0.3 and d['box']['material'] != 'plastic':
            e = copy.deepcopy(d)
            e['box']['finish'] = 0.1
            cases.append(('metal left bare', e))
    if any(v['q'] for v in r['boards'].values()):
        e = copy.deepcopy(d)
        for b in e['board']:
            b['h_factor'] = 0.8
        cases.append(('boards give off 20 % less', e))
    if base[0] < 0:                                      # would the answer change if the estimate is too dark?
        e = copy.deepcopy(d)
        for p in e['part']:
            p['power'] = float(p['power']) * 0.85
        if 'box' in e:
            e['box']['h_factor'] = 1.2
        cases.append(('powers -15 % and the box 20 % better', e))
    out = [f'{n}: {m[0]:+.0f} K at {m[1]}' for n, e in cases for m in [tightest(e, solve(e))]]
    s.row('tightest margin', round(base[0], 1), 'K', note=f'{base[1]}, {base[2]}. If wrong: ' + '; '.join(out))


def cure(d, s):
    """What would bring every part inside its limits: a heatsink on the wall, or a box of the same shape but larger."""
    if tightest(d, solve(d)) is None or tightest(d, solve(d))[0] >= 0:
        return
    held = None
    for r_sink in (10, 7, 5, 4, 3, 2.5, 2, 1.5, 1.2, 1, 0.8, 0.6, 0.5):       # below that it is larger than the box
        e = copy.deepcopy(d)
        e['sink'] = d.get('sink', []) + [{'rth': r_sink}]
        m = tightest(e, solve(e))
        if m[0] >= 0:
            s.row('heatsink that would do', r_sink, 'K/W', note=f'outside on the box, 0 K margin; then the tightest is {m[1]}, {m[2]}')
            break
        held = m
    else:
        s.row('heatsink that would do', 'none', '', note=f'even 0.5 K/W on the box leaves {held[1]} ({held[2]}) {-held[0]:.0f} K over: change its heat, the part or its path')
    fits = {}
    for f in (1.1, 1.2, 1.3, 1.4, 1.5, 1.7, 2, 2.3, 2.6, 3):
        e = copy.deepcopy(d)
        e['box']['outside'] = [round(float(v) * f) for v in d['box']['outside']]
        left = tightest(e, solve(e))[0]
        for want in (0, P['hand_margin_k']):
            if left >= want:
                fits.setdefault(want, ' x '.join(str(v) for v in e['box']['outside']))
    s.row('larger box that would do', fits.get(P['hand_margin_k'], 'none'), 'mm' if fits else '', note=f'outside, same shape, finish and mounting, with the policy\'s {P["hand_margin_k"]:g} K left; '
          f'{fits.get(0, "none up to three times the size")} just reaches the limit')


def change(d, text):
    """--set box.finish=0.1 or --set PS1.power=0.7, and PS1.derate.load=0.35: a value in TOML."""
    key, value = text.split('=', 1)
    first, *path = key.strip().split('.')
    at = next((p for p in d['part'] + d.get('board', []) if p['ref'] == first), None) or d[first]
    for k in path[:-1]:
        at = at[k]
    try:
        at[path[-1]] = tomllib.loads(f'v = {value}')['v']
    except tomllib.TOMLDecodeError:
        at[path[-1]] = value


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('file')
    ap.add_argument('--policy')
    ap.add_argument('--json', action='store_true')
    ap.add_argument('--set', action='append', default=[], metavar='NAME.KEY=VALUE', help='try a value without changing the file')
    a = ap.parse_args(argv)
    try:
        d = worksheet.read(a.file, KEYS, RANGES)
        limits, pnote = load_policy(a.policy)
        P.update(limits)
        for text in a.set:
            change(d, text)
        worksheet.check_keys(d, KEYS)
        worksheet.check_values(d, RANGES)
        s = Sheet()
        rows(d, s)
        worksheet.finish(s, d)
    except worksheet.BAD_INPUT as e:
        return worksheet.bad_input('thermal_check', e)
    text, c = worksheet.render('Thermal, hand calculation', 'thermal_check', d.get('name', Path(a.file).stem) + (f' WHAT IF {", ".join(a.set)}' if a.set else ''), s, pnote)
    print(worksheet.as_json(s, c) if a.json else text)
    return worksheet.exit_code(c)


if __name__ == '__main__':
    sys.exit(main())
