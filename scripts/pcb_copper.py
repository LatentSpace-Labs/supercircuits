"""pcb_copper.py - what pcb_tool.py works out from the copper that is really on the board.

    links       tracks under a zone, from pad to pad, so that the autorouter knows what the zone already joins
    inductance  of a loop through parts and copper, as fast current sees it

pcb_kicad.py reads the copper (job "copper"); all coordinates are in mm from the board's top left corner. A grid row
is one Python integer, bit i for column i. links needs the standard library only, inductance needs numpy.
"""
import math
from collections import deque


class Bad(Exception):
    pass


# ---------------------------------------------------------------- copper on a grid

class Grid:
    """Sample points at x0 + i * step, y0 + j * step."""

    def __init__(self, box, step):
        self.x0, self.y0, self.step = box[0], box[1], step
        self.nx, self.ny = int((box[2] - box[0]) / step + 1e-6) + 1, int((box[3] - box[1]) / step + 1e-6) + 1

    def cell(self, x, y):
        return round((x - self.x0) / self.step), round((y - self.y0) / self.step)

    def point(self, i, j):
        return self.x0 + i * self.step, self.y0 + j * self.step

    def paint(self, rows, rings):
        """Set the points inside a polygon: its outline and holes together, even-odd."""
        edges = [(a, b) for r in rings for a, b in zip(r, r[1:] + r[:1]) if a[1] != b[1]]
        if not edges:
            return
        low, high = min(min(a[1], b[1]) for a, b in edges), max(max(a[1], b[1]) for a, b in edges)
        first, last = max(0, math.ceil((low - self.y0) / self.step)), min(self.ny - 1, math.floor((high - self.y0) / self.step))
        cross = {}
        for a, b in edges:
            if a[1] > b[1]:
                a, b = b, a
            slope = (b[0] - a[0]) / (b[1] - a[1])
            for j in range(max(first, math.ceil((a[1] - self.y0) / self.step)), last + 1):
                y = self.y0 + j * self.step
                if y >= b[1]:
                    break
                if y >= a[1]:
                    cross.setdefault(j, []).append(a[0] + (y - a[1]) * slope)
        for j, xs in cross.items():
            xs.sort()
            for a, b in zip(xs[::2], xs[1::2]):
                i, k = max(0, math.ceil((a - self.x0) / self.step - 1e-9)), min(self.nx - 1, math.floor((b - self.x0) / self.step + 1e-9))
                if k >= i:
                    rows[j] |= ((1 << (k - i + 1)) - 1) << i

    def empty(self):
        return [0] * self.ny


def capsule(a, b, width):
    """A track as a polygon."""
    r, t = width / 2, math.atan2(b[1] - a[1], b[0] - a[0])
    return [[q[0] + r * math.cos(t + s + k * math.pi / 8), q[1] + r * math.sin(t + s + k * math.pi / 8)]
            for q, s in ((b, -math.pi / 2), (a, math.pi / 2)) for k in range(9)]


def paint_net(grid, copper, net, layer):
    rows = grid.empty()
    for z in copper['zones']:
        if z['net'] == net and z['layer'] == layer:
            for rings in z['polygons']:
                grid.paint(rows, rings)
    for d in copper['pads']:
        if d['net'] == net and layer in d['shapes']:
            for rings in d['shapes'][layer]:
                grid.paint(rows, rings)
    for t in copper['tracks']:
        if t['net'] == net and t['layer'] == layer:
            grid.paint(rows, [capsule(t['a'], t['b'], t['width'])])
    for v in copper['vias']:
        if v['net'] == net and layer in v['layers']:
            grid.paint(rows, [capsule(v['at'], v['at'], v['dia'])])
    return rows


class Union:
    def __init__(self):
        self.up = {}

    def root(self, n):
        self.up.setdefault(n, n)
        while self.up[n] != n:
            self.up[n] = self.up[self.up[n]]
            n = self.up[n]
        return n

    def join(self, a, b):
        a, b = self.root(a), self.root(b)
        self.up[a] = b
        return a != b


# ---------------------------------------------------------------- links under a zone

def shrink(rows, r):
    """The points whose surroundings, r cells wide, are copper too."""
    reach = {d: int(math.sqrt(r * r - d * d)) for d in range(-int(r), int(r) + 1)}
    narrow = {}
    for e in set(reach.values()):
        narrow[e] = []
        for row in rows:
            got = row
            for k in range(1, e + 1):
                got &= (row << k) & (row >> k)
            narrow[e].append(got)
    out = []
    for j in range(len(rows)):
        got = -1
        for d, e in reach.items():
            got &= narrow[e][j + d] if 0 <= j + d < len(rows) else 0
        out.append(got)
    return out


def on_segment(q, a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    n = dx * dx + dy * dy
    t = 0 if n == 0 else max(0, min(1, ((q[0] - a[0]) * dx + (q[1] - a[1]) * dy) / n))
    return math.hypot(q[0] - a[0] - t * dx, q[1] - a[1] - t * dy)


def joined(copper, net, plane):
    """What tracks and vias of a net join already. plane: an inner plane joins its vias."""
    u = Union()
    tracks = [(k, t) for k, t in enumerate(copper['tracks']) if t['net'] == net]
    vias = [(k, v) for k, v in enumerate(copper['vias']) if v['net'] == net]
    pads = [(k, d) for k, d in enumerate(copper['pads']) if d['net'] == net]
    for k, t in tracks:
        for m, s in tracks:
            if m > k and s['layer'] == t['layer'] and min(on_segment(s['a'], t['a'], t['b']), on_segment(s['b'], t['a'], t['b']),
                                                          on_segment(t['a'], s['a'], s['b']), on_segment(t['b'], s['a'], s['b'])) < (t['width'] + s['width']) / 2:
                u.join(('t', k), ('t', m))
        for m, v in vias:
            if t['layer'] in v['layers'] and on_segment(v['at'], t['a'], t['b']) < (t['width'] + v['dia']) / 2:
                u.join(('t', k), ('v', m))
        for m, d in pads:
            b = d['box']
            if t['layer'] in d['shapes'] and (on_segment(d['at'], t['a'], t['b']) < t['width'] / 2
                                              or any(b[0] <= q[0] <= b[2] and b[1] <= q[1] <= b[3] for q in (t['a'], t['b']))):
                u.join(('t', k), ('p', m))
    if plane:
        for m, _ in vias[1:]:
            u.join(('v', vias[0][0]), ('v', m))
    return u


def links(copper, zone, layer, width, plane=False):
    """Tracks inside the filled copper of one zone that join the pads and vias it joins. Returns tracks of that width."""
    net = zone['net']
    points = [q for z in copper['zones'] if z['net'] == net and z['layer'] == layer and z['name'] == zone['name'] for r in z['polygons'] for q in r[0]]
    if not points:
        return []
    box = [f(q[k] for q in points) + s for f, s, k in ((min, -.5, 0), (min, -.5, 1), (max, .5, 0), (max, .5, 1))]
    grid = Grid(box, max(0.1, math.sqrt((box[2] - box[0]) * (box[3] - box[1]) / 4e5)))
    room = shrink(paint_net(grid, copper, net, layer), width / 2 / grid.step + 0.75)
    ends = []
    for kind, found in (('p', [(k, d['at'], d['box']) for k, d in enumerate(copper['pads']) if d['net'] == net and layer in d['shapes']]),
                        ('v', [(k, v['at'], (*v['at'], *v['at'])) for k, v in enumerate(copper['vias']) if v['net'] == net and layer in v['layers']])):
        for k, at, b in found:
            i, j = grid.cell(*at)
            if not (0 <= i < grid.nx and 0 <= j < grid.ny):
                continue
            spots = [(i, j)] + sorted(((x, y) for x in range(grid.cell(b[0], 0)[0], grid.cell(b[2], 0)[0] + 1) for y in range(grid.cell(0, b[1])[1], grid.cell(0, b[3])[1] + 1)),
                                      key=lambda q: math.dist(q, (i, j)))
            spot = next((q for q in spots if 0 <= q[0] < grid.nx and 0 <= q[1] < grid.ny and room[q[1]] >> q[0] & 1), None)
            if spot:
                ends.append(((kind, k), at if spot == (i, j) else grid.point(*spot), spot))
    u, owner, back, far, meet = joined(copper, net, plane), {}, {}, {}, []
    todo = deque()
    for n, (_, _, spot) in enumerate(ends):
        if spot in owner:
            u.join(ends[owner[spot]][0], ends[n][0])
        else:
            owner[spot], back[spot], far[spot] = n, None, 0
            todo.append(spot)
    while todo:             # grow from every pad at once; where two growths meet is a possible link
        c = todo.popleft()
        for dx, dy in ((1, 0), (0, 1), (-1, 0), (0, -1), (1, 1), (-1, 1), (-1, -1), (1, -1)):
            q = c[0] + dx, c[1] + dy
            if not (0 <= q[0] < grid.nx and 0 <= q[1] < grid.ny and room[q[1]] >> q[0] & 1):
                continue
            if q not in owner:
                owner[q], back[q], far[q] = owner[c], c, far[c] + 1
                todo.append(q)
            elif owner[q] != owner[c]:
                meet.append((far[c] + far[q], c, q))
    out = []
    for _, a, b in sorted(meet):
        if not u.join(ends[owner[a]][0], ends[owner[b]][0]):
            continue
        way = []
        for q, front in ((a, True), (b, False)):
            some = []
            while q is not None:
                some.append(q)
                q = back[q]
            way = some[::-1] if front else way + some
        keep = [way[0]]
        while keep[-1] != way[-1]:      # the straightest path that stays inside
            at = way.index(keep[-1])
            step = len(way) - 1
            while step > at + 1 and not all(room[round(keep[-1][1] + (way[step][1] - keep[-1][1]) * k / m)] >> round(keep[-1][0] + (way[step][0] - keep[-1][0]) * k / m) & 1
                                            for m in [2 * max(abs(way[step][0] - keep[-1][0]), abs(way[step][1] - keep[-1][1]))] for k in range(m + 1)):
                step -= 1
            keep.append(way[step])
        pts = [ends[owner[a]][1], *(grid.point(*q) for q in keep[1:-1]), ends[owner[b]][1]]
        out += [{'net': net, 'layer': layer, 'width': width, 'a': [round(v, 4) for v in p], 'b': [round(v, 4) for v in q]} for p, q in zip(pts, pts[1:]) if p != q]
    return out


# ---------------------------------------------------------------- inductance of a loop

MU = 4e-7 * math.pi
FINE = 5                # samples of the copper per grid step
MOST = 3000             # branches in one direction: memory and time grow with the square and the cube


def sheets(np, dx, dy, w, a):
    """The integral of 1/r over two parallel squares of side a, shifted by dx, dy and w apart (closed form)."""
    def f(u, v):
        r = np.sqrt(u * u + v * v + w * w)

        def ln(p, q):       # log(r + p), also where p is negative and the sum nearly zero
            return np.log(np.maximum(np.where(p > 0, r + p, (q * q + w * w) / np.maximum(r - p, 1e-300)), 1e-300))
        return (u * (v * v - w * w) / 2 * ln(u, v) + v * (u * u - w * w) / 2 * ln(v, u) - (u * u - 2 * w * w + v * v) * r / 6
                - (u * v * w * np.arctan2(u * v, w * r) if w else 0))
    total = 0
    for i, p in ((-1, 1), (0, -2), (1, 1)):
        for j, q in ((-1, 1), (0, -2), (1, 1)):
            total = total + p * q * f(dx + i * a, dy + j * a)
    return total


def solve(nodes, height, step, risers, source, sink):
    """Inductance in nH between two groups of nodes, for current that has settled on the lowest inductance.

    nodes: {(layer, i, j): {neighbours}} on a grid of `step` mm; each pair of neighbours is a sheet one step wide.
    height: z of each layer. risers: (node, node, x, y, radius) are the vertical pieces: vias and the ends of parts.
    """
    import numpy as np
    u = Union()
    for a, b, *_ in risers:
        if abs(height[a[0]] - height[b[0]]) < 1e-6:
            u.join(a, b)
    for group in (source, sink):
        for n in group[1:]:
            u.join(n, group[0])
    whole = Union()
    for n, near in nodes.items():
        for m in near:
            whole.join(n, m)
    for a, b, *_ in risers:
        whole.join(a, b)
    for group in (source, sink):
        for n in group[1:]:
            whole.join(n, group[0])
    if whole.root(source[0]) != whole.root(sink[0]):
        raise Bad('the loop does not close')
    live = {n for n in nodes if whole.root(n) == whole.root(source[0])}      # what nothing joins carries no current
    number = {}
    index = {n: number.setdefault(u.root(n), len(number)) for n in live}
    size, scale = len(number), MU / (4 * math.pi) * 1e-3
    y = np.zeros((size, size))

    def add(m, a, b):
        away = np.zeros((len(a), size))
        r = np.arange(len(a))
        away[r, a] += 1
        away[r, b] -= 1
        y[:] += away.T @ np.linalg.solve(m, away)
    for d in ((1, 0), (0, 1)):
        br = [(n, m) for n in sorted(live) for m in nodes[n] if (m[1] - n[1], m[2] - n[2]) == d]
        if not br:
            continue
        if len(br) > MOST:
            raise MemoryError(len(br))
        i, j = (np.array([n[k] for n, _ in br]) for k in (1, 2))
        z = np.array([height[n[0]] for n, _ in br])
        di, dj, dz = abs(np.subtract.outer(i, i)), abs(np.subtract.outer(j, j)), np.round(abs(np.subtract.outer(z, z)), 5)
        g = np.arange(max(di.max(), dj.max()) + 1) * float(step)
        m = np.empty(di.shape)
        for w in np.unique(dz):
            at = dz == w
            m[at] = sheets(np, g[:, None], g[None, :], float(w), step)[di[at], dj[at]]
        add(m * scale / step ** 2, [index[a] for a, _ in br], [index[b] for _, b in br])
    up = {}
    for a, b, px, py, r in risers:
        lo, hi = sorted((height[a[0]], height[b[0]]))
        if a in live and index[a] != index[b] and hi - lo >= 1e-6:
            up[round(px, 3), round(py, 3), lo, hi] = (index[a], index[b], px, py, r, lo, hi, 1 if height[a[0]] < height[b[0]] else -1)
    if up:                  # round wires; they do not couple with the flat sheets, which are at right angles
        a, b, px, py, r, lo, hi, sign = (np.array(v) for v in zip(*up.values()))
        away = np.sqrt(np.subtract.outer(px, px) ** 2 + np.subtract.outer(py, py) ** 2)
        away = np.maximum(away, np.maximum.outer(r, r))

        def f(v):
            return v * np.arcsinh(v / away) - np.sqrt(v * v + away * away)
        m = f(np.subtract.outer(hi, lo)) + f(np.subtract.outer(lo, hi)) - f(np.subtract.outer(hi, hi)) - f(np.subtract.outer(lo, lo))
        add(m * scale * np.outer(sign, sign), a, b)
    s, t = index[source[0]], index[sink[0]]
    keep = [k for k in range(size) if k != t and y[k, k] > 0]
    rhs = np.zeros(size)
    rhs[s] = 1
    v = np.linalg.solve(y[np.ix_(keep, keep)] + 1e-9 * y[s, s] * np.eye(len(keep)), rhs[keep])
    return float(v[keep.index(s)]) * 1e9


def cells(rows, nx, ny):
    """Grid steps with copper: {(i, j): the largest connected patch in that step}, each step FINE samples wide."""
    out, full = {}, (1 << FINE) - 1
    for j in range(ny):
        block = rows[j * FINE:(j + 1) * FINE]
        if not any(block):
            continue
        for i in range(nx):
            bits = [r >> i * FINE & full for r in block]
            if all(b == full for b in bits):
                out[i, j] = bits
                continue
            left, best = {(x, y) for y, b in enumerate(bits) for x in range(FINE) if b >> x & 1}, set()
            while left:
                patch = todo = {left.pop()}
                while todo:
                    todo = {(x + a, y + b) for x, y in todo for a, b in ((1, 0), (-1, 0), (0, 1), (0, -1))} & left
                    left -= todo
                    patch = patch | todo
                best = max(best, patch, key=len)
            if len(best) >= 0.15 * FINE ** 2:
                out[i, j] = [sum(1 << x for x, y in best if y == k) for k in range(FINE)]
    return out


def two_sides(copper, ref, nets=None):
    """The pads of a part as two groups, one per net."""
    pads = [d for d in copper['pads'] if d['ref'] == ref and d['net']]
    if not pads:
        raise Bad(f'{ref} is not on the board')
    names = nets or sorted({d['net'] for d in pads})
    if len(names) != 2 or any(all(d['net'] != n for d in pads) for n in names):
        raise Bad(f"{ref} is on nets {sorted({d['net'] for d in pads})}: say which two the current uses, "
                  f'{{ ref = "{ref}", nets = ["...", "..."] }}')
    return [[d for d in pads if d['net'] == n] for n in names]


def around(pads):
    return (min(d['box'][0] for d in pads), min(d['box'][1] for d in pads), max(d['box'][2] for d in pads), max(d['box'][3] for d in pads))


def loop_nets(copper, parts, gap):
    """parts and gap: [(ref, nets or None)]. The nets that the loop's current uses."""
    return sorted({side[0]['net'] for ref, nets in parts + [gap] for side in two_sides(copper, ref, nets)})


def inductance(copper, parts, gap, stack, height=0.55, box=None, layers=None, step=0.5):
    """nH of the loop through `parts` (parallel ones all named) as seen where the part `gap` opens it: (nH, step, lowest, highest).

    A grid can break a narrow neck or join two pads, so three grids, shifted by a third of a step, are solved: the
    middle one counts and the spread says how far to trust it.
    """
    try:
        import numpy  # noqa: F401
    except ImportError:
        raise Bad('loop inductance needs numpy: python3 -m pip install numpy') from None
    sides = {ref: two_sides(copper, ref, nets) for ref, nets in parts + [gap]}
    nets = {s[0]['net'] for pair in sides.values() for s in pair}
    if not box:
        b = around([d for pair in sides.values() for s in pair for d in s])
        box = (b[0] - 3, b[1] - 3, b[2] + 3, b[3] + 3)
    names = copper['layers']
    z, height_of = 0.0, {}
    for k, name in enumerate(names):
        height_of[name] = -z
        z += stack[k] if k < len(stack) else 0
    used = [n for n in names if not layers or n in layers]
    while True:
        got, why = [], None
        try:
            for k in range(3):
                d = k * step / 3
                try:
                    got.append(_inductance(copper, sides, gap[0], nets, (box[0] - d, box[1] - d, box[2], box[3]), used, height_of, height, step))
                except Bad as e:
                    why = e
            if len(got) < 2:
                raise why
            return sorted(got)[len(got) // 2], step, min(got), max(got)
        except MemoryError as e:
            step = round(step * max(1.1, math.sqrt(e.args[0] / MOST)), 2)
            if step > 2:
                raise Bad('the area is too large: give the loop a box') from None


def _inductance(copper, sides, gap, nets, box, used, height_of, height, step):
    small = Grid(box, step / FINE)
    nx, ny = small.nx // FINE + 1, small.ny // FINE + 1

    def cell(x, y):
        return int((x - box[0] + step / FINE / 2) // step), int((y - box[1] + step / FINE / 2) // step)
    nodes, net_of = {}, {}
    for layer in used:
        for net in nets:
            rows = paint_net(small, copper, net, layer)
            got = cells(rows + [0] * FINE, nx, ny)
            for (i, j), bits in got.items():
                if (layer, i, j) in net_of:         # two nets in one step: the larger has it
                    if sum(b.bit_count() for b in bits) <= net_of[layer, i, j][1]:
                        continue
                    for m in nodes.pop((layer, i, j)):
                        nodes[m].discard((layer, i, j))
                nodes[layer, i, j], net_of[layer, i, j] = set(), (net, sum(b.bit_count() for b in bits), bits)
    for (layer, i, j), (net, _, bits) in net_of.items():
        for di, dj in ((1, 0), (0, 1)):
            there = net_of.get((layer, i + di, j + dj))
            if there and there[0] == net and (any(a >> FINE - 1 & 1 and b & 1 for a, b in zip(bits, there[2])) if di else bits[-1] & there[2][0]):
                nodes[layer, i, j].add((layer, i + di, j + dj))
                nodes[layer, i + di, j + dj].add((layer, i, j))
    heights, risers = dict(height_of), []

    def under(d, layer):
        """The nodes a pad covers."""
        a, b = cell(d['box'][0], d['box'][1]), cell(d['box'][2], d['box'][3])
        return [(layer, i, j) for i in range(a[0], b[0] + 1) for j in range(a[1], b[1] + 1) if net_of.get((layer, i, j), ('',))[0] == d['net']]
    for v in copper['vias'] + [{'net': d['net'], 'at': d['at'], 'drill': d['drill'], 'layers': list(d['shapes'])} for d in copper['pads'] if d['drill'] and d['net'] in nets]:
        if v['net'] in nets:
            i, j = cell(*v['at'])
            chain = [(n, i, j) for n in used if n in v['layers'] and net_of.get((n, i, j), ('',))[0] == v['net']]
            risers += [(a, b, *v['at'], v['drill'] / 2) for a, b in zip(chain, chain[1:])]
    port = {}
    for ref, pair in sides.items():
        top = {n for s in pair for d in s for n in d['shapes']}
        side = used[0] if copper['layers'][0] in top and used[0] == copper['layers'][0] else used[-1]
        if side not in top:
            raise Bad(f'{ref}: its pads are on none of the layers given')
        spots = []
        for s in pair:
            got = {q for d in s for q in under(d, side)}
            if not got:         # a small pad beside another net's: the nearest copper of its own net
                own = [n for n, v in net_of.items() if n[0] == side and v[0] == s[0]['net']]
                near = [(min(math.dist((box[0] + (n[1] + .5) * step, box[1] + (n[2] + .5) * step), d['at']) for d in s), n) for n in own]
                got = {n for r, n in near if r <= 1.5 * step}
            spots.append(sorted(got))
        for s, got in zip(pair, spots):
            if not got:
                raise Bad(f"{ref}: no {s[0]['net']} copper found at its pads; is it inside the box?")
        if ref == gap:
            port = spots
            continue
        (a, b), sheet = (around(s) for s in pair), f'part {side}'
        heights[sheet] = height_of[side] + (height if side == copper['layers'][0] else -height)
        ca, cb = (((q[0] + q[2]) / 2, (q[1] + q[3]) / 2) for q in (a, b))
        flat = abs(cb[0] - ca[0]) >= abs(cb[1] - ca[1])         # along x
        w = 1 if flat else 0
        lo, hi = max(a[w], b[w]), min(a[w + 2], b[w + 2])
        if hi <= lo:
            lo, hi = min(ca[w], cb[w]), max(ca[w], cb[w])
        (ia, ja), (ib, jb) = cell(*ca), cell(*cb)
        i0, i1 = sorted((ia, ib) if flat else (ja, jb))
        rows = [k for k in range(cell(lo, lo)[w], cell(hi, hi)[w] + 1) if lo <= box[w] + (k + .5) * step <= hi] or [(ja if flat else ia)]
        made = {}
        for k in rows:
            for i in range(i0, i1 + 1):
                key = (sheet, i, k) if flat else (sheet, k, i)
                if key not in nodes:
                    nodes[key] = set()
                    made[key] = (i, k)
        for key in made:
            for n in ((sheet, key[1] + 1, key[2]), (sheet, key[1], key[2] + 1)):
                if n in made:
                    nodes[key].add(n)
                    nodes[n].add(key)
        first_a = (ia if flat else ja) == i0
        for end, got in ((i0, spots[0 if first_a else 1]), (i1, spots[1 if first_a else 0])):
            for key, (i, _) in made.items():
                if i == end:
                    below = min(got, key=lambda q: math.dist(q[1:], key[1:]))
                    risers.append((key, below, box[0] + (key[1] + .5) * step, box[1] + (key[2] + .5) * step, step / 4))
    try:
        return solve(nodes, heights, step, risers, *port)
    except Bad as e:
        raise Bad(f"{e}: no copper path through {', '.join(r for r in sides if r != gap)} from one side of {gap} to the other. Name every part "
                  'in the path, and check the box and the layers') from None
