"""sch_draw.py - arrange one block of a schematic as a figure and draw its wires. Used by sch_tool.py build.

Input: the parts of one block with their symbols and nets. Output: where each symbol goes, the wires between
them, supply and ground symbols, net names, and tags for the nets that leave the block. The rules it follows are
those of a hand-drawn sheet: signals run left to right, supplies point up, grounds point down, a part that goes
to ground hangs from its signal, decoupling stands in a row of its own, and wires meet only at a dot.

Positions are found by a seeded search, so the same table gives the same drawing. A table can fix any part
(`at`, `rot`, `mirror`); the rest is arranged around it. A net that cannot be wired without touching another
one is joined by name instead, and is reported.

Everything here is in units of 1.27 mm, x right, y down. Python 3.11+, standard library only.
"""
import heapq
import math
import random
import re

U = 1.27
CHAR = 0.86                 # width of a letter at 1.27 mm text height, in units
LINE = 1.55                 # line spacing
ROW = 12                    # equal parallel parts in one row
DIRS = {0: (1, 0), 90: (0, -1), 180: (-1, 0), 270: (0, 1)}     # exit direction of a pin on the sheet
GROUND = re.compile(r'(^|[^A-Z])([A-Z]{0,3}GND\w*|VSS\w*|EARTH|CHASSIS|RTN|[A-Z]?RTN)$', re.I)
SUPPLY = re.compile(r'^(\+\S+|-\d\S*|V(CC|DD|EE|BUS|BAT|SUP)\w*|\d+V\d*\w*)$', re.I)


def text_width(s):
    return len(s) * CHAR


class Item:
    """Something with a place on the sheet. views: per orientation, its pins and boxes round the origin."""
    def __init__(self, key, kind, views, **kw):
        self.key, self.kind, self.views = key, kind, views
        self.view, self.x, self.y, self.fixed = 0, 0, 0, False
        self.__dict__.update(kw)

    @property
    def v(self):
        return self.views[self.view]

    def box(self):
        b = self.v['box']
        return b[0] + self.x, b[1] + self.y, b[2] + self.x, b[3] + self.y

    def pin(self, n):
        x, y, d = self.v['pins'][n]
        return x + self.x, y + self.y, d


def turn(px, py, rot, mirror):
    """A point of a library symbol (y up) on the sheet (y down)."""
    a = math.radians(rot)
    x, y = px * math.cos(a) - py * math.sin(a), px * math.sin(a) + py * math.cos(a)
    if mirror:
        x = -x
    return x, -y


def union(boxes):
    return min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes)


def short_package(fp):
    """What a reader wants to see of a footprint name: 0603, SOT-23, SOIC-8."""
    name = str(fp or '').partition(':')[2] or str(fp or '')
    m = re.search(r'(?:^|_)(01005|0201|0402|0603|0805|1206|1210|1812|2010|2220|2512)(?:_|$)', name)
    if m:
        return m[1]
    name = re.split(r'_(?=\d+(\.\d+)?x\d)|_P\d|_\d+Metric|_Vertical|_Horizontal|-1EP|_EP', name)[0]
    name = re.sub(r'^(C|R|L|D|Fuse|LED|Crystal)_(SMD_)?', '', name)
    return name.replace('_', ' ')[:24]


PACKAGE = re.compile(r'\b(SO[DT]-?\d+\w*|SM[ABC]|MELF|DO-\d+\w*|TO-\d+\w*)\b')


def brief_package(ref, fp):
    """The package as it stands beside a symbol: short enough not to reach the neighbours, and nothing for a test point."""
    name = short_package(fp)
    if ref.startswith('TP') or name.startswith('TestPoint'):
        return ''
    if m := PACKAGE.search(name):
        return m[1]
    words = name.split(' ')
    out = words[0][:16]
    for w in words[1:]:
        if len(out) + 1 + len(w) > 16:
            break
        out += ' ' + w
    return out


def label_text(ref, part):
    return [t for t in (ref, str(part.get('value', '')), brief_package(ref, part.get('footprint'))) if t]


def parallel_groups(refs, parts):
    """Equal two-pin parts on the same two nets, three or more of them: lists of refs. Drawn as one row, not one by one.

    A part that the table places itself (at, rot, mirror) is left out."""
    found = {}
    for ref in refs:
        p = parts[ref]
        if len(p['pins']) != 2 or {'at', 'rot', 'mirror'} & p.keys() or 'NC' in map(str.upper, p['pins'].values()):
            continue
        kind = tuple(str(p.get(k)) for k in ('symbol', 'names', 'value', 'mpn', 'footprint', 'dnp'))
        found.setdefault((re.match(r'[A-Za-z]+', ref)[0], kind, tuple(sorted(p['pins'].items()))), []).append(ref)
    return [g[i:i + ROW] for g in found.values() if len(set(parts[g[0]]['pins'].values())) == 2 and len(g) >= 3
            for i in range(0, len(g), ROW) if len(g[i:i + ROW]) >= 3]


# ---------------------------------------------------------------- symbols as items

def symbol_view(pins, body, part, ref, unit_name, power_of, rot=0, mirror=False):
    """One orientation of a symbol: pins, body box, text, and the supply symbols that sit right on its pins."""
    at = {}
    for num, _, _, px, py, ang in pins:
        x, y = turn(px / U, py / U, rot, mirror)
        ex, ey = turn(*{0: (-1, 0), 180: (1, 0), 90: (0, -1), 270: (0, 1)}[int(ang) % 360], rot, mirror)
        d = 0 if ex > .5 else 180 if ex < -.5 else 90 if ey < -.5 else 270
        if abs(x - round(x)) > 0.02 or abs(y - round(y)) > 0.02:
            raise ValueError(f'{ref} pin {num} is not on the 1.27 mm grid')
        at[num] = (round(x), round(y), d)
    c = [turn(x / U, y / U, rot, mirror) for x, y in ((body[0], body[2]), (body[1], body[3]))]
    core = (min(p[0] for p in c), min(p[1] for p in c), max(p[0] for p in c), max(p[1] for p in c))
    marks, links, seen = [], [], set()
    for num, (x, y, d) in sorted(at.items(), key=lambda a: a[1]):
        kind = power_of.get(num)
        mate = next((m for m in marks if m[4] == part['pins'].get(num) and m[2] == y and 0 < x - m[1] <= 8
                     and not any(q[1] == y and m[1] < q[0] < x and part['pins'].get(n) != m[4] for n, q in at.items())), None)
        if mate and (kind == 'ground' and d == 270 or kind == 'supply' and d == 90):
            last = max(q[0] for n, q in at.items() if q[1] == y and q[0] < x and part['pins'].get(n) == mate[4])
            links.append(((last, y), (x, y)))                 # neighbours on one supply share its symbol
            seen.add((x, y))
        elif (kind == 'ground' and d == 270 or kind == 'supply' and d == 90) and (x, y) not in seen:
            net = part['pins'][num]
            w = max(1.4, text_width(net) / 2 + 0.2)
            marks.append((num, x, y, kind, net, (x - w, y, x + w, y + 4.0) if kind == 'ground' else (x - w, y - 3.6, x + w, y)))
            seen.add((x, y))
    lines = label_text(ref + unit_name, part)
    w, h = max(map(text_width, lines)) + 0.4, LINE * len(lines)
    xs_up = [x for x, _, d in at.values() if d == 90]
    xs_down = [x for x, _, d in at.values() if d == 270]
    side = [d for *_, d in at.values() if d in (0, 180)]
    if len(at) == 2 and not side:                                    # upright two-pin part: text on the right
        text = (core[2] + 0.7, -h / 2, core[2] + 0.7 + w, h / 2)
        just = 'left'
    elif len(at) == 2:                                               # lying two-pin part: text above
        text = (-w / 2, core[1] - 0.5 - h, w / 2, core[1] - 0.5)
        just = 'centre'
    else:
        just = 'left'
        clear = {k: max([core[0]] + [x + 1.2 for x in xs] + [m[5][2] + 0.4 for m in marks if m[3] == k]) for k, xs in (('supply', xs_up), ('ground', xs_down))}
        spots = [(core[0], core[1] - 0.6 - h, xs_up), (clear['supply'], core[1] - 0.6 - h, []), (clear['ground'], core[3] + 0.6, [])]
        spots = [s for s in spots if not any(s[0] - 0.8 <= x <= s[0] + w + 0.8 for x in s[2])]
        near = [m[5] for m in marks]
        spots = [s for s in spots if not any(b[0] < s[0] + w and s[0] < b[2] and b[1] < s[1] + h and s[1] < b[3] for b in near)] or spots[-1:]
        text = (spots[0][0], spots[0][1], spots[0][0] + w, spots[0][1] + h)
    ends = [(x, y, x, y) for x, y, _ in at.values()]
    return {'pins': at, 'core': core, 'text': text, 'just': just, 'lines': lines, 'marks': marks, 'links': links, 'direct': seen, 'rot': rot, 'mirror': mirror,
            'box': union([core, text, *ends, *(m[5] for m in marks)])}


def row_views(group, parts, rows_of, body_of_ref, power_of):
    """Equal parallel parts side by side between two rails. To the rest of the figure this is one part with two pins."""
    out = []
    nums = [r[0] for r in rows_of(group[0])]
    for rot in (0, 90, 180, 270):
        each = [symbol_view(rows_of(r), body_of_ref(r), parts[r], r, '', {}, rot) for r in group]
        pins = each[0]['pins']
        if {pins[n][2] for n in nums} != {90, 270}:
            continue
        up, down = sorted(nums, key=lambda n: pins[n][2])
        if power_of.get(up) == 'ground' or power_of.get(down) == 'supply':
            continue
        step = math.ceil(max(v['box'][2] for v in each) - min(v['box'][0] for v in each) + 1)
        xs = [step * i - step * (len(group) - 1) // 2 for i in range(len(group))]
        rails = {n: [(x + pins[n][0], pins[n][1]) for x in xs] for n in (up, down)}
        links = [(a, b) for row in rails.values() for a, b in zip(row, row[1:])]
        boxes = [(v['box'][0] + x, v['box'][1], v['box'][2] + x, v['box'][3]) for v, x in zip(each, xs)]
        inner = (boxes[0][0], pins[up][1] + 1, boxes[-1][2], pins[down][1] - 1)
        solid = [(row[0][0], row[0][1], row[-1][0], row[0][1]) for row in rails.values()]
        last = len(group) - 1
        for a, b in dict.fromkeys(((0, 0), (0, last), (last, 0), (last, last), (last // 2, last // 2))):
            spots, marks, direct = {up: rails[up][a], down: rails[down][b]}, [], set()
            for n, (x, y) in spots.items():
                kind, net = power_of.get(n), parts[group[0]]['pins'][n]
                if kind:
                    w = max(1.4, text_width(net) / 2 + 0.2)
                    marks.append((n, x, y, kind, net, (x - w, y, x + w, y + 4.0) if kind == 'ground' else (x - w, y - 3.6, x + w, y)))
                    direct.add((x, y))
            dots = [p for row in rails.values() for p in row[1:-1]] + [p for p in spots.values()]
            out.append({'pins': {n: (*spots[n], pins[n][2]) for n in (up, down)}, 'core': inner, 'solid': solid, 'marks': marks, 'links': links, 'direct': direct,
                        'dots': list(dict.fromkeys(dots)), 'members': [(r, x, v) for r, x, v in zip(group, xs, each)],
                        'dislike': 0 if a == b or not (power_of.get(up) or power_of.get(down)) else 1, 'box': union([*boxes, *solid, *(m[5] for m in marks)])})
    return out


def tag_views(net, note):
    """A net that leaves the block: an arrow with the name, and where it goes."""
    w = max(text_width(net) + 3.2, 0.72 * text_width(note) + 1)
    right = {'pins': {'1': (0, 0, 180)}, 'core': (0.4, -1, w, 1), 'box': (0, -1.1, w, 2.9 if note else 1.1), 'side': 'right'}
    left = {'pins': {'1': (0, 0, 0)}, 'core': (-w, -1, -0.4, 1), 'box': (-w, -1.1, 0, 2.9 if note else 1.1), 'side': 'left'}
    return [left, right]


def power_views(net, kind):
    w = max(1.4, text_width(net) / 2 + 0.2)
    if kind == 'ground':
        return [{'pins': {'1': (0, 0, 90)}, 'core': (-1.2, 0.2, 1.2, 1.8), 'box': (-w, 0, w, 4.0)}]
    return [{'pins': {'1': (0, 0, 270)}, 'core': (-1.0, -1.6, 1.0, -0.2), 'box': (-w, -3.6, w, 0)}]


# ---------------------------------------------------------------- placement

def edges_of(points):
    """A short tree over the pins of one net: list of (length and bends, a, b)."""
    if len(points) == 2:
        return [(points[0], points[1])]
    left, out = list(points[1:]), []
    near = [(abs(p[0] - points[0][0]) + abs(p[1] - points[0][1]), points[0]) for p in left]
    while left:
        i = min(range(len(left)), key=lambda k: near[k][0])
        p, (_, q) = left.pop(i), near.pop(i)
        out.append((q, p))
        for k, r in enumerate(left):
            d = abs(r[0] - p[0]) + abs(r[1] - p[1])
            if d < near[k][0]:
                near[k] = (d, p)
    return out


def wire_cost(points):
    c = 0.0
    for a, b in edges_of(points):
        dx, dy = b[0] - a[0], b[1] - a[1]
        c += abs(dx) + abs(dy) + (3.5 if dx and dy else 0)
        for d, sx, sy in ((a[2], dx, dy), (b[2], -dx, -dy)):
            ux, uy = DIRS[d]
            ahead = sx * ux + sy * uy
            if ahead < 0:
                c += 5 - 0.8 * ahead
            elif ahead == 0 and (sx or sy):
                c += 2
    return c


def arrange(items, wires, seed, steps):
    """Find places: no overlaps, short and straight wires, signals left to right."""
    rnd = random.Random(seed)
    of = {i: [] for i in range(len(items))}
    for w in wires:
        for i, _ in w['ends']:
            if w not in of[i]:
                of[i].append(w)
    free = [i for i, it in enumerate(items) if not it.fixed]
    placed = {i for i, it in enumerate(items) if it.fixed}
    gap = 1.0

    def crowd(i, hard):
        a = items[i].box()
        c = 0.0
        for j in placed:
            if j == i:
                continue
            o = items[j]
            b = o.v['box']
            dx = min(a[2], b[2] + o.x) - max(a[0], b[0] + o.x) + gap
            if dx > 0:
                dy = min(a[3], b[3] + o.y) - max(a[1], b[1] + o.y) + gap
                if dy > 0:
                    c += hard * (3 + min(dx, dy) + 0.1 * dx * dy)
        return c

    def cost(i, hard):
        it = items[i]
        c = crowd(i, hard) + it.v.get('dislike', 0)
        for w in of[i]:
            pts = [items[j].pin(n) for j, n in w['ends'] if j in placed or j == i]
            if len(pts) > 1:
                c += wire_cost(pts)
        for a, b in it.flow:                                 # a should stand left of b
            if a in placed and b in placed or i in (a, b) and (a in placed or b in placed):
                d = items[a].x + items[a].v['core'][2] - items[b].x - items[b].v['core'][0]
                if d > 0:
                    c += 3 + 0.4 * d
        return c + 0.07 * abs(it.x) + 0.12 * abs(it.y)

    # first guess: the busiest part in the middle, then whatever is wired to what is already there
    rest = set(free)
    if not placed and rest:
        first = max(rest, key=lambda i: (len(items[i].v['pins']), -i))
        placed.add(first)
        rest.discard(first)
    while rest:
        def ties(i):
            return sum(1 for w in of[i] for j, _ in w['ends'] if j in placed), len(items[i].v['pins'])
        i = max(sorted(rest), key=ties)
        it = items[i]
        spots = []
        for w in of[i]:
            mine = [n for j, n in w['ends'] if j == i]
            for j, n in w['ends']:
                if j in placed and j != i:
                    x, y, d = items[j].pin(n)
                    spots.append((x, y, d, mine[0]))
        if not spots:
            b = union([items[j].box() for j in placed])
            spots = [(b[2], (b[1] + b[3]) // 2, 0, next(iter(it.v['pins'])))]
        best = None
        for v in range(len(it.views)):
            it.view = v
            for x, y, d, n in spots:
                px, py, _ = it.v['pins'][n]
                for r in (2, 3, 4, 6, 8, 11, 15, 20, 28, 40):
                    for s in (0, 1, -1, 2, -2, 4, -4, 7, -7, 12, -12):
                        ux, uy = DIRS[d]
                        it.x, it.y = round(x + ux * r - uy * s - px), round(y + uy * r + ux * s - py)
                        c = cost(i, 30)
                        if best is None or c < best[0]:
                            best = (c, v, it.x, it.y)
        _, it.view, it.x, it.y = best
        placed.add(i)
        rest.discard(i)

    if not free:
        return
    for k in range(steps):
        f = k / steps
        temp, reach, hard = 7 * (1 - f) ** 2 + 0.03, 1 + round(16 * (1 - f) ** 2), 2 + 30 * f
        i = rnd.choice(free)
        it = items[i]
        was = it.x, it.y, it.view
        kind = rnd.random()
        group = [i]
        if kind < 0.12 and len(free) > 1:                    # swap two parts
            j = rnd.choice(free)
            if j == i:
                continue
            o = items[j]
            old = o.x, o.y, o.view
            before = cost(i, hard) + cost(j, hard)
            it.x, it.y, o.x, o.y = o.x, o.y, it.x, it.y
            d = cost(i, hard) + cost(j, hard) - before
            if d > 0 and rnd.random() >= math.exp(-d / temp):
                it.x, it.y, it.view = was
                o.x, o.y, o.view = old
            continue
        if kind < 0.30:                                      # move a part together with what hangs on it
            for w in of[i]:
                group += [j for j, _ in w['ends'] if j not in group and not items[j].fixed and len(items[j].v['pins']) <= 2]
        olds = [(items[j].x, items[j].y, items[j].view) for j in group]
        before = sum(cost(j, hard) for j in group)
        if kind > 0.8 and of[i]:                             # line up with a pin it is wired to
            w = rnd.choice(of[i])
            mine = [n for j, n in w['ends'] if j == i]
            other = [(j, n) for j, n in w['ends'] if j != i]
            if not other:
                continue
            j, n = rnd.choice(other)
            x, y, _ = items[j].pin(n)
            px, py, _ = it.pin(rnd.choice(mine))
            if rnd.random() < 0.5:
                it.x += x - px
            else:
                it.y += y - py
        else:
            dx, dy = rnd.randint(-reach, reach), rnd.randint(-reach, reach)
            if rnd.random() < 0.5:
                dx, dy = (dx, 0) if rnd.random() < 0.5 else (0, dy)
            for j in group:
                items[j].x += dx
                items[j].y += dy
            if len(it.views) > 1 and rnd.random() < 0.2:
                it.view = rnd.randrange(len(it.views))
        d = sum(cost(j, hard) for j in group) - before
        if d > 0 and rnd.random() >= math.exp(-d / temp):
            for j, o in zip(group, olds):
                items[j].x, items[j].y, items[j].view = o


# ---------------------------------------------------------------- wires

STEP = {0: (1, 0), 1: (0, 1), 2: (-1, 0), 3: (0, -1)}
FROM_DEG = {0: 0, 270: 1, 180: 2, 90: 3}


class Router:
    def __init__(self, items, wires):
        self.block, self.text, self.pins = set(), {}, {}
        boxes = [it.box() for it in items]
        b = union(boxes)
        self.area = (math.floor(b[0]) - 6, math.floor(b[1]) - 6, math.ceil(b[2]) + 6, math.ceil(b[3]) + 6)
        for it in items:
            v = it.v
            for c in [v['core']] + [m[5] for m in v.get('marks', ())] + list(v.get('solid', ())):
                self.fill(c, it.x, it.y, 0.2)
            for t in [v['text']] if 'text' in v else [v['box']]:
                self.fill(t, it.x, it.y, 0.3, soft=True)
            for n, (x, y, d) in v['pins'].items():
                ux, uy = DIRS[d]
                self.pins[(x + it.x, y + it.y)] = None
                for k in range(1, 12):                       # the pin's own line, back to the body
                    q = (x + it.x - ux * k, y + it.y - uy * k)
                    if q in self.block:
                        break
                    if not (v['core'][0] - 0.5 <= q[0] - it.x <= v['core'][2] + 0.5 or v['core'][1] - 0.5 <= q[1] - it.y <= v['core'][3] + 0.5):
                        break
                    self.block.add(q)
        for k, w in enumerate(wires):
            for i, n in w['ends']:
                self.pins[items[i].pin(n)[:2]] = k
        self.block -= set(self.pins)
        self.used = {}                                       # node -> {net: set of directions}

    def fill(self, c, x, y, m, soft=False):
        for i in range(math.ceil(c[0] + x - m + 0.001), math.floor(c[2] + x + m) + 1):
            for j in range(math.ceil(c[1] + y - m + 0.001), math.floor(c[3] + y + m) + 1):
                if soft:
                    self.text[(i, j)] = self.text.get((i, j), 0) + 1
                else:
                    self.block.add((i, j))

    def path(self, k, start, d0, goals):
        """Cheapest path for net k from a node to any node of its tree. Other nets may only be crossed straight."""
        x0, y0, x1, y1 = self.area
        gx0, gx1 = min(g[0] for g in goals), max(g[0] for g in goals)
        gy0, gy1 = min(g[1] for g in goals), max(g[1] for g in goals)

        def guess(p):
            return max(gx0 - p[0], 0, p[0] - gx1) + max(gy0 - p[1], 0, p[1] - gy1)
        heap, best, back = [(guess(start), 0.0, start, d0)], {(start, d0): 0.0}, {}
        while heap:
            _, c, p, d = heapq.heappop(heap)
            if c > best.get((p, d), 1e9):
                continue
            if p in goals and p != start:
                out = [p]
                s = (p, d)
                while s in back:
                    s = back[s]
                    out.append(s[0])
                return out[::-1]
            foreign = [ds for n, ds in self.used.get(p, {}).items() if n != k]
            for nd, (ux, uy) in STEP.items():
                if p != start and (nd + 2) % 4 == d or foreign and nd != d:
                    continue
                q = (p[0] + ux, p[1] + uy)
                if not (x0 <= q[0] <= x1 and y0 <= q[1] <= y1) or q in self.block:
                    continue
                if q in self.pins and self.pins[q] != k:
                    continue
                extra = 1 + 6 * self.text.get(q, 0) + (0 if nd == d else 3.0 if p != start else 1.5)
                others = [ds for n, ds in self.used.get(q, {}).items() if n != k]
                if others:
                    if len(others) > 1 or q in goals or others[0] != {(nd + 1) % 4, (nd + 3) % 4}:
                        continue
                    extra += 5
                if any(n != k for n in self.used.get((q[0] + uy, q[1] + ux), {})) or any(n != k for n in self.used.get((q[0] - uy, q[1] - ux), {})):
                    extra += 0.6
                nc = c + extra
                if nc < best.get((q, nd), 1e9) - 1e-9:
                    best[(q, nd)] = nc
                    back[(q, nd)] = (p, d)
                    heapq.heappush(heap, (nc + guess(q), nc, q, nd))
        return None

    def add(self, k, nodes):
        for a, b in zip(nodes, nodes[1:]):
            d = next(i for i, s in STEP.items() if (a[0] + s[0], a[1] + s[1]) == b)
            self.used.setdefault(a, {}).setdefault(k, set()).add(d)
            self.used.setdefault(b, {}).setdefault(k, set()).add((d + 2) % 4)

    def net(self, k, ends):
        """Wire the pins of one net together. Returns the groups of pins that could not be joined."""
        todo = list(dict.fromkeys(ends))
        trees = [({p[:2]}, [p]) for p in todo]
        merged = {}
        for t in trees:
            merged.setdefault(next(iter(t[0])), t)
        trees = list(merged.values())
        dead = []
        while len(trees) > 1:
            pairs = sorted((abs(a[0] - b[0]) + abs(a[1] - b[1]), i, j) for i, s in enumerate(trees) for j, t in enumerate(trees) if i < j
                           for a in s[1] for b in t[1])
            done = False
            for _, i, j in pairs[:12]:
                (si, pi), (sj, pj) = trees[i], trees[j]
                if len(si) > len(sj):
                    (si, pi), (sj, pj) = (sj, pj), (si, pi)
                p = min(pi, key=lambda a: min(abs(a[0] - q[0]) + abs(a[1] - q[1]) for q in sj))
                ok = {q for q in sj if not any(n != k for n in self.used.get(q, {}))}
                way = self.path(k, p[:2], FROM_DEG[p[2]], ok) if ok else None
                if way:
                    self.add(k, way)
                    trees = [t for n, t in enumerate(trees) if n not in (i, j)] + [(si | sj | set(way), pi + pj)]
                    done = True
                    break
            if not done:
                small = min(trees, key=lambda t: len(t[1]))
                dead.append(small)
                trees.remove(small)
        return trees + dead

    def segments(self, k):
        """Wires of net k, cut at every bend, branch and pin; and its junction dots."""
        mine = {p: u[k] for p, u in self.used.items() if k in u}
        pins = {p for p, n in self.pins.items() if n == k}
        stop = {p for p, d in mine.items() if len(d) != 2 or (min(d) + 2) != max(d) or p in pins}
        out = []
        for p in sorted(stop):
            for d in (0, 1):
                if d in mine[p]:
                    q, s = p, STEP[d]
                    while True:
                        q = (q[0] + s[0], q[1] + s[1])
                        if q in stop:
                            break
                    out.append((p, q))
        dots = [p for p in sorted(stop) if len(mine[p]) + (p in pins) >= 3]
        return out, dots


def route(items, wires):
    """Wire every net, hardest first when a try fails. Returns (router, {net number: loose groups})."""
    order = sorted(range(len(wires)), key=lambda k: wire_cost([items[i].pin(n) for i, n in wires[k]['ends']]) if len(wires[k]['ends']) > 1 else 0)
    best = None
    for _ in range(4):
        r = Router(items, wires)
        loose = {}
        for k in order:
            groups = r.net(k, [items[i].pin(n) for i, n in wires[k]['ends']])
            if len(groups) > 1:
                loose[k] = groups
        if best is None or len(loose) < len(best[1]):
            best = (r, loose)
        if not loose:
            break
        order = [k for k in order if k in loose] + [k for k in order if k not in loose]
    return best


def untidy(items, wires, r, loose):
    """How far from a good drawing: nets joined by name, crossings, bends, wire length, size."""
    cross = sum(len(u) > 1 for u in r.used.values())
    ink = sum(1 for _ in r.used)
    bends = sum(1 for u in r.used.values() for d in u.values() if len(d) == 2 and (min(d) + 2) != max(d))
    over = sum(1 for p in r.used if r.text.get(p))
    b = union([it.box() for it in items])
    w, h = b[2] - b[0], b[3] - b[1]
    hit = 0
    boxes = [it.box() for it in items]
    for i, a in enumerate(boxes):
        for c in boxes[i + 1:]:
            hit += min(a[2], c[2]) - max(a[0], c[0]) > 0.05 and min(a[3], c[3]) - max(a[1], c[1]) > 0.05
    return 60 * len(loose) + 5 * cross + 2 * bends + 0.25 * ink + 10 * over + 0.15 * (w + 1.6 * h) + 40 * hit


# ---------------------------------------------------------------- one block

def is_power(net, board):
    """'ground', 'supply' or None. The table can say so itself: [board] ground = [...], supply = [...]."""
    if net in board.get('ground', ()):
        return 'ground'
    if net in board.get('signal', ()):
        return None
    if GROUND.search(net) and net not in board.get('supply', ()):
        return 'ground'
    if net in board.get('supply', ()) or net in board.get('driven', ()):
        return 'supply'
    return 'supply' if SUPPLY.match(net) else None


def draw(refs, parts, syms, units_of, body_of, board, goes, tries=3, seed=1):
    """Arrange and wire one block. goes: {net: the pins it reaches on other sheets, in words}.

    Returns symbols, wires, dots, marks (supply symbols), tags, names, notes, box and the nets joined by name."""
    kinds, nc = {}, re.compile(r'^(NC|N/C|DNC)$', re.I)
    for ref in refs:
        for net in parts[ref]['pins'].values():
            kinds.setdefault(net, is_power(net, board))
    items, banks, alone = [], {}, []
    shared = {}
    for ref in refs:
        if len(parts[ref]['pins']) > 1:
            shared.update(dict.fromkeys(parts[ref]['pins'].values()))
    in_row = set()
    for group in parallel_groups(refs, parts):
        rows_of = lambda r: next(iter(units_of(syms[r]).values()))  # noqa: E731
        nets = parts[group[0]]['pins']
        if all(kinds.get(n) for n in nets.values()) or any(len(units_of(syms[r])) > 1 or len(rows_of(r)) != 2 for r in group):
            continue                                          # between two supplies: a row under the figure
        views = row_views(group, parts, rows_of, lambda r: body_of(syms[r], next(iter(units_of(syms[r])))), {k: kinds.get(n) for k, n in nets.items()})
        if views:
            items.append(Item((group[0], 1), 'row', views, flow=[], rows=rows_of(group[0]), part=parts[group[0]]))
            in_row.update(group)
    for ref in refs:
        if ref in in_row:
            continue
        part = parts[ref]
        groups = units_of(syms[ref])
        if len(part['pins']) == 1 and 'at' not in part:       # test points, holes: a row of their own, unless wired here
            net = next(iter(part['pins'].values()))
            if kinds.get(net) or nc.match(net) or net not in shared:
                alone.append((ref, net, next(iter(groups.values()))))
                continue
        for unit, rows in groups.items():
            nets = [part['pins'].get(r[0], 'NC') for r in rows]
            if len(rows) == 2 and all(kinds.get(n) for n in nets) and nets[0] != nets[1] and 'at' not in part \
                    and rows[0][5] % 180 == rows[1][5] % 180:
                down = max(nets) if all(kinds[n] == 'ground' for n in nets) else next((n for n in nets if kinds[n] == 'ground'), max(nets))
                up = nets[0] if down == nets[1] else nets[1]
                banks.setdefault((up, down), []).append((ref, unit, rows))
                continue
            name = chr(64 + unit) if len(groups) > 1 else ''
            power = {r[0]: kinds.get(n) for r, n in zip(rows, nets) if n and not nc.match(n)}
            body = body_of(syms[ref], unit)
            turns = [(0, False)]
            letter = re.match(r'[A-Za-z]+', ref)[0]
            if len(rows) == 2:
                turns = [(0, False), (90, False), (180, False), (270, False)]
            elif letter in ('J', 'P', 'CN', 'TB', 'X') or part.get('names') and len(rows) <= 4 and 'amps' not in part:
                turns = [(0, False), (0, True)]
            elif letter == 'Q':
                turns = [(0, False), (0, True), (90, False), (180, False), (270, False)]
            elif letter == 'D':
                turns = [(0, False), (90, False), (180, False), (270, False)]
            if 'rot' in part or 'mirror' in part:
                turns = [(int(part.get('rot', 0)) % 360, bool(part.get('mirror', False)))]
            views = []
            for rot, mirror in turns:
                v = symbol_view(rows, body, part, ref, name, power, rot, mirror)
                ds = {n: v['pins'][n][2] for n in v['pins']}
                bad = sum(6 for n, k in power.items() if k == 'ground' and ds[n] != 270) + sum(6 for n, k in power.items() if k == 'supply' and ds[n] != 90)
                if len(rows) == 2:
                    if any(power.values()) and bad and 'rot' not in part:
                        continue                              # a part to ground or a supply always stands upright
                    bad = 0 if any(power.values()) else 2.5 * (ds[rows[0][0]] in (90, 270))
                else:
                    bad = 0.5 * bad + (rot != 0) * 5 + mirror * (0.5 if letter in ('J', 'P', 'CN', 'TB', 'X') else 3)
                v['dislike'] = bad
                if views and len(v['direct']) != len(views[0]['direct']):
                    continue                                  # the supply pins must stay where their symbols are
                views.append(v)
            it = Item((ref, unit), 'part', views, flow=[], rows=rows, part=part)
            if 'at' in part:
                spot = part['at'] if len(groups) == 1 else part['at'].get(str(unit)) if isinstance(part['at'], dict) else None
                if spot:
                    it.x, it.y, it.fixed = round(2 * spot[0]), round(2 * spot[1]), True
            items.append(it)

    # nets of this block: wires between signal pins, one short wire per group of supply pins, a tag if the net goes on
    signal, supply = {}, {}
    outs, ins = {}, {}
    for i, it in enumerate(items):
        direct = it.v['direct']
        for num, _, typ, *_ in it.rows:
            net = it.part['pins'].get(num, 'NC')
            if nc.match(net):
                continue
            if kinds.get(net):
                x, y, d = it.v['pins'][num]
                if len(it.rows) == 2 and 'rot' not in it.part or (x, y) in direct:
                    continue
                supply.setdefault((net, i, d), []).append((i, num, y if d in (0, 180) else x))
                continue
            signal.setdefault(net, []).append((i, num))
            if typ in ('output', 'power_out', 'open_collector', 'open_emitter', 'tri_state'):
                outs.setdefault(net, []).append(i)
            elif typ == 'input':
                ins.setdefault(net, []).append(i)
    wires = []
    for net, ends in signal.items():
        if goes.get(net):
            tag = Item(net, 'tag', tag_views(net, goes[net]), flow=[], net=net, note=goes[net])
            tag.view = 1 if net in outs else 0
            if net in outs or net in ins:
                tag.views[1 - tag.view]['dislike'] = 6
            items.append(tag)
            ends = ends + [(len(items) - 1, '1')]
        if len(ends) > 1:
            wires.append({'net': net, 'ends': ends})
    for (net, i, d), found in supply.items():
        found.sort(key=lambda f: f[2])
        run = [found[0]]
        runs = [run]
        for f in found[1:]:
            if f[2] - run[-1][2] <= 2:
                run.append(f)
            else:
                run = [f]
                runs.append(run)
        for run in runs:
            items.append(Item(net, 'power', power_views(net, kinds[net]), flow=[], net=net, power=kinds[net]))
            wires.append({'net': net, 'ends': [(a, b) for a, b, _ in run] + [(len(items) - 1, '1')], 'power': True})
    for net, a in outs.items():
        for i in a:
            for j in ins.get(net, []):
                if i != j:
                    items[i].flow.append((i, j))
                    items[j].flow.append((i, j))

    best = None
    n = sum(not it.fixed for it in items)
    start = [(it.x, it.y, it.view) for it in items]
    for t in range((tries if n else 1) if items else 0):       # a block of rows between supplies has nothing to arrange
        for it, (x, y, v) in zip(items, start):
            it.x, it.y, it.view = x, y, v
        arrange(items, wires, seed + t, min(45000, 1500 + 900 * n))
        r, loose = route(items, wires)
        score = untidy(items, wires, r, loose)
        if best is None or score < best[0]:
            best = (score, [(it.x, it.y, it.view) for it in items], r, loose)
    if best is None or not items:
        r, loose = None, {}
    else:
        _, pos, r, loose = best
        for it, (x, y, v) in zip(items, pos):
            it.x, it.y, it.view = x, y, v
    fig = {'symbols': [], 'wires': [], 'dots': [], 'power': [], 'tags': [], 'names': [], 'by_name': [], 'nc': [], 'captions': []}
    boxes = []
    for it in items:
        boxes.append(it.box())
        if it.kind == 'part':
            v = it.v
            fig['symbols'].append({'ref': it.key[0], 'unit': it.key[1], 'x': it.x, 'y': it.y, 'rot': v['rot'], 'mirror': v['mirror'],
                                   'text': (v['text'][0] + it.x, v['text'][1] + it.y, v['text'][2] + it.x, v['text'][3] + it.y), 'just': v['just'], 'lines': v['lines']})
            fig['power'] += [(m[1] + it.x, m[2] + it.y, m[3], m[4]) for m in v['marks']]
            fig['wires'] += [((a[0] + it.x, a[1] + it.y), (b[0] + it.x, b[1] + it.y)) for a, b in v['links']]
            for num, *_ in it.rows:
                if nc.match(it.part['pins'].get(num, 'NC')):
                    fig['nc'].append(it.pin(num)[:2])
        elif it.kind == 'row':
            for ref, dx, v in it.v['members']:
                x = it.x + dx
                fig['symbols'].append({'ref': ref, 'unit': 1, 'x': x, 'y': it.y, 'rot': v['rot'], 'mirror': False, 'just': v['just'], 'lines': v['lines'],
                                       'text': (v['text'][0] + x, v['text'][1] + it.y, v['text'][2] + x, v['text'][3] + it.y)})
            fig['power'] += [(m[1] + it.x, m[2] + it.y, m[3], m[4]) for m in it.v['marks']]
            fig['wires'] += [((a[0] + it.x, a[1] + it.y), (b[0] + it.x, b[1] + it.y)) for a, b in it.v['links']]
            fig['dots'] += [(x + it.x, y + it.y) for x, y in it.v['dots']]
        elif it.kind == 'power':
            fig['power'].append((it.x, it.y, it.power, it.net))
        else:
            fig['tags'].append({'net': it.net, 'x': it.x, 'y': it.y, 'side': it.v['side'], 'note': it.note, 'out': it.net in outs})
    taken = list(boxes)
    for k, w in enumerate(wires):
        segs, dots = r.segments(k)
        fig['wires'] += segs
        fig['dots'] += dots
        if k in loose:
            fig['by_name'].append(w['net'])
            for group in loose[k]:
                x, y, d = group[1][0]
                fig['names'].append((w['net'], x, y, d, 'join'))
    lines = [(min(a[0], b[0]) - .1, min(a[1], b[1]) - .1, max(a[0], b[0]) + .1, max(a[1], b[1]) + .1) for a, b in fig['wires']]
    tagged = {t['net'] for t in fig['tags']}
    for k, w in enumerate(wires):                             # every wired net carries its name once
        if k in loose or w.get('power') or w['net'] in tagged:
            continue
        segs, _ = r.segments(k)
        ends = {p for s in segs for p in s}
        wide, spots = 0.8 * text_width(w['net']) + 0.4, []
        for a, b in segs:
            if a[1] == b[1]:
                for x in range(a[0], b[0] + 1):
                    spots.append((x, a[1], 0, (x + .1, a[1] - 1.35, x + wide, a[1] - 0.15), 0.0 if x + wide <= b[0] + 1 else 1.5))
                    spots.append((x, a[1], 180, (x - wide, a[1] - 1.35, x - .1, a[1] - 0.15), 0.2 if x - wide >= a[0] - 1 else 1.6))
            else:
                for y in range(a[1], b[1] + 1):
                    spots.append((a[0], y, 0, (a[0] + .1, y - 1.35, a[0] + wide, y - 0.15), 2.0))
                    spots.append((a[0], y, 180, (a[0] - wide, y - 1.35, a[0] - .1, y - 0.15), 2.2))
                    spots.append((a[0], y, 90, (a[0] - 1.35, y - wide, a[0] - .15, y - .1), 2.4))       # upwards along the wire
        spots = [s for s in spots if len(r.used.get(s[:2], ())) == 1]     # on a crossing it would name both wires
        spots = [s for s in spots if s[:2] not in ends] or spots
        if not spots:
            continue

        def bad(s):
            q = s[3]
            return s[4] + sum(6 for b in taken if b[0] < q[2] and q[0] < b[2] and b[1] < q[3] and q[1] < b[3]) \
                + sum(4 for b in lines if b[0] < q[2] and q[0] < b[2] and b[1] < q[3] and q[1] < b[3])
        s = min(spots, key=bad)
        taken.append(s[3])
        fig['names'].append((w['net'], s[0], s[1], s[2], 'name'))
    if fig['wires']:
        boxes += lines
    b = union(boxes) if boxes else (0, 0, 0, 0)

    # parts between two supplies: rows under the figure, one rail each
    x0, y = b[0], b[3] + 5 if boxes else 0
    right = max(b[2], b[0] + 90)
    x = x0
    row_h = 0
    for (up, down), cells in banks.items():
        width = 0
        plan = []
        for ref, unit, rows in cells:
            part = parts[ref]
            top = next(r for r in rows if part['pins'][r[0]] == up)
            rot = {270: 0, 90: 180, 0: 270, 180: 90}[int(top[5]) % 360]
            v = symbol_view(rows, body_of(syms[ref], unit), part, ref, '', {}, rot)
            if v['pins'][top[0]][2] != 90:
                v = symbol_view(rows, body_of(syms[ref], unit), part, ref, '', {}, (rot + 180) % 360)
            plan.append((ref, unit, v, top[0], next(r[0] for r in rows if r is not top)))
            width += math.ceil(v['box'][2] - v['core'][0] + 2)
        first = True
        i = 0
        while i < len(plan):
            if x > x0 and x + min(width, 40) > right:
                x, y, row_h = x0, y + row_h + 3, 0
            cx = math.ceil(x + 2)
            rail_y = math.ceil(y + 4)
            fig['power'].append((cx, rail_y, 'supply', up))
            last = None
            stops = []
            while i < len(plan):
                ref, unit, v, tp, bp = plan[i]
                step = math.ceil(v['box'][2] - v['core'][0] + 2)
                px = cx if last is None else last
                if last is not None and px + step > right + 6:
                    break
                tx, ty, _ = v['pins'][tp]
                sx, sy = px - tx, rail_y + 2 - ty
                lines = v['lines']
                fig['symbols'].append({'ref': ref, 'unit': unit, 'x': sx, 'y': sy, 'rot': v['rot'], 'mirror': False,
                                       'text': (v['text'][0] + sx, v['text'][1] + sy, v['text'][2] + sx, v['text'][3] + sy), 'just': 'left', 'lines': lines})
                fig['wires'].append(((px, rail_y), (px, rail_y + 2)))
                gx, gy, _ = v['pins'][bp]
                if is_power(down, board) == 'ground':
                    fig['power'].append((gx + sx, gy + sy, 'ground', down))
                else:
                    fig['names'].append((down, gx + sx, gy + sy, 270, 'join'))
                    fig['down'] = True
                stops.append(px)
                boxes.append((v['box'][0] + sx, rail_y - 4, v['box'][2] + sx, gy + sy + 4))
                row_h = max(row_h, gy + sy + 4 - y)
                last = px + step
                i += 1
            fig['wires'] += list(zip([(s, rail_y) for s in stops], [(s, rail_y) for s in stops[1:]]))
            fig['dots'] += [(s, rail_y) for s in stops[:-1]]
            serves = sorted({str(parts[c[0]]['at_pin']) for c in cells if parts[c[0]].get('at_pin')})
            if first and serves:
                fig['captions'].append((x, y + row_h + 1.2, 'close to ' + ', '.join(serves)))
                row_h += 2
            first = False
            x = last + 3
    if alone:
        b = union(boxes) if boxes else (0, 0, 0, 0)
        x, y = x0, math.ceil(b[3]) + 4
        for ref, net, rows in alone:
            v = symbol_view(rows, body_of(syms[ref], 1), parts[ref], ref, '', {})
            num = rows[0][0]
            px, py, d = v['pins'][num]
            wide = math.ceil(max(v['box'][2] - v['box'][0], text_width(net) + 5)) + 2
            if x > x0 and x + wide > right:
                x, y = x0, y + 14
            sx, sy = math.ceil(x - v['box'][0]), math.ceil(y - v['box'][1])
            fig['symbols'].append({'ref': ref, 'unit': 1, 'x': sx, 'y': sy, 'rot': 0, 'mirror': False, 'just': v['just'], 'lines': v['lines'],
                                   'text': (v['text'][0] + sx, v['text'][1] + sy, v['text'][2] + sx, v['text'][3] + sy)})
            px, py = px + sx, py + sy
            if nc.match(net):
                fig['nc'].append((px, py))
            elif kinds.get(net) == 'ground':
                fig['power'].append((px, py, 'ground', net))
            else:
                fig['wires'].append(((px, py), (px, py + 2)))
                fig['names'].append((net, px, py + 2, 0, 'tag'))
            boxes.append((x, y, x + wide, py + 4))
            x += wide
    b = union(boxes) if boxes else (0, 0, 10, 10)
    fig['box'] = b
    fig['score'] = best[0] if best else 0
    return fig
