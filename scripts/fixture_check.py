#!/usr/bin/env python3
"""fixture_check.py - can this board be tested in a fixture, and will the fixture press, reach and judge it correctly?

    python3 <plugin>/scripts/fixture_check.py points hw/board.kicad_pcb                 # every net, and where a probe can reach it
    python3 <plugin>/scripts/fixture_check.py access design/fixture.toml [--policy design/policy.toml] [--json]
    python3 <plugin>/scripts/fixture_check.py check  design/fixture.toml [--policy design/policy.toml] [--json]
    python3 <plugin>/scripts/fixture_check.py draw   design/fixture.toml [-o test/fixture]

access  only what the board decides: targets, sides, spacing, tooling holes, nets that the steps need. These cannot be
        repaired after the board is ordered; release_check.py runs this part.
check   access, and the fixture itself: probe stroke and current, clamp force, board bending, safety, test steps and limits.
draw    probe plate and press plate as SVG and DXF, the wiring side as SVG, and wiring.csv.

One file (template: templates/fixture.toml), millimetres, from the board's top left corner seen from the top, x right, y down,
as in design/board.toml. The pads, nets, parts and holes are read from the KiCad board itself; KiCad need not be installed.

Values without a source, or with a placeholder, never pass: UNVERIFIED. `draw` marks every sheet NOT FOR MANUFACTURE until
the check is all PASS. The bending result is a hand estimate, not a measurement. The tool cannot see part heights,
whether a limit catches the fault it is meant for, or whether the fixture was wired as drawn.
Exit code: 0 all PASS, 1 any FAIL, 2 bad input, 3 only UNVERIFIED rows left.
Python 3.11+, standard library only.
"""
import argparse, csv, math, sys
from functools import partial
from fnmatch import fnmatch
from html import escape
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import worksheet  # noqa: E402
from worksheet import Sheet, sourced, tri  # noqa: E402
from kicad_netlist import child, children, parse_sexpr  # noqa: E402

DEFAULTS = {  # also in templates/policy.toml [fixture]
    'board_tol': 0.1,          # mm, pads against tooling holes on the board
    'plate_tol': 0.05,         # mm, probe hole against tooling pin in the plate
    'wobble': 0.1,             # mm, probe tip against its hole, when the maker gives none
    'part_gap': 1.0,           # mm from the probe body to a part outline on the probed side
    'edge': 3.0,               # mm from a probe to the board edge
    'probe_current': 0.5,      # fraction of the probe's rated current
    'travel_max': 0.9,         # fraction of full travel, never exceeded after tolerances
    'clamp_margin': 1.5,       # clamp force over probe force
    'strain_ue': 500.0,        # microstrain of the board surface
    'e_board_gpa': 22.0,       # stiffness of FR-4
    'accuracy_ratio': 4.0,     # half the limit band over the measuring error
    'interlock_v': 60.0,       # above this in the fixture: interlocked cover
}
P = dict(DEFAULTS)
load_policy = partial(worksheet.load_policy, section='fixture', defaults=DEFAULTS)
KEYS = {
    '': 'name rev board open',
    'fixture': 'side ground keyed gap gap_tol below clamp_n board_thickness seconds_max',
    'probe_type.*': 'tip body hole pitch stands travel working force amps wobble',
    'pin': 'at d hole_tol',
    'probe': 'net at nth type amps volts count wire to',
    'cable': 'ref net',
    'fast': 'net instead',
    'support': 'on at d',
    'safety': 'max_volts interlock discharge stop',
    'supply': 'net volts limit_a',
    'instrument': 'name visa timeout off',
    'step': 'name kind net nets do wait read ask by scale expect limits unit error seconds finds covers go_on',
    'proven': 'by date record',
}
RANGES = {     # kinds of worksheet.UNITS; every other number has to be 0 or more
    'any': 'probe.at pin.at support.at step.expect step.limits',
}


# ---- the board ------------------------------------------------------------------------------------------------

def numbers(node, name):
    c = child(node, name)
    return [float(v) for v in c[1:] if isinstance(v, str) and v.replace('.', '', 1).lstrip('-').isdigit()] if c else []


def shape_points(g):
    """Corner points of a drawn item, enough for its outline box."""
    if str(g[0]).endswith('circle'):
        (cx, cy), (ex, ey) = numbers(g, 'center'), numbers(g, 'end')
        r = math.hypot(ex - cx, ey - cy)
        return [(cx - r, cy - r), (cx + r, cy - r), (cx + r, cy + r), (cx - r, cy + r)]
    pts = [tuple(v[:2]) for v in (numbers(g, k) for k in ('start', 'mid', 'end')) if len(v) >= 2]
    if str(g[0]).endswith('rect') and len(pts) == 2:
        (a, b), (c, d) = pts
        pts = [(a, b), (c, b), (c, d), (a, d)]
    p = child(g, 'pts')
    return pts + ([tuple(float(v) for v in q[1:3]) for q in children(p, 'xy')] if p else [])


def box_of(pts):
    return min(p[0] for p in pts), min(p[1] for p in pts), max(p[0] for p in pts), max(p[1] for p in pts)


def turn(x, y, rot):
    a = math.radians(rot)
    return x * math.cos(a) + y * math.sin(a), -x * math.sin(a) + y * math.cos(a)


def on(layers, side, kind):
    return any(v in (f'{side}.{kind}', f'*.{kind}', f'F&B.{kind}') for v in layers)


class Board:
    """Pads, part outlines and holes of a .kicad_pcb, from the top left corner of its outline."""
    def __init__(self, path):
        tree = parse_sexpr(Path(path).read_text(encoding='utf-8'))
        if not tree or tree[0] != 'kicad_pcb':
            raise ValueError(f'{path} is not a KiCad board')
        edge = [q for g in tree if isinstance(g, list) and str(g[0]).startswith('gr_') and child(g, 'layer') == ['layer', 'Edge.Cuts'] for q in shape_points(g)]
        if not edge:
            raise ValueError(f'{path}: no outline on Edge.Cuts')
        x0, y0, x1, y1 = box_of(edge)
        self.size, self.pads, self.parts, self.holes = (x1 - x0, y1 - y0), [], [], []
        general = child(tree, 'general')
        self.thickness = (numbers(general, 'thickness') if general else [])[:1]
        for f in children(tree, 'footprint'):
            ref = next((p[2] for p in children(f, 'property') if p[1] == 'Reference'), '?')
            fx, fy, *r = numbers(f, 'at')
            rot = r[0] if r else 0
            place = lambda q: (fx - x0 + turn(*q, rot)[0], fy - y0 + turn(*q, rot)[1])
            for p in children(f, 'pad'):
                px, py, *pr = numbers(p, 'at')
                x, y = place((px, py))
                w, h = numbers(p, 'size')[:2]
                if round((pr[0] if pr else 0) / 90) % 2:
                    w, h = h, w
                layers, net = child(p, 'layers')[1:], child(p, 'net')
                hole = numbers(p, 'drill')
                pad = {'ref': ref, 'pin': p[1], 'x': x, 'y': y, 'w': w, 'h': h, 'net': net[-1] if net and len(net) > 1 else '', 'hole': hole[0] if hole else 0,
                       'plated': p[2] != 'np_thru_hole', 'open': [s for s in 'FB' if on(layers, s, 'Cu') and on(layers, s, 'Mask')], 'only': ref.startswith('TP')}
                (self.pads if pad['plated'] else self.holes).append(pad)
            for s in 'FB':
                pts = [place(q) for g in f if isinstance(g, list) and str(g[0]).startswith('fp_') and child(g, 'layer') == ['layer', f'{s}.CrtYd'] for q in shape_points(g)]
                if pts:
                    self.parts.append({'ref': ref, 'side': s, 'box': box_of(pts), 'point': ref.startswith(('TP', 'H', 'MH'))})


def plain(net):
    return net.rsplit('/', 1)[-1]


def same(name, net):
    return bool(net) and (name == net or name == plain(net))


def outside(x, y, box):
    """Distance from a point to a box, 0 inside it."""
    return math.hypot(max(box[0] - x, 0, x - box[2]), max(box[1] - y, 0, y - box[3]))


def pad_box(p):
    return p['x'] - p['w'] / 2, p['y'] - p['h'] / 2, p['x'] + p['w'] / 2, p['y'] + p['h'] / 2


# ---- the fixture ----------------------------------------------------------------------------------------------

class Fixture:
    def __init__(self, d, root):
        self.d = d
        f = d['fixture']
        if f['side'] not in ('top', 'bottom'):
            raise ValueError('[fixture] side must be "top" or "bottom": the side that the probes touch')
        self.side = 'F' if f['side'] == 'top' else 'B'
        self.types = d.get('probe_type', {})
        self.board, self.where = None, d.get('board', '')
        path = next((b / self.where for b in (root, root.parent, Path.cwd()) if self.where and (b / self.where).is_file()), None)
        if path:
            self.board = Board(path)
        self.probes = [self.aim(i, p) for i, p in enumerate(d.get('probe', []), 1)]

    def aim(self, i, p):
        """A probe row with its pad and place. at = "TP3", "J1.2", or [x, y] before the board exists."""
        t = self.types.get(p.get('type'))
        if t is None:
            raise ValueError(f'probe {i} ({p.get("net")}): type {p.get("type")!r} is not in [probe_type]')
        q = {**p, 'no': i, 't': t, 'pad': None, 'x': None, 'y': None, 'name': f'P{i} {p["net"]} at {p["at"] if isinstance(p["at"], str) else "x, y"}'}
        if isinstance(p['at'], list):
            q['x'], q['y'] = map(float, p['at'])
            if self.board:
                q['pad'] = next((b for b in self.board.pads if outside(q['x'], q['y'], pad_box(b)) == 0 and self.side in b['open']), None)
        elif self.board:
            ref, _, pin = p['at'].partition('.')
            found = [b for b in self.board.pads if b['ref'] == ref and (not pin or b['pin'] == pin)]
            found = [b for b in found if same(p['net'], b['net'])] or found
            n = int(p.get('nth', 1)) - 1
            if n < len(found):
                q['pad'], q['x'], q['y'] = found[n], found[n]['x'], found[n]['y']
        return q

    def lands(self, p):
        """A probe that meets an open pad of its own net on its side; before the board exists, as written."""
        return self.board is None or p['pad'] is not None and self.side in p['pad']['open'] and same(p['net'], p['pad']['net'])

    def reached(self, net):
        there = [p for p in self.probes if self.lands(p)] + self.d.get('cable', [])
        return any(same(net, p['net']) or same(p['net'], net) for p in there)


def access_rows(x, s):
    d, b = x.d, x.board
    pins = d.get('pin', [])
    if b is None:
        s.missing('board', f'{x.where or "board = the .kicad_pcb"}: not laid out yet or not found; places are not checked')
    else:
        x_play = pin_rows(x, s, pins)
        for p in x.probes:
            target_rows(x, s, p, x_play)
        near = [(p, q) for i, p in enumerate(x.probes) for q in x.probes[:i] if None not in (p['x'], q['x'])]
        for p, q in near:
            need, have = max(p['t']['pitch'], q['t']['pitch']), math.hypot(p['x'] - q['x'], p['y'] - q['y'])
            if have < need - 1e-6:
                s.row(f'P{q["no"]} to P{p["no"]}', round(have, 2), 'mm', f'>= {need:g}', False, 'the probe bodies do not fit side by side: smaller probe or another pad')
        if near:
            s.row('closest pair of probes', round(min(math.hypot(p['x'] - q['x'], p['y'] - q['y']) for p, q in near), 2), 'mm', note='each pair is held against the wider probe\'s pitch')
        nets = sorted({q['net'] for q in b.pads if q['net'] and not plain(q['net']).startswith(('unconnected', 'Net-('))})
        blind = [n for n in nets if not x.reached(n)]
        s.row('named nets that neither probe nor cable reaches', len(blind), f'of {len(nets)}', note=', '.join(plain(n) for n in blind[:20]) + (' ...' if len(blind) > 20 else ''))
    if not x.probes:
        s.missing('probes', '[[probe]] rows, or the answer that cables on the connectors are enough')
    grounds = [p for p in x.probes if x.lands(p) and p['net'] in d['fixture'].get('ground', ['GND'])]
    s.row('ground probes', len(grounds), '', '>= 2', len(grounds) >= 2, 'one carries the return current, one shows that the board really touches')
    for f in d.get('fast', []):
        hit = [p['name'] for p in x.probes if fnmatch(plain(p['net']), f['net'])]
        s.row(f'fast or sensitive net {f["net"]}', 'probed' if hit else 'left alone', '', 'no probe', not hit, f'{f.get("instead", "")}' + (f'; on it: {", ".join(hit)}' if hit else ''))
    steps = d.get('step', [])
    if not steps:
        s.missing('test steps', '[[step]]: without them nobody knows which nets the fixture has to reach')
    lost = {n: st['name'] for st in steps for n in step_nets(st) if not x.reached(n)}
    if steps:
        s.row('every net in a step is reached', len(lost), 'not reached', '0', not lost, '; '.join(f'{n} ({w})' for n, w in lost.items()))


def step_nets(st):
    return st.get('nets', [st['net']] if 'net' in st else [])


def pin_rows(x, s, pins):
    """Tooling pins against the board's holes. Returns the play that they leave."""
    b, play, seats = x.board, 0.0, []
    drills = b.holes + [p for p in b.pads if p['hole']]
    for i, pin in enumerate(pins, 1):
        px, py = pin['at']
        h = min(drills, key=lambda q: math.hypot(q['x'] - px, q['y'] - py), default=None)
        if h is None or math.hypot(h['x'] - px, h['y'] - py) > 0.2:
            s.row(f'tooling pin {i}', 'no hole', '', 'a hole in the board at its place', False, f'{px:g}, {py:g}')
            continue
        gap = h['hole'] - float(pin['d'])
        seats.append((px, py, float(pin['d'])))
        play = max(play, (gap + float(pin.get('hole_tol', 0.1))) / 2)
        s.row(f'tooling pin {i} in {h["ref"]}', f'{pin["d"]:g} in {h["hole"]:g}', 'mm', 'loose by 0.05 to 0.3', 0.05 - 1e-9 <= gap <= 0.3 + 1e-9, 'tighter sticks, looser misses pads')
        if h['plated']:
            s.row(f'tooling pin {i}: hole', 'plated', '', 'not plated', None, 'plating and solder change its size: use a hole without copper, or measure boards of the lot')
    if len(seats) < 2:
        s.row('tooling pins', len(seats), '', '>= 2 in holes of the board', False, 'the board edge is not accurate enough to aim probes')
        return play
    if len(seats) == 2:
        apart = math.dist(seats[0][:2], seats[1][:2])
        s.row('tooling pins apart', round(apart, 1), 'mm', '>= half the board diagonal', apart >= math.hypot(*b.size) / 2, 'close pins let the far end swing')
    w, h = b.size
    ways = {'turned by 180 degrees': lambda a, c: (w - a, h - c), 'upside down, left to right': lambda a, c: (w - a, c), 'upside down, top to bottom': lambda a, c: (a, h - c)}
    fits = [n for n, f in ways.items() if all(any(math.dist(f(a, c), (q['x'], q['y'])) <= 0.3 and q['hole'] > dia for q in drills) for a, c, dia in seats)]
    key = d_key(x.d)
    s.row('board goes in one way only', 'yes' if not fits else 'also ' + ', '.join(fits), '', 'one way', bool(not fits or key),
          key or ('' if not fits else 'move one tooling hole off the symmetry, or name in [fixture] keyed what stops the wrong way'))
    return play


def d_key(d):
    return str(d['fixture']['keyed']).strip() if sourced(d['fixture'], 'keyed') else ''


def target_rows(x, s, p, play):
    t, n, side = p['t'], p['name'], {'F': 'top', 'B': 'bottom'}[x.side]
    known = sourced(t)
    if p['pad'] is None:
        s.row(n, 'no pad', '', f'an open pad on the {side}', False, 'not on the board, or covered by solder mask')
        return
    q, bad = p['pad'], []
    if not same(p['net'], q['net']):
        bad.append(f'the pad is on {q["net"] or "no net"}')
    if x.side not in q['open']:
        bad.append(f'the pad is on the other side: the probes are on the {side}')
    if bad:
        s.row(n, 'wrong', '', f'{p["net"]}, open on the {side}', False, '; '.join(bad))
        return
    stack = play + P['board_tol'] + P['plate_tol'] + float(t.get('wobble', P['wobble']))
    half = min(q['w'], q['h']) / 2
    s.row(f'{n}: pad half width', round(half, 2), 'mm', f'>= {stack:.2f} (all position errors)', tri(half >= stack - 1e-9, known),
          'through-hole joint: needs a cup, crown or star tip' if q['hole'] else '')
    foreign = [(outside(p['x'], p['y'], pad_box(o)), o) for o in x.board.pads if x.side in o['open'] and o['net'] != q['net']]
    if foreign:
        have, o = min(foreign, key=lambda v: v[0])
        need = stack + float(t['tip']) / 2
        s.row(f'{n}: tip to the next net', round(have, 2), 'mm', f'>= {need:.2f}', tri(have >= need, known), f'{o["ref"]}.{o["pin"]} {plain(o["net"])}')
    own = [r for r in x.board.parts if r['side'] == x.side and r['ref'] != q['ref'] and not r['point']]
    if own:
        have, r = min(((outside(p['x'], p['y'], r['box']), r) for r in own), key=lambda v: v[0])
        need = float(t['body']) / 2 + P['part_gap']
        s.row(f'{n}: to the nearest part', round(have, 2), 'mm', f'>= {need:g}', tri(have >= need, known), r['ref'])
    edge = min(p['x'], p['y'], x.board.size[0] - p['x'], x.board.size[1] - p['y'])
    s.row(f'{n}: to the board edge', round(edge, 2), 'mm', f'>= {P["edge"]:g}', edge >= P['edge'] - 1e-9)


def build_rows(x, s):
    d, f = x.d, x.d['fixture']
    used = {p['type'] for p in x.probes}
    if 'gap' not in f:
        s.missing('probe stroke', '[fixture] gap: probe plate to board, clamped')
    for name in sorted(used):
        t = x.types[name]
        if 'gap' in f:
            press, tol = float(t['stands']) - float(f['gap']), float(f.get('gap_tol', 0.3))
            lo, hi = float(t['working']) * 0.5, float(t['travel']) * P['travel_max']
            s.row(f'{name}: pressed in', f'{press - tol:.2f} to {press + tol:.2f}', 'mm', f'{lo:.2f} to {hi:.2f}', tri(press - tol >= lo - 1e-9 and press + tol <= hi + 1e-9, sourced(t), sourced(f, 'gap_source')),
                  f'stands {t["stands"]:g} above the plate, gap {f["gap"]:g} +/-{tol:g}')
        amps = [(float(p['amps']) / int(p.get('count', 1)), p) for p in x.probes if p['type'] == name and 'amps' in p]
        if amps:
            a, p = max(amps, key=lambda v: v[0])
            s.row(f'{name}: current in one probe', round(a, 2), 'A', f'<= {P["probe_current"] * t["amps"]:g} ({P["probe_current"]:g} of its rating)', tri(a <= P['probe_current'] * t['amps'] + 1e-9, sourced(t)), p['name'])
    if 'gap' in f:
        if 'below' in f:
            s.row('parts and leads clear the probe plate', round(float(f['gap']) - float(f.get('gap_tol', 0.3)) - float(f['below']), 2), 'mm', '>= 0.5',
                  tri(float(f['gap']) - float(f.get('gap_tol', 0.3)) - float(f['below']) >= 0.5, sourced(f, 'below_source')), 'or cut pockets for them and say so in below_source')
        else:
            s.missing('parts and leads clear the probe plate', '[fixture] below: the tallest thing on the probed side, solder joints included')
    force = sum(float(p['t']['force']) for p in x.probes)
    if x.probes:
        known = all(sourced(x.types[n]) for n in used)
        if 'clamp_n' in f:
            s.row('clamp force', f['clamp_n'], 'N', f'>= {force * P["clamp_margin"]:.1f} ({P["clamp_margin"]:g} x {force:.1f} of the probes)',
                  tri(f['clamp_n'] >= force * P['clamp_margin'], known, sourced(f, 'clamp_source')))
        else:
            s.missing('clamp force', f'[fixture] clamp_n: the probes push with {force:.1f} N')
        bend_rows(x, s, known)
    if not d_key(d) and x.board is None:
        s.missing('board goes in one way only', 'the board, or [fixture] keyed')
    safety_rows(x, s)
    step_rows(x, s)
    for q in d.get('open', []):
        s.row(f'open: {q}', None, '', 'answered', None)


def bend_rows(x, s, known):
    press = [r for r in x.d.get('support', []) if r.get('on', 'press') == 'press']
    if not press:
        s.row('pressers opposite the probes', 0, '', '>= 1', False, '[[support]] on = "press": without them the board bends between its edges')
        return
    if x.board:
        far = 'F' if x.side == 'B' else 'B'
        for r in x.d['support']:
            side = far if r.get('on', 'press') == 'press' else x.side
            (cx, cy), rad = r['at'], float(r['d']) / 2
            hit = {q['ref'] for q in x.board.parts if q['side'] == side and outside(cx, cy, q['box']) < rad and not q['ref'].startswith(('H', 'MH'))}
            hit |= {q['ref'] for q in x.board.pads if side in q['open'] and outside(cx, cy, pad_box(q)) < rad}
            out = min(cx, cy, x.board.size[0] - cx, x.board.size[1] - cy) < 0
            s.row(f'{r.get("on", "press")} at {cx:g}, {cy:g}', 'off the board' if out else 'free' if not hit else 'on ' + ', '.join(sorted(hit)[:5]), '', 'bare board', not hit and not out)
    aimed = [p for p in x.probes if p['x'] is not None]
    if not aimed:
        s.missing('board bending', 'the places of the probes')
        return
    t = float(x.d['fixture'].get('board_thickness') or ((x.board.thickness if x.board else []) or [1.6])[0])
    worst = (0, 0, None)
    for p in aimed:
        d = min(math.dist((p['x'], p['y']), r['at']) for r in press)
        f = sum(float(q['t']['force']) for q in aimed if math.dist((p['x'], p['y']), (q['x'], q['y'])) <= max(d, 1))
        # one-sided strip, as wide as twice its length d: strain 3 F / (E t^2), sag 2 F d^2 / (E t^3)
        e = P['e_board_gpa'] * 1e3
        worst = max(worst, (3e6 * f / (e * t * t), 2 * f * d * d / (e * t ** 3), p['name']), key=lambda v: v[0])
    u, sag, name = worst
    lim = P['strain_ue']
    s.row('board bending, estimate', round(u), 'microstrain', f'<= {lim:g}; above {lim / 2:g} measure it', False if u > lim else (None if u > lim / 2 or not known else True),
          f'{name}, sags about {sag:.2f} mm; strip estimate, high side. Add pressers near the probes. A strain gauge on the first fixture settles it')


def safety_rows(x, s):
    sup, saf = x.d.get('supply', []), x.d.get('safety', {})
    volts = max([float(v['volts']) for v in sup] + [float(p.get('volts', 0)) for p in x.probes] + [float(saf.get('max_volts', 0))], default=0)

    def named(key, what, why):
        t = str(saf.get(key, '')).strip()
        s.row(what, t[:60] or None, '', 'named', True if sourced(saf, key) else None, why)
    if not sup:
        s.missing('supplies', '[[supply]] net, volts, limit_a')
    for v in sup:
        if 'limit_a' in v:
            s.row(f'supply {v["net"]}: current limit', v['limit_a'], 'A', 'set, from the predicted current', tri(True, sourced(v)), str(v.get('source', '')))
        else:
            s.missing(f'supply {v["net"]}: current limit', 'limit_a: a shorted board must not burn')
    if volts > P['interlock_v']:
        named('interlock', f'cover interlock ({volts:g} V)', 'opens the supply in hardware, not through the test program')
    named('discharge', 'board emptied before the lid opens', 'how, and what shows that it is empty; "none needed: ..." with the reason is an answer')
    named('stop', 'what the operator hits when it smokes', 'one switch that removes every supply')


KINDS = ('contact', 'unpowered', 'power', 'program', 'measure', 'manual', 'off')


def step_rows(x, s):
    steps, tools = x.d.get('step', []), {t['name']: t for t in x.d.get('instrument', [])}
    if not steps:
        return
    kinds = [st.get('kind') for st in steps]
    bad = sorted({str(k) for k in kinds if k not in KINDS})
    if bad:
        raise ValueError(f'step kind {", ".join(bad)}: use one of {", ".join(KINDS)}')
    on_at = next((i for i, k in enumerate(kinds) if k == 'power'), len(steps))
    s.row('contact is proven first', kinds[0], '', 'contact', kinds[0] == 'contact', 'a board that does not touch reads like a board without shorts')
    before = [n for st in steps[:on_at] if st['kind'] == 'unpowered' for n in step_nets(st)]
    for v in x.d.get('supply', []):
        ok = any(same(n, v['net']) or same(v['net'], n) for n in before)
        s.row(f'{v["net"]}: checked for shorts before power', 'yes' if ok else 'no', '', 'yes', ok)
    if 'power' in kinds or x.d.get('supply'):
        s.row('last step switches off', kinds[-1], '', 'off', kinds[-1] == 'off')
    for st in steps:
        n, lim = f'step {st["name"]}', st.get('limits')
        if not st.get('finds'):
            s.missing(f'{n}: what it finds', 'finds = the assembly fault that this step catches; a step that catches none only costs time')
        if lim is None:
            if st['kind'] in ('contact', 'unpowered', 'measure'):
                s.missing(f'{n}: limits', 'limits = [low, high]')
            continue
        lo, hi = map(float, lim)
        if not lo < hi:
            s.row(f'{n}: limits', f'{lo:g} to {hi:g}', st.get('unit', ''), 'low below high', False)
            continue
        if 'expect' in st:
            s.row(f'{n}: a good board', st['expect'], st.get('unit', ''), f'{lo:g} to {hi:g}', tri(lo <= st['expect'] <= hi, sourced(st)), str(st.get('source', 'no source for the prediction and the limits')))
        else:
            s.missing(f'{n}: a good board', 'expect: the predicted reading')
        if st['kind'] == 'unpowered' and math.isinf(hi):
            s.row(f'{n}: upper limit', 'none', '', 'finite', None, 'an open probe passes too: give the highest reading of a good board')
        if 'read' not in st and 'by' not in st:
            continue
        tool = tools.get(st.get('by') or st['read'][0])
        if tool is None:
            s.missing(f'{n}: instrument', f'[[instrument]] named {st.get("by") or st["read"][0]}')
        elif 'error' not in st:
            s.missing(f'{n}: measuring error', 'error: at this reading and range, from the instrument\'s datasheet, wiring included')
        else:
            band = (hi - lo) / 2 if not math.isinf(hi - lo) else abs(st.get('expect', lo) - (lo if math.isinf(hi) else hi))
            ratio = band / float(st['error']) if st['error'] else math.inf
            s.row(f'{n}: limits against measuring error', round(ratio, 1), 'x', f'>= {P["accuracy_ratio"]:g}', tri(ratio >= P['accuracy_ratio'] - 1e-9, sourced(tool)), tool['name'])
    total = sum(float(st.get('seconds', 0)) for st in steps)
    f = x.d['fixture']
    if 'seconds_max' in f:
        s.row('time for one board', round(total), 's', f'<= {f["seconds_max"]:g}', tri(total <= f['seconds_max'], all('seconds' in st for st in steps)), 'loading and scanning not included unless they are steps')
    else:
        s.row('time for one board', round(total), 's', note='steps that give seconds')


def check(d, root, access=False):
    x, s = Fixture(d, root), Sheet()
    access_rows(x, s)
    if not access:
        build_rows(x, s)
    return x, s


def points(path):
    b = Board(path)
    by = {}
    for p in b.pads:
        if p['net']:
            by.setdefault(p['net'], []).append(p)
    out = [f'# Where a probe can land: {path}', f'{b.size[0]:g} x {b.size[1]:g} mm. Test points first, then through-hole joints of 1 mm and up. Pads of parts that are soldered flat are not targets.', '',
           '| Net | Top | Bottom |', '|---|---|---|']
    count = {'F': 0, 'B': 0}
    for net in sorted(by, key=lambda n: plain(n).lower()):
        cell = {}
        for s in 'FB':
            c = sorted((q for q in by[net] if s in q['open'] and (q['only'] or q['hole'] and min(q['w'], q['h']) >= 1)), key=lambda q: not q['only'])
            count[s] += bool(c)
            cell[s] = ', '.join(f'{q["ref"]}{"" if q["only"] else "." + q["pin"]} ({q["x"]:.1f}, {q["y"]:.1f}, {min(q["w"], q["h"]):g} mm)' for q in c[:3]) + (f' +{len(c) - 3}' if len(c) > 3 else '')
        out.append(f'| {plain(net)} | {cell["F"] or "-"} | {cell["B"] or "-"} |')
    out += ['', f'Reached from the top: {count["F"]} of {len(by)} nets. From the bottom: {count["B"]} of {len(by)}.',
            'Holes without copper, for tooling pins: ' + (', '.join(f'{h["ref"]} ({h["x"]:g}, {h["y"]:g}, {h["hole"]:g} mm)' for h in b.holes) or 'none')]
    return '\n'.join(out)


# ---- drawings -------------------------------------------------------------------------------------------------

def plate_holes(x, which):
    """(x, y, diameter, label) in board coordinates, as seen from the top of the board."""
    if which == 'press':
        return [(*r['at'], float(r['d']), f'press {i}') for i, r in enumerate(x.d.get('support', []), 1) if r.get('on', 'press') == 'press']
    out = [(p['x'], p['y'], float(p['t']['hole']), f'P{p["no"]} {plain(p["net"])}') for p in x.probes if p['x'] is not None and x.lands(p)]
    out += [(*r['at'], float(r['d']), f'pin {i}') for i, r in enumerate(x.d.get('pin', []), 1)]
    return out + [(*r['at'], float(r['d']), f'support {i}') for i, r in enumerate(x.d.get('support', []), 1) if r.get('on') == 'probe']


def view(x, which, from_wiring=False):
    """Holes as somebody sees the plate from its board side, or from behind it. Only one of the two is mirrored."""
    w = x.board.size[0]
    below = (which == 'probe') == (x.side == 'B')      # this plate lies under the board: its board side is seen from the top
    mirror = below == from_wiring
    return [((w - a if mirror else a), b, d, n) for a, b, d, n in plate_holes(x, which)]


def svg(x, holes, title, ok):
    (w, h), m = x.board.size, 24
    W, H = max(w + 2 * m, 200), h + 2 * m + 6 * (len(holes) + 2)
    t = lambda a, b, v, k='': f'<text x="{a:.2f}" y="{b:.2f}" {k}>{escape(str(v))}</text>'
    e = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W:g}mm" height="{H:g}mm" viewBox="0 0 {W:g} {H:g}" font-family="Arial, sans-serif" font-size="3">',
         f'<rect width="{W:g}" height="{H:g}" fill="#fff"/>', t(m, 5, title.split(': ')[0], 'font-size="3.4"'), t(m, 9.5, title.split(': ')[-1], 'font-weight="bold" font-size="4"'),
         t(m, 13.5, f'mm, from the top left corner of the board outline ({w:g} x {h:g}) in this view. Not to be scaled.')]
    if not ok:
        e.append(t(m, 19, 'NOT FOR MANUFACTURE: fixture_check.py is not all PASS', 'fill="#b00020" font-weight="bold" font-size="4.2"'))
    e.append(f'<rect x="{m}" y="{m}" width="{w:g}" height="{h:g}" fill="none" stroke="#777" stroke-width="0.3" stroke-dasharray="2 1"/>')
    for i, (a, b, d, n) in enumerate(holes, 1):
        e += [f'<circle cx="{m + a:.3f}" cy="{m + b:.3f}" r="{d / 2:g}" fill="none" stroke="#000" stroke-width="0.25"/>', t(m + a + d / 2 + 0.4, m + b - 0.6, i, 'font-weight="bold" font-size="2.6"')]
    y = h + 2 * m
    for c, v in ((0, 'No.'), (10, 'x'), (26, 'y'), (42, 'Diameter'), (62, 'What')):
        e.append(t(m + c, y, v, 'font-weight="bold"'))
    for i, (a, b, d, n) in enumerate(holes, 1):
        e += [t(m + c, y + 6 * i, v) for c, v in ((0, i), (10, f'{a:.2f}'), (26, f'{b:.2f}'), (42, f'{d:g}'), (62, n))]
    return '\n'.join(e + ['</svg>'])


def dxf(x, holes, title, ok):
    w, h = x.board.size
    out = ['0', 'SECTION', '2', 'HEADER', '9', '$ACADVER', '1', 'AC1009', '0', 'ENDSEC', '0', 'SECTION', '2', 'ENTITIES']
    c = [(0, 0), (w, 0), (w, h), (0, h), (0, 0)]
    for a, b in zip(c, c[1:]):
        out += ['0', 'LINE', '8', 'BOARD_OUTLINE_REFERENCE', '10', f'{a[0]:.3f}', '20', f'{a[1]:.3f}', '11', f'{b[0]:.3f}', '21', f'{b[1]:.3f}']
    text = lambda a, b, v, z: ['0', 'TEXT', '8', 'TEXT', '10', f'{a:.3f}', '20', f'{b:.3f}', '40', str(z), '1', str(v).encode('ascii', 'replace').decode()]
    for a, b, d, n in holes:
        out += ['0', 'CIRCLE', '8', 'HOLES' if ok else 'NOT_FOR_MANUFACTURE', '10', f'{a:.3f}', '20', f'{h - b:.3f}', '40', f'{d / 2:.3f}'] + text(a + d / 2 + 0.4, h - b + 0.4, n, 1.5)
    return '\n'.join(out + text(0, h + 4, title + ', mm' + ('' if ok else ', NOT FOR MANUFACTURE'), 3) + ['0', 'ENDSEC', '0', 'EOF', ''])


def draw(x, out, ok):
    if x.board is None:
        raise ValueError('draw needs the board file')
    out.mkdir(parents=True, exist_ok=True)
    name, done = x.d.get('name', 'fixture'), []
    for which in ('probe', 'press'):
        holes, title = view(x, which), f'{name}: {which} plate, seen from the side that faces the board'
        if holes:
            (out / f'{which}-plate.svg').write_text(svg(x, holes, title, ok), encoding='utf-8')
            (out / f'{which}-plate.dxf').write_text(dxf(x, holes, title, ok), encoding='utf-8')
            done.append(f'{which}-plate.svg, .dxf')
    (out / 'wiring-side.svg').write_text(svg(x, view(x, 'probe', True), f'{name}: probe plate, seen from the wiring side (mirrored)', ok), encoding='utf-8')
    with (out / 'wiring.csv').open('w', newline='', encoding='utf-8') as fh:
        c = csv.writer(fh)
        c.writerow(['probe', 'net', 'lands on', 'x', 'y', 'type', 'amps', 'wire', 'goes to'])
        for p in x.probes:
            c.writerow([f'P{p["no"]}', p['net'], p['at'], *('' if v is None else f'{v:.2f}' for v in (p['x'], p['y'])), p['type'], p.get('amps', ''), p.get('wire', ''), p.get('to', '')])
    lost = [f'P{p["no"]}' for p in x.probes if not x.lands(p)]
    return done + ['wiring-side.svg', 'wiring.csv'] + ([f'NOT DRAWN, no pad to land on: {" ".join(lost)}'] if lost else [])


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('what', choices=['points', 'access', 'check', 'draw'])
    ap.add_argument('file')
    ap.add_argument('--policy')
    ap.add_argument('--json', action='store_true')
    ap.add_argument('-o', '--out', default='test/fixture')
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0].endswith('.toml'):         # release_check.py calls every checker with the file first
        argv.insert(0, 'access')
    a = ap.parse_args(argv)
    try:
        if a.what == 'points':
            print(points(a.file))
            return 0
        d = worksheet.read(a.file, KEYS, RANGES)
        limits, pnote = load_policy(a.policy)
        P.update(limits)
        x, s = check(d, Path(a.file).resolve().parent, a.what == 'access')
        worksheet.finish(s, d)
        title = 'Test fixture, board access' if a.what == 'access' else 'Test fixture'
        text, c = worksheet.render(title, 'fixture_check', d.get('name', Path(a.file).stem), s, pnote)
        code = worksheet.exit_code(c)
        if a.what == 'draw':
            done = draw(x, Path(a.out), code == 0)
            print(f'{a.out}: {", ".join(done)}\nfixture_check: {c["FAIL"]} FAIL, {c["UNVERIFIED"]} UNVERIFIED' + ('' if code == 0 else ': every sheet says NOT FOR MANUFACTURE'))
            return code
    except worksheet.BAD_INPUT as e:
        return worksheet.bad_input('fixture_check', e)
    print(worksheet.as_json(s, c) if a.json else text)
    return code


if __name__ == '__main__':
    sys.exit(main())
