#!/usr/bin/env python3
"""enclosure_check.py - does the board fit its box, with its cables, voltages and holes? And the drawing to drill it.

    python3 <plugin>/scripts/enclosure_check.py check design/enclosure.toml [--policy design/policy.toml] [--json]
    python3 <plugin>/scripts/enclosure_check.py draw  design/enclosure.toml [-o mech]     # one SVG and one DXF per face

One file (template: templates/enclosure.toml), millimetres. Everything is seen from the lid with the lid off:
x to the right, y down, both from the inside top left corner of the box; z from the inside of the floor up to the lid.
Places on the board are from the board's top left corner, as in design/board.toml.

  [box]        inside size, wall, material, ip, bonding of box and lid, source
  [tolerance]  box, board (place on its standoffs), hole (place and size)
  [board]      place in the box, size, thickness, standoff, leads under it; file = design/board.toml is compared
  [[part]]     tall, hot or edge parts: place, size, height; through = a hole it reaches into
  [[post]]     what already stands in the box: screw posts, ribs
  [[live]]     distance from a voltage to metal, to the lid, floor, wall or screw head, against the needed one
  [[cable]]    room from a connector to the wall for the plug and the bend
  [[opening]]  every hole: face, place (at, or over = part), shape, what goes in, its IP, room inside and outside
  required     ip = the rating the product needs

Values without a source, or with a placeholder, never pass: UNVERIFIED. `draw` marks every sheet NOT FOR MANUFACTURE
until the check is all PASS.
Exit code: 0 all PASS, 1 any FAIL, 2 bad input, 3 only UNVERIFIED rows left.
Python 3.11+, standard library only.
"""
import argparse, math, sys, tomllib
from functools import partial
from html import escape
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import worksheet  # noqa: E402
from worksheet import Sheet, sourced, tri  # noqa: E402

DEFAULTS = {  # also in templates/policy.toml [enclosure]
    'air_gap': 1.0,            # mm left between anything and anything after all tolerances
    'web': 3.0,                # mm of material left between two holes, and between a hole and the inside corner
    'bond_above_v': 60.0,      # a metal box with more than this inside needs a bonding point, on the lid too
}
P = dict(DEFAULTS)
load_policy = partial(worksheet.load_policy, section='enclosure', defaults=DEFAULTS)
KEYS = {
    '': 'name open',
    'required': 'ip',
    'box': 'inside wall material finish ip max_volts bond_box bond_lid',
    'tolerance': 'box board hole',
    'board': 'at size standoff thickness leads holes file',
    'part': 'ref at size side height height_tol through touches fixing',
    'post': 'name at size to_z',
    'live': 'name to volts distance tolerance need insulation',
    'cable': 'ref to room',
    'opening': 'name kind face at over z d size nut_d part_d depth mates ip cable_d clamps',
}
RANGES = {     # kinds of worksheet.UNITS; every other number has to be 0 or more
    'any': 'board.at board.holes part.at post.at opening.at opening.z opening.depth',
}
FACES = {'lid': (0, 1), 'back': (0, 1), 'left': (1, 2), 'right': (1, 2), 'top': (0, 2), 'bottom': (0, 2)}
MIRRORED = {'back', 'right', 'top'}     # seen from outside, the first axis runs from right to left


def least(have, need):
    return have >= need - 1e-9


class Box:
    def __init__(self, d, root):
        self.d, self.root = d, root
        self.inside = [float(v) for v in d['box']['inside']]
        self.wall = float(d['box']['wall'])
        self.tol = {k: float(d.get('tolerance', {}).get(k, 0)) for k in ('box', 'board', 'hole')}
        b = d['board']
        self.at, self.size = [float(v) for v in b['at']], [float(v) for v in b['size']]
        self.floor = float(b['standoff'])                    # underside of the board
        self.top = self.floor + float(b['thickness'])        # component side
        self.parts = {p['ref']: p for p in d.get('part', [])}

    def span(self, p):
        """A part's box in box coordinates: x0, y0, x1, y1, z of its top."""
        cx, cy = self.at[0] + p['at'][0], self.at[1] + p['at'][1]
        w, h = p['size']
        if p.get('side') == 'bottom':
            return cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2, self.floor - float(p['height'])
        return cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2, self.top + float(p['height']) + float(p.get('height_tol', 0))

    def centre(self, o):
        """An opening's centre on its face, in the two box axes of that face."""
        if 'over' not in o:
            return [float(v) for v in o['at']]
        p = self.parts[o['over']]
        x, y = self.at[0] + p['at'][0], self.at[1] + p['at'][1]
        z = o.get('z', self.top + float(p['height']) / 2)
        return [(x, y, z)[a] for a in FACES[o['face']]]


def radius(o):
    """Half size of an opening's hole in both axes."""
    return (o['d'] / 2, o['d'] / 2) if 'd' in o else (o['size'][0] / 2, o['size'][1] / 2)


def claim(o):
    """Half size of what sits on the outside or inside: nut, flange or key; at least the hole."""
    k = float(o.get('nut_d', 0)) / 2
    return max(k, radius(o)[0]), max(k, radius(o)[1])


def fit_rows(x, s):
    d, known = x.d, (sourced(x.d['box']), sourced(x.d['board']))
    need = x.tol['box'] + x.tol['board'] + P['air_gap']
    lacks = [k for k in ('box', 'board', 'hole') if k not in d.get('tolerance', {})]
    if lacks:
        s.missing('tolerances', f'[tolerance] {", ".join(lacks)}: without them every gap below is the nominal one')
    overhang = {}
    for p in x.parts.values():
        a = x.span(p)
        for side, out in (('left', x.at[0] - a[0]), ('top', x.at[1] - a[1]), ('right', a[2] - x.at[0] - x.size[0]), ('bottom', a[3] - x.at[1] - x.size[1])):
            if out > overhang.get(side, (0, ''))[0]:
                overhang[side] = (out, p['ref'])
    gaps = {'left': x.at[0], 'top': x.at[1], 'right': x.inside[0] - x.at[0] - x.size[0], 'bottom': x.inside[1] - x.at[1] - x.size[1]}
    for side, g in gaps.items():
        out, ref = overhang.get(side, (0, ''))
        touches = any(p.get('touches') == side for p in x.parts.values())
        s.row(f'board to {side} wall', round(g - out, 2), 'mm', f'>= {0 if touches else need:g}', tri(least(g - out, 0 if touches else need), *known),
              '; '.join(n for n in (f'{ref} stands {out:g} mm over the edge' if ref else '', 'a part is fixed to this wall' if touches else '') if n))
    s.row('underside of the board to the floor', round(x.floor - float(d['board'].get('leads', 0)), 2), 'mm', f'>= {need:g}',
          tri(least(x.floor - float(d['board'].get('leads', 0)), need), 'leads' in d['board'], *known), f'standoff {x.floor:g}, leads {d["board"].get("leads", "not given: board.leads")}; voltages need more: [[live]]')
    if not x.parts:
        s.missing('height', '[[part]] for the tallest parts and everything at an edge')
    for p in x.parts.values():
        x0, y0, x1, y1, z = x.span(p)
        if p.get('side') == 'bottom':
            s.row(f'{p["ref"]} to the floor', round(z, 2), 'mm', f'>= {need:g}', tri(least(z, need), sourced(p), *known))
        elif not p.get('through'):
            s.row(f'{p["ref"]} to the lid', round(x.inside[2] - z, 2), 'mm', f'>= {need:g}', tri(least(x.inside[2] - z, need), sourced(p), *known),
                  f'{x.floor:g} standoff + {x.top - x.floor:g} board + {z - x.top:g} part in {x.inside[2]:g}')
    for q in d.get('post', []):
        w, h = q['size']
        px, py = q['at']
        ob = [('board', x.at[0], x.at[1], x.at[0] + x.size[0], x.at[1] + x.size[1])] if q.get('to_z', 1e9) > x.floor else []
        ob += [(p['ref'], *x.span(p)[:4]) for p in x.parts.values()]
        hit = [n for n, x0, y0, x1, y1 in ob if x0 - need < px + w / 2 and px - w / 2 < x1 + need and y0 - need < py + h / 2 and py - h / 2 < y1 + need]
        s.row(f'post {q.get("name", q["at"])}', 'clear' if not hit else 'hits', '', f'{need:g} mm free', tri(not hit, *known), ', '.join(hit))
    f = d['board'].get('file')
    if f:
        path = next((b / f for b in (x.root, x.root.parent, Path.cwd()) if (b / f).exists()), None)
        if path is None:
            s.missing('board drawing', f'{f}: not found')
        else:
            b = tomllib.loads(path.read_text())['board']
            same = [float(v) for v in b.get('outline', [])] == x.size
            s.row('outline same as the layout table', str(b.get('outline')), 'mm', str(d['board']['size']), same, f)
            theirs = sorted(tuple(map(float, h['at'])) for h in b.get('holes', []))
            ours = sorted(tuple(map(float, h)) for h in d['board'].get('holes', []))
            s.row('mounting holes same as the layout table', len(theirs), '', len(ours), theirs == ours, '' if theirs == ours else f'{theirs} against {ours}')


def voltage_rows(x, s):
    box = x.d['box']
    metal = str(box.get('material', '')).lower() not in ('plastic', 'abs', 'polycarbonate', 'gfrp', 'polyester')
    live = x.d.get('live', [])
    vmax = max([float(v['volts']) for v in live], default=0)
    for v in live:
        have = float(v['distance']) - float(v.get('tolerance', x.tol['board'] + x.tol['box']))
        if 'need' not in v:
            s.row(f'{v["name"]} ({v["volts"]:g} V) to {v["to"]}', round(have, 2), 'mm', 'needed distance not known yet', None, 'need and need_source from design/hv-emc.toml')
            continue
        s.row(f'{v["name"]} ({v["volts"]:g} V) to {v["to"]}', round(have, 2), 'mm', f'>= {float(v["need"]):g} ({v.get("insulation", "insulation grade not given")})',
              tri(least(have, float(v['need'])), sourced(v, 'need_source'), sourced(v), v.get('insulation')), 'after tolerances; ' + str(v.get('need_source', 'need_source not given')))
    if box.get('max_volts', 0) > P['bond_above_v'] and not live:
        s.missing('voltages to the box', '[[live]]: every net above the limit to floor, walls, lid and screw heads')
    if metal and max(vmax, float(box.get('max_volts', 0))) > P['bond_above_v']:
        for what in ('bond_box', 'bond_lid'):
            t = str(box.get(what, '')).strip()
            s.row({'bond_box': 'box bonded to earth', 'bond_lid': 'lid bonded to earth'}[what], t or None, '', 'a named joint',
                  (True if sourced(box, what) else None) if t else False, 'lid screws through paint or a gasket are not a bond')


def ip_digits(v):
    t = str(v).upper().replace('IP', '').strip()
    return tuple(0 if c == 'X' else int(c) for c in t[:2])


def ip_ok(have, need):
    h, n = ip_digits(have), ip_digits(need)
    # 7 and 8 are immersion tests: they say nothing about jets (5, 6) unless both are marked, as in IP66/IP67
    marks = [ip_digits(p) for p in str(have).split('/')]
    water = any(m[1] == n[1] or (m[1] > n[1] and (m[1] <= 6 or n[1] < 5 or m[1] == 8 and n[1] == 7)) for m in marks)
    return h[0] >= n[0] and water


def opening_rows(x, s):
    need_ip = x.d.get('required', {}).get('ip')
    if need_ip:
        have = x.d['box'].get('ip')
        s.row('box as bought', have, '', f'{need_ip}', tri(ip_ok(have, need_ip), sourced(x.d['box'])) if have else False,
              'as sold, before holes' if have else 'the box has no rating')
    for c in x.d.get('cable', []):
        p = x.parts[c['ref']]
        x0, y0, x1, y1, _ = x.span(p)
        have = {'left': x0, 'top': y0, 'right': x.inside[0] - x1, 'bottom': x.inside[1] - y1}[c['to']] - x.tol['box'] - x.tol['board']
        s.row(f'{c["ref"]} to the {c["to"]} wall: plug, bend, gland', round(have, 2), 'mm', f'>= {float(c["room"]):g}', tri(least(have, float(c['room'])), sourced(c), sourced(p)),
              c.get('source', 'room needed has no source'))
    done = []
    for o in x.d.get('opening', []):
        n = o['name']
        u, v = x.centre(o)
        a, b = FACES[o['face']]
        size = (x.inside[a], x.inside[b])
        first = len(s.rows)
        cu, cv = claim(o)
        room = min(u - cu, v - cv, size[0] - u - cu, size[1] - v - cv) - x.tol['hole']
        s.row(f'{n}: inside the {o["face"]} face', round(room, 2), 'mm', f'>= {P["web"]:g} from hole or nut to the corner', tri(least(room, P['web']), sourced(o)))
        for face, m, mu, mv, mcu, mcv in done:
            if face == o['face']:
                gap = max(abs(u - mu) - cu - mcu, abs(v - mv) - cv - mcv) if 'size' in o else math.hypot(u - mu, v - mv) - cu - mcu
                if not least(gap, P['web']):
                    s.row(f'{n} to {m}', round(gap, 2), 'mm', f'>= {P["web"]:g}', False, 'nuts or holes too close')
        done.append((o['face'], n, u, v, cu, cv))
        if 'over' in o:
            p = x.parts[o['over']]
            if 'part_d' in o:
                play = (min(radius(o)) * 2 - float(o['part_d'])) / 2
                stack = x.tol['box'] + x.tol['board'] + x.tol['hole']
                s.row(f'{n}: play around {o["over"]}', round(play, 2), 'mm', f'>= {stack:g} (all tolerances)', tri(least(play, stack), sourced(o)))
            else:
                s.missing(f'{n}: play around {o["over"]}', 'part_d: size of what comes through the hole')
        if 'depth' in o:                        # what hangs into the box behind the hole
            clash, depth = [], float(o['depth'])
            box = {'lid': (u - cu, v - cv, u + cu, v + cv, x.inside[2] - depth)}.get(o['face'])
            if box:
                tall = [('board', x.at[0], x.at[1], x.at[0] + x.size[0], x.at[1] + x.size[1], x.top)]
                tall += [(p['ref'], *x.span(p)) for p in x.parts.values() if p.get('side') != 'bottom']
                g = P['air_gap']
                clash = [m for m, x0, y0, x1, y1, z in tall if x0 - g < box[2] and box[0] < x1 + g and y0 - g < box[3] and box[1] < y1 + g and z + g > box[4]]
            else:
                lo = {'left': (0, depth), 'right': (x.inside[0] - depth, x.inside[0]), 'top': (0, depth), 'bottom': (x.inside[1] - depth, x.inside[1])}[o['face']] if o['face'] != 'back' else None
                for m, p in x.parts.items():
                    x0, y0, x1, y1, z = x.span(p)
                    if lo is None or m == o.get('mates'):
                        continue
                    along = (y0, y1) if a == 1 else (x0, x1)
                    into = (x0, x1) if a == 1 else (y0, y1)
                    if into[0] < lo[1] and lo[0] < into[1] and along[0] < u + cu and u - cu < along[1] and z > v - cv and x.top < v + cv:
                        clash.append(m)
            s.row(f'{n}: room behind', f'{depth:g} deep', 'mm', 'clear of board and parts', tri(not clash, sourced(o)), ('hits ' + ', '.join(clash)) if clash else '')
        else:
            s.missing(f'{n}: room behind', 'depth: how far it reaches into the box, with its wires')
        if need_ip:
            have = o.get('ip')
            s.row(f'{n}: seal', have, '', f'{need_ip}', tri(ip_ok(have, need_ip), sourced(o)) if have else False,
                  o.get('seal_note', ('fitted as its maker says' if ip_ok(have, need_ip) else 'an immersion rating (7, 8) does not cover water jets (5, 6): look for both, as IP66/IP68') if have else 'no rating given: a hole without a rated part takes the rating away'))
        if 'cable_d' in o:
            lo, hi = o.get('clamps', [0, 0])
            s.row(f'{n}: cable', o['cable_d'], 'mm', f'{lo:g} to {hi:g}', tri(lo <= o['cable_d'] <= hi, sourced(o)), 'the seal holds only inside the clamping range')
        elif o.get('kind') == 'gland':
            s.missing(f'{n}: cable', 'cable_d and clamps')
        if not sourced(o):                      # one line for a part nobody has chosen, not five
            s.rows[first:] = [r for r in s.rows[first:] if r['status'] == 'FAIL']
            s.missing(f'{n}: part not known', f'source: the drawing of what goes into it ({o.get("source", "none given")}); only its failures are listed')
    for m, p in x.parts.items():
        if 'touches' in p and not any(o['face'] == p['touches'] and m in (o.get('over'), o.get('mates')) for o in x.d.get('opening', [])) and not p.get('fixing'):
            s.missing(f'{m}: fixing to the {p["touches"]} wall', f'an [[opening]] with over = "{m}" for its screw, or fixing = "<clip, blind boss or adhesive, without a hole>"')
    if not x.d.get('opening'):
        s.missing('openings', '[[opening]] for each cable, control, light, vent and wall screw')
    for e in ([x.d['open']] if isinstance(x.d.get('open'), str) else x.d.get('open', [])):
        s.row(f'open: {e}', None, '', 'answered', None)


def check(d, root):
    x, s = Box(d, root), Sheet()
    fit_rows(x, s)
    voltage_rows(x, s)
    opening_rows(x, s)
    return x, s


# ---- drawings -----------------------------------------------------------------------------------------------

def face_view(x, face):
    """Outside size of a face and its openings as seen from outside, from that view's top left corner."""
    a, b = FACES[face]
    w, h = x.inside[a] + 2 * x.wall, x.inside[b] + 2 * x.wall
    out = []
    for o in x.d.get('opening', []):
        if o['face'] != face:
            continue
        u, v = x.centre(o)
        u, v = u + x.wall, v + x.wall
        if b == 2:                       # walls are drawn with the lid edge at the top
            v = h - v
        if face in MIRRORED:
            u = w - u
        out.append((o, u, v))
    return w, h, sorted(out, key=lambda t: (t[1], t[2]))


def hole_text(o):
    size = f'dia {o["d"]:g}' if 'd' in o else f'{o["size"][0]:g} x {o["size"][1]:g}'
    return size + (f', {o["note"]}' if o.get('note') else '')


def svg(x, face, ok, title):
    w, h, holes = face_view(x, face)
    m, row = 28, 6
    W, H = max(w + 2 * m, 210), h + 2 * m + row * (len(holes) + 5)
    esc = lambda t: escape(str(t))
    e = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W:g}mm" height="{H:g}mm" viewBox="0 0 {W:g} {H:g}" font-family="Arial, sans-serif" font-size="3.2">',
         f'<rect width="{W:g}" height="{H:g}" fill="#fff"/>',
         f'<g transform="translate({m} {m})" fill="none" stroke="#000" stroke-width="0.35"><rect width="{w:g}" height="{h:g}"/></g>']
    text = lambda px, py, t, k='': e.append(f'<text x="{px:.2f}" y="{py:.2f}" {k}>{esc(t)}</text>')
    line = lambda x0, y0, x1, y1, k='stroke="#555" stroke-width="0.15"': e.append(f'<line x1="{x0:.2f}" y1="{y0:.2f}" x2="{x1:.2f}" y2="{y1:.2f}" {k}/>')
    text(m, 7, f'{title}: {face}, seen from outside', 'font-weight="bold" font-size="4"')
    wall = FACES[face][1] == 2               # heights on a wall count from the back: the lid may be off while drilling
    shown = (lambda v: h - v) if wall else (lambda v: v)
    text(m, 12, f'mm. x from the left edge, y {"up from the outside of the back" if wall else "down from the top edge"}. Outside {w:g} x {h:g}, wall {x.wall:g}. Holes +/-{x.tol["hole"]:g}. Not to be scaled.')
    if not ok:
        text(m, 18, 'NOT FOR MANUFACTURE: enclosure_check.py is not all PASS', 'fill="#b00020" font-weight="bold" font-size="4.2"')
    lanes_x, lanes_y = [], []

    def lane(lanes, at, need):
        for i, last in enumerate(lanes):
            if at - last >= need:
                lanes[i] = at
                return i
        lanes.append(at)
        return len(lanes) - 1
    for i, (o, u, v) in enumerate(holes, 1):
        cx, cy = m + u, m + v
        ru, rv = radius(o)
        if 'd' in o:
            e.append(f'<circle cx="{cx:.2f}" cy="{cy:.2f}" r="{ru:g}" fill="none" stroke="#000" stroke-width="0.35"/>')
        else:
            e.append(f'<rect x="{cx - ru:.2f}" y="{cy - rv:.2f}" width="{2 * ru:g}" height="{2 * rv:g}" fill="none" stroke="#000" stroke-width="0.35"/>')
        line(cx - ru - 1.5, cy, cx + ru + 1.5, cy)
        line(cx, cy - rv - 1.5, cx, cy + rv + 1.5)
        text(cx + ru + 1, cy - rv - 0.6, i, 'font-weight="bold"')
    for u in sorted({round(u, 2) for _, u, _ in holes}):          # ordinate dimensions: x below, y at the left, one per value
        k = lane(lanes_x, u, 9)
        line(m + u, m + h + 0.8, m + u, m + h + 4 + 4 * k)
        text(m + u, m + h + 7.2 + 4 * k, f'{u:.1f}', 'text-anchor="middle"')
    for v in sorted({round(v, 2) for _, _, v in holes}):
        k = lane(lanes_y, v, 4)
        line(m - 0.8, m + v, m - 3 - 9 * k, m + v)
        text(m - 3.6 - 9 * k, m + v + 1.1, f'{shown(v):.1f}', 'text-anchor="end"')
    y = m + h + 14 + 4 * len(lanes_x)
    for px, t in ((0, 'No.'), (8, 'x'), (21, 'y'), (34, 'Hole')):
        text(m + px, y, t, 'font-weight="bold"')
    for i, (o, u, v) in enumerate(holes, 1):
        for px, t in ((0, i), (8, f'{u:.1f}'), (21, f'{shown(v):.1f}'), (34, f'{o["name"]}: {hole_text(o)}')):
            text(m + px, y + row * i, t)
    e.append('</svg>')
    return '\n'.join(e)


def dxf(x, face, ok, title):
    """Plain DXF R12: outline on layer OUTLINE, holes on HOLES, words on TEXT. y points up. An unproven hole says so in its layer."""
    holes_on = 'HOLES' if ok else 'NOT_FOR_MANUFACTURE'
    w, h, holes = face_view(x, face)
    out = ['0', 'SECTION', '2', 'HEADER', '9', '$ACADVER', '1', 'AC1009', '0', 'ENDSEC', '0', 'SECTION', '2', 'ENTITIES']

    def rect(x0, y0, x1, y1, layer):
        for a, b in (((x0, y0), (x1, y0)), ((x1, y0), (x1, y1)), ((x1, y1), (x0, y1)), ((x0, y1), (x0, y0))):
            out.extend(['0', 'LINE', '8', layer, '10', f'{a[0]:.3f}', '20', f'{a[1]:.3f}', '11', f'{b[0]:.3f}', '21', f'{b[1]:.3f}'])

    def text(px, py, t, size=3):
        out.extend(['0', 'TEXT', '8', 'TEXT', '10', f'{px:.3f}', '20', f'{py:.3f}', '40', str(size), '1', str(t).encode('ascii', 'replace').decode()])
    rect(0, 0, w, h, 'OUTLINE')
    for o, u, v in holes:
        ru, rv = radius(o)
        if 'd' in o:
            out.extend(['0', 'CIRCLE', '8', holes_on, '10', f'{u:.3f}', '20', f'{h - v:.3f}', '40', f'{ru:.3f}'])
        else:
            rect(u - ru, h - v - rv, u + ru, h - v + rv, holes_on)
        text(u + ru + 1, h - v + rv, o['name'], 2)
    text(0, h + 5, f'{title}: {face}, seen from outside, mm')
    if not ok:
        text(0, h + 10, 'NOT FOR MANUFACTURE: check is not all PASS', 4)
    return '\n'.join(out + ['0', 'ENDSEC', '0', 'EOF', ''])


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('what', choices=['check', 'draw'])
    ap.add_argument('file')
    ap.add_argument('--policy')
    ap.add_argument('--json', action='store_true')
    ap.add_argument('-o', '--out', default='mech')
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0].endswith('.toml'):         # release_check.py calls every checker with the file first
        argv.insert(0, 'check')
    a = ap.parse_args(argv)
    try:
        d = worksheet.read(a.file, KEYS, RANGES)
        limits, pnote = load_policy(a.policy)
        P.update(limits)
        x, s = check(d, Path(a.file).resolve().parent)
        worksheet.finish(s, d)
        title = d.get('name', Path(a.file).stem)
        text, c = worksheet.render('Enclosure', 'enclosure_check', title, s, pnote)
        code = worksheet.exit_code(c)
        if a.what == 'draw':
            out = Path(a.out)
            out.mkdir(parents=True, exist_ok=True)
            for face in FACES:
                if any(o['face'] == face for o in d.get('opening', [])):
                    (out / f'{face}.svg').write_text(svg(x, face, code == 0, title))
                    (out / f'{face}.dxf').write_text(dxf(x, face, code == 0, title))
                    print(f'{out / face}.svg and .dxf')
            print(f'enclosure_check: {c["FAIL"]} FAIL, {c["UNVERIFIED"]} UNVERIFIED' + ('' if code == 0 else ': every sheet says NOT FOR MANUFACTURE'))
            return code
    except worksheet.BAD_INPUT as e:
        return worksheet.bad_input('enclosure_check', e)
    print(worksheet.as_json(s, c) if a.json else text)
    return code


if __name__ == '__main__':
    sys.exit(main())
