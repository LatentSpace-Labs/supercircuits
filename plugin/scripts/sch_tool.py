"""sch_tool.py - turn a checked connection table into a KiCad schematic, and prove they match.

The table (design/connections.toml) says what connects to what, pin by pin, before anything is drawn:

    [board]
    name = "vent-ctrl"
    title = "Vent controller"
    rev = "A"
    driven = ["+24V", "GND"]           # nets fed from a connector: get a PWR_FLAG so ERC knows

    [parts.U2]
    symbol = "Regulator_Linear:AMS1117-3.3"      # KiCad library symbol
    value = "AMS1117-3.3"
    mpn = "AMS1117-3.3"
    footprint = "Package_TO_SOT_SMD:SOT-223-3_TabPin2"
    block = "3.3 V supply"             # parts of one block share a figure
    rating = "1 %"                     # optional: tolerance, dielectric, voltage; for the parts list, not printed on the figure
    source = "datasheet rev B p.1"     # where the pin table was read
    pins = { 1 = "GND", 2 = "+3V3", 3 = "+5V" }  # every pin: a net, or "NC" if left open on purpose

    [parts.U1]                         # no library symbol: list the pins and a box is drawn
    names = { 1 = "VIN:power_in", 2 = "GND:power_in", 3 = "OUT:output" }
    pins = { 1 = "+24V", 2 = "GND", 3 = "GATE_A" }
    ...

    [parts.U3]                         # op-amps and comparators: say which pins form an amplifier and it is a triangle
    amps = [ { plus = 3, minus = 2, out = 1 }, { plus = 5, minus = 6, out = 7 } ]

    [blocks."3.3 V supply"]            # one block is one figure: one function, up to about 25 parts
    path = ["+5V", "U2", "+3V3"]       # the main path, left to right: the parts the power or the signal runs through, and nets
    sheet = "Input and supplies"       # blocks with the same sheet share a page: neighbours on the signal path, up to three
    purpose = "Makes 3.3 V for the logic from the 5 V rail."
    notes = ["U2 needs 10 uF on its output with less than 0.5 ohm ESR.", "..."]   # printed under the figure

    python3 sch_tool.py lint  design/connections.toml [--symbols DIR]
    python3 sch_tool.py build design/connections.toml -o hw/vent-ctrl.kicad_sch [--symbols DIR]
    python3 sch_tool.py check design/connections.toml hw/vent-ctrl.net

lint:  FAIL a pin the symbol has and the table does not (or the reverse), a net with one pin, a part
       with no value; UNVERIFIED a part with no MPN, footprint or pin source; DRAWING what would make
       the sheets hard to read (these do not fail).
build: refuses a table that fails lint. Writes a first page and one file per sheet, with the wires drawn.
       The first page is a block diagram: a box per sheet and what runs between them. The figures of a sheet
       stand in columns, read down, then across, on the smallest paper that holds them.
       Figures are lettered A, B, ... through the whole schematic. The parts of `path` stand on one line and
       their nets are wires, supplies too; what hangs on them hangs below. Elsewhere supplies are symbols,
       up, and grounds point down. A net that leaves the figure is an arrow that says where it goes
       ("to U5, fig. J"). Three or more equal parts in parallel are one symbol with their number ("4 x 10 uF");
       all of them are in the netlist. A part with 24 pins or more is a box with the pins that are used;
       the open ones are counted beside it. It overwrites only files it made itself and that nobody has
       edited since; --force overrides.
       When a sheet looks poor, help the drawing instead of editing the file:
       seed = 2 or tries = 8 in [blocks."..."] gives another arrangement; at = [x, y], rot = 90 or
       mirror = true in a part fixes it (units of 2.54 mm); left, right, top, bottom = [pins] move the
       pins of a box; stack = false in a block draws equal parts one by one; compact = false in a part shows
       every pin of a big one; [board] ground, supply, signal = [nets] say what is drawn as a supply symbol.
check: compares the netlist exported from the schematic with the table, pin by pin. It does not
       matter who drew the schematic:
       kicad-cli sch export netlist --format kicadsexpr -o hw/vent-ctrl.net hw/vent-ctrl.kicad_sch
Neither knows whether the table itself is right: that needs the datasheet and a reviewer.
Exit codes: 0 pass, 1 any FAIL, 2 bad input, 3 only UNVERIFIED. Python 3.11+, standard library only.
"""
import argparse
import hashlib
import itertools
import math
import os
import re
import sys
import tomllib
import uuid
from concurrent.futures import ProcessPoolExecutor
from concurrent.futures.process import BrokenProcessPool
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import kicad_netlist as kn  # noqa: E402
import sch_draw as draw  # noqa: E402

SYMBOL_DIRS = ('/usr/share/kicad/symbols', '/usr/local/share/kicad/symbols',
               '/Applications/KiCad/KiCad.app/Contents/SharedSupport/symbols',
               'C:/Program Files/KiCad/10.0/share/kicad/symbols', 'C:/Program Files/KiCad/9.0/share/kicad/symbols',
               'C:/Program Files/KiCad/8.0/share/kicad/symbols')
PIN_TYPES = {'input', 'output', 'bidirectional', 'tri_state', 'passive', 'free', 'unspecified', 'power_in',
             'power_out', 'open_collector', 'open_emitter', 'no_connect'}
NC = re.compile(r'^(NC|N/C|DNC)$', re.I)
GRID = 2.54
MARK = 'supercircuits sch_tool'
NS = uuid.UUID('6f1c0c51-5a0e-4a55-9a3e-0f6f5b0c7a11')


class Bad(Exception):
    pass


class Q(str):
    """A quoted string, so writing the file back keeps the quotes."""


def parse(text):
    stack, cur = [], []
    for tok in kn.tokenize(text):
        if tok == '(':
            stack.append(cur)
            cur = []
        elif tok == ')':
            if not stack:
                raise Bad('unbalanced )')
            done, cur = cur, stack.pop()
            cur.append(done)
        else:
            cur.append(Q(tok[1]) if tok[0] == 'str' else tok[1])
    if stack or len(cur) != 1:
        raise Bad('not a single s-expression')
    return cur[0]


def dump(x, depth=0):
    if isinstance(x, Q):
        return '"' + x.replace('\\', '\\\\').replace('"', '\\"').replace('\n', '\\n') + '"'
    if isinstance(x, float):
        return f'{x:.4f}'.rstrip('0').rstrip('.') or '0'
    if not isinstance(x, list):
        return str(x)
    if any(isinstance(i, list) for i in x) and depth < 6:
        pad = '\n' + '  ' * (depth + 1)
        out = '('
        for i, item in enumerate(x):
            out += ((pad if isinstance(item, list) else ' ') if i else '') + dump(item, depth + 1)
        return out + ')'
    return '(' + ' '.join(dump(i, depth + 1) for i in x) + ')'


def kids(node, name):
    return [i for i in node if isinstance(i, list) and i and i[0] == name]


def uid(*parts):
    """The same table gives the same file, so a rebuild shows only real changes."""
    return Q(str(uuid.uuid5(NS, '/'.join(map(str, parts)))))


# ---------------------------------------------------------------- symbols

class Library:
    def __init__(self, folder):
        self.dirs = [Path(d) for d in ([folder] if folder else [os.environ.get('KICAD_SYMBOL_DIR'), *SYMBOL_DIRS]) if d]
        self.cache = {}

    def load(self, lib):
        if lib in self.cache:
            return self.cache[lib]
        for d in self.dirs:
            one, many = d / f'{lib}.kicad_sym', d / f'{lib}.kicad_symdir'
            files = [one] if one.is_file() else sorted(many.glob('*.kicad_sym')) if many.is_dir() else []
            if files:
                self.cache[lib] = {s[1]: s for f in files for s in kids(parse(f.read_text(encoding='utf-8')), 'symbol')}
                return self.cache[lib]
        raise Bad(f'symbol library {lib!r} not found in {", ".join(map(str, self.dirs)) or "any folder"}: '
                  'pass --symbols, or give the part "names" instead of "symbol"')

    def get(self, lib_id):
        lib, _, name = lib_id.partition(':')
        syms = self.load(lib)
        if name not in syms:
            near = [n for n in syms if n.lower().startswith(name.lower()[:5])][:6]
            raise Bad(f'no symbol {name!r} in {lib}' + (f'; near: {", ".join(near)}' if near else ''))
        sym, base = syms[name], syms[name]
        while kids(base, 'extends'):
            base = syms[kids(base, 'extends')[0][1]]
        own = {p[1]: p for p in kids(sym, 'property')}
        out = [base[0], Q(lib_id)]
        for item in base[2:]:
            if isinstance(item, list) and item[0] == 'property':
                out.append(own.get(item[1], item))
            elif isinstance(item, list) and item[0] == 'symbol':
                out.append(['symbol', Q(name + item[1][len(base[1]):]), *item[2:]])
            else:
                out.append(item)
        return out


SIDES = ('left', 'right', 'top', 'bottom')
BIG = 24                     # from this many pins on, a part is drawn as a box with only the pins that are used


def big_box(ref, part, sym, home, far, board):
    """A processor as a reader wants it: supplies above, grounds below, what is wired on this figure at the left, what goes to
    other figures at the right in the order of the figures. Open pins stay in the symbol, hidden, and are counted.

    home: nets with another part in this block. far: {net: place of the figure it goes to}."""
    units = units_of(sym)
    rows = [r for u in units.values() for r in u]
    if len(units) != 1 or len(rows) < BIG or not re.match(r'U\d', ref) or part.get('compact') is False or 'amps' in part:
        return None
    told = {str(n) for k in SIDES for n in part.get(k, ())}
    open_pins = [r for r in rows if NC.match(part['pins'][r[0]]) and r[0] not in told]
    names = {r[0]: f'{r[1]}:{r[2]}' for r in rows if r not in open_pins}
    sides = {k: list(part.get(k, ())) for k in SIDES}
    if not told:
        left, right = [], []
        for num in names:
            net = part['pins'][num]
            kind = draw.is_power(net, board)
            if kind:
                sides['bottom' if kind == 'ground' else 'top'].append(num)
            elif net in home or net not in far:
                left.append(num)
            else:
                right.append(num)
        right.sort(key=lambda n: (far[part['pins'][n]], list(names).index(n)))
        groups = list(dict.fromkeys(far[part['pins'][n]] for n in right))
        while len(groups) > 1 and len(right) - len(left) > 6:         # whole groups move, so that a figure's signals stay together
            last = groups.pop()
            left += [n for n in right if far[part['pins'][n]] == last]
            right = [n for n in right if far[part['pins'][n]] != last]
        sides['left'], sides['right'] = left, right
        for k in ('top', 'bottom'):
            sides[k].sort(key=lambda n: part['pins'][n])
        left.sort(key=lambda n: part['pins'][n] not in home)            # below them the ones that only leave
    out = box_symbol(ref, {**part, 'names': names, **sides, 'roomy': max(len(sides['left']), len(sides['right'])) <= 16}, board)
    pins = kids(out, 'symbol')[-1]
    for i, r in enumerate(open_pins):
        pins.append(['pin', 'no_connect', 'line', ['at', round(GRID * (i % 8 - 4), 4), round(-GRID * (i // 8), 4), 0], ['length', 0], 'hide', ['name', Q(r[1]), FONT], ['number', Q(r[0]), FONT]])
    return out, len(open_pins)


def shown_units(sym):
    """units_of() without the pins that the symbol hides and nothing may be wired to."""
    dark = {kids(p, 'number')[0][1] for sub in kids(sym, 'symbol') for p in kids(sub, 'pin') if p[1] == 'no_connect' and ('hide' in p or ['hide', 'yes'] in p)}
    return {u: [r for r in rows if r[0] not in dark] for u, rows in units_of(sym).items()}


def box_symbol(ref, part, board=None):
    """A rectangle with the pins from the table: supplies on top, grounds below, inputs left, the rest right.

    `left`, `right`, `top` and `bottom` in the table name the pins of a side in order, and win over the types."""
    side, board = {k: [] for k in SIDES}, board or {}
    spec = {}
    for num, raw in part['names'].items():
        name, _, typ = str(raw).partition(':')
        typ = typ or 'unspecified'
        if typ not in PIN_TYPES:
            raise Bad(f'{ref} pin {num}: {typ!r} is not a KiCad pin type ({", ".join(sorted(PIN_TYPES))})')
        spec[str(num)] = (name, typ)
    told = {}
    for k in SIDES:
        for num in map(str, part.get(k, ())):
            if num not in spec or num in told:
                raise Bad(f'{ref}: {k} names pin {num}, which ' + ('is on two sides' if num in told else 'the part does not have'))
            told[num] = k
            side[k].append(num)
    connector = re.match(r'(J|P|CN|TB|X|K|SW)\d', ref) and not told
    for num, (name, typ) in spec.items():
        if num in told:
            continue
        net = str(part.get('pins', {}).get(num, ''))
        kind = draw.is_power(net, board)
        if net in part.get('_in', ()) and not connector:          # the main path enters on the left and leaves on the right
            where = 'left'
        elif net in part.get('_out', ()) and not connector:
            where = 'right'
        elif connector:
            where = 'right'
        elif kind == 'ground' and typ in ('power_in', 'passive', 'unspecified', 'power_out'):
            where = 'bottom'
        elif kind == 'supply' and typ == 'power_in':
            where = 'top'
        elif typ in ('input', 'power_in'):
            where = 'left'
        else:
            where = 'right'
        side[where].append(num)
    if not told and not connector:
        while len(side['right']) - len(side['left']) > 1:             # inputs stay left; the others may fill up that side
            move = next((n for n in side['right'] if spec[n][1] in ('passive', 'unspecified', 'bidirectional', 'free', 'no_connect')), None)
            if move is None:
                break
            side['right'].remove(move)
            side['left'].append(move)
    step = 2 * GRID if len(spec) <= 24 or part.get('roomy') else GRID                      # room for a part on every pin of a small symbol
    if connector and len(spec) > 6:
        step = GRID
    if 'amps' in part:
        return amp_symbol(ref, part, spec, board)
    nets = [[str(part.get('pins', {}).get(n, '')) for n in side[k]] for k in ('top', 'bottom')]
    wide = 4 if any(a != b and len(a + b) > 6 for row in nets for a, b in zip(row, row[1:])) else 2     # room for the supply names
    longest = {k: max([len(spec[n][0]) for n in side[k]] + [0]) for k in SIDES}
    rows, cols = max(len(side['left']), len(side['right']), 1), max(len(side['top']), len(side['bottom']))
    tall = longest['top'] + longest['bottom']
    half = GRID * max(2, -(-((longest['left'] + longest['right']) * 1.1 + 4) // (2 * GRID)), cols * wide // 2 + 1)
    head, foot = GRID * -(-(longest['top'] * 1.1 + 1) // GRID) if side['top'] else 0, GRID * -(-(longest['bottom'] * 1.1 + 1) // GRID) if side['bottom'] else 0
    if tall and not (side['left'] and side['right']) and rows <= 2:
        head, foot = max(head, GRID), max(foot, GRID)
    height = head + foot + (rows - 1) * step + 2 * GRID
    up = GRID * -(-height // (2 * GRID))
    down = round(up - height, 4)
    name = f'{ref}_{re.sub(r"[^A-Za-z0-9_.-]", "_", str(part.get("mpn") or part.get("value") or "part"))}'

    def prop(k, v, y, hide=False):
        return ['property', Q(k), Q(v), ['at', 0, y, 0], FONT + (['hide'] if hide else [])]
    body = ['symbol', Q(f'{name}_0_1'),
            ['rectangle', ['start', -half, up], ['end', half, down],
             ['stroke', ['width', 0.254], ['type', 'default']], ['fill', ['type', 'background']]]]
    pins = ['symbol', Q(f'{name}_1_1')]

    def pin(num, x, y, ang):
        pins.append(['pin', spec[num][1], 'line', ['at', round(x, 4), round(y, 4), ang], ['length', GRID], ['name', Q(spec[num][0]), FONT], ['number', Q(num), FONT]])
    for k, sign, ang in (('left', -1, 0), ('right', 1, 180)):
        for i, num in enumerate(side[k]):
            pin(num, sign * (half + GRID), up - head - GRID - step * i, ang)
    for k, y, ang in (('top', up + GRID, 270), ('bottom', down - GRID, 90)):
        n = len(side[k])
        for i, num in enumerate(side[k]):
            pin(num, GRID * wide * (2 * i - (n - 1)) / 2, y, ang)
    return ['symbol', Q(f'project:{name}'), ['pin_names', ['offset', 0.8]], ['in_bom', 'yes'], ['on_board', 'yes'],
            prop('Reference', re.match(r'[A-Za-z]+', ref).group(0), up + 1.27), prop('Value', part.get('value', name), down - 1.27),
            prop('Footprint', part.get('footprint', ''), 0, True), prop('Datasheet', '', 0, True), body, pins]


def amp_symbol(ref, part, spec, board):
    """Op-amps and comparators as triangles, one unit each. A single one carries its supply pins; with more, the
    pins that are left get a small box of their own."""
    name = f'{ref}_{re.sub(r"[^A-Za-z0-9_.-]", "_", str(part.get("mpn") or part.get("value") or "part"))}'
    subs, used = [], set()

    def pin(num, x, y, ang, length=GRID, show=None):
        return ['pin', spec[num][1], 'line', ['at', round(x, 4), round(y, 4), ang], ['length', round(length, 4)], ['name', Q(show or spec[num][0]), FONT], ['number', Q(num), FONT]]
    amps = part['amps']
    for i, a in enumerate(amps, 1):
        try:
            nums = {k: str(a[k]) for k in ('plus', 'minus', 'out')}
        except (KeyError, TypeError):
            raise Bad(f'{ref}: each of amps needs plus, minus and out pin numbers')
        for num in nums.values():
            if num not in spec or num in used:
                raise Bad(f'{ref}: amps names pin {num} twice, or the part has no such pin')
            used.add(num)
        top = nums['minus'] if a.get('minus_on_top', True) else nums['plus']
        low = nums['plus'] if top == nums['minus'] else nums['minus']
        subs.append((['symbol', Q(f'{name}_{i}_1'),
                      ['polyline', ['pts', ['xy', -5.08, 5.08], ['xy', 5.08, 0], ['xy', -5.08, -5.08], ['xy', -5.08, 5.08]],
                       ['stroke', ['width', 0.254], ['type', 'default']], ['fill', ['type', 'background']]],
                      pin(top, -7.62, 2.54, 0, show='-' if top == nums['minus'] else '+'), pin(low, -7.62, -2.54, 0, show='+' if low == nums['plus'] else '-'),
                      pin(nums['out'], 7.62, 0, 180, show='~')]))
    rest = [n for n in spec if n not in used]
    ups = [n for n in rest if draw.is_power(str(part.get('pins', {}).get(n, '')), board) == 'supply']
    downs = [n for n in rest if n not in ups]
    if len(amps) == 1:
        for side, sign, ang in ((ups, 1, 270), (downs, -1, 90)):
            if len(side) > 3:
                raise Bad(f'{ref}: more than three pins above or below one amplifier: draw it as a box')
            for i, num in enumerate(side):
                x = -2.54 + GRID * i                             # the sloping edge is lower further right
                subs[0].append(pin(num, x, sign * 7.62, ang, 7.62 - (5.08 - x) / 2, show='~' if draw.is_power(str(part['pins'].get(num, '')), board) else None))
    elif rest:
        half = GRID * max(1, len(ups), len(downs))
        subs.append(['symbol', Q(f'{name}_{len(amps) + 1}_1'),
                     ['rectangle', ['start', -half, 3.81], ['end', half, -3.81], ['stroke', ['width', 0.254], ['type', 'default']], ['fill', ['type', 'background']]],
                     *(pin(n, GRID * (2 * i - (len(row) - 1)), sign * 6.35, ang) for row, sign, ang in ((ups, 1, 270), (downs, -1, 90)) for i, n in enumerate(row))])
    return ['symbol', Q(f'project:{name}'), ['pin_names', ['offset', 0.5]], ['in_bom', 'yes'], ['on_board', 'yes'],
            *(['property', Q(k), Q(v), ['at', 0, y, 0], FONT + (['hide'] if hide else [])] for k, v, y, hide in (
                ('Reference', re.match(r'[A-Za-z]+', ref)[0], 8, False), ('Value', part.get('value', name), -8, False),
                ('Footprint', part.get('footprint', ''), 0, True), ('Datasheet', '', 0, True))), *subs]


def units_of(sym):
    """{unit: [(number, name, type, x, y, angle)]}; pins of unit 0 belong to every unit."""
    out, name = {}, sym[1].partition(':')[2]
    for sub in kids(sym, 'symbol'):
        unit, style = map(int, sub[1][len(name) + 1:].rsplit('_', 1))
        if style > 1:
            continue
        rows = out.setdefault(unit, [])
        for p in kids(sub, 'pin'):
            at = kids(p, 'at')[0]
            rows.append((kids(p, 'number')[0][1], kids(p, 'name')[0][1], p[1], float(at[1]), float(at[2]),
                         int(float(at[3])) if len(at) > 3 else 0))
    common = out.pop(0, [])
    return {u: common + rows for u, rows in sorted(out.items())} or {1: common}


def extent(sym, unit):
    """Size of one unit of a symbol: its own graphics and pins, plus those common to all units."""
    xs, ys = [0.0], [0.0]

    def walk(n):
        for i in n:
            if isinstance(i, list) and i:
                if i[0] in ('start', 'end', 'mid', 'xy', 'center'):
                    xs.append(float(i[1]))
                    ys.append(float(i[2]))
                elif i[0] == 'property':
                    continue
                walk(i)
    for sub in kids(sym, 'symbol'):
        if int(sub[1].rsplit('_', 2)[1]) in (0, unit):
            walk(sub)
    for r in units_of(sym)[unit]:
        xs.append(r[3])
        ys.append(r[4])
    return min(xs), max(xs), min(ys), max(ys)


# ---------------------------------------------------------------- table

def load_table(path):
    try:
        t = tomllib.loads(Path(path).read_text(encoding='utf-8'))
    except FileNotFoundError:
        raise Bad(f'cannot read {path}')
    except tomllib.TOMLDecodeError as e:
        raise Bad(f'{path}: {e}')
    parts = t.get('parts')
    if not isinstance(parts, dict) or not parts:
        raise Bad(f'{path}: no [parts.<ref>] tables')
    for ref, p in parts.items():
        if not re.fullmatch(r'[A-Za-z]+\d+', ref):
            raise Bad(f'part {ref!r}: a reference is letters then a number, such as R12')
        if not isinstance(p.get('pins'), dict):
            raise Bad(f'{ref}: no pins = {{ number = "net" }} table')
        if bool(p.get('symbol')) == bool(p.get('names')):
            raise Bad(f'{ref}: give exactly one of symbol (library symbol) or names (pin names)')
        p['pins'] = {str(k): str(v).strip() for k, v in p['pins'].items()}
    return t


def table_nets(t):
    nets = {}
    for ref, p in t['parts'].items():
        for num, net in p['pins'].items():
            if net and not NC.match(net):
                nets.setdefault(net, []).append(f'{ref}.{num}')
    return nets


def drawing_hints(t):
    """What makes a sheet hard to read. Not faults: they do not change the exit code."""
    out = []
    for ref, p in t['parts'].items():
        kinds = ' '.join(str(v) for v in p.get('names', {}).values())
        if p.get('names') and 'amps' not in p and re.search(r'\bIN[A-D12]?\s?[-N]\b|\bIN[A-D12]?-', kinds) and re.search(r'\bOUT', kinds) and re.search(r'\bIN[A-D12]?\s?(\+|P\b)', kinds):
            out.append(f'{ref} looks like an amplifier or comparator drawn as a box: give amps = [{{ plus = , minus = , out = }}]')
    for name, refs in blocks_of(t).items():
        rows = draw.stacks_of(refs, t['parts']).values()
        if len(refs) - sum(len(g) - 1 for g in rows) > 25:     # a stack of equal parts reads as one
            out.append(f'block {name!r} has {len(refs)} parts: a figure reads well up to about 25, split it by function')
        if len(refs) > 5 and not t.get('blocks', {}).get(name, {}).get('path') and not any(len(t['parts'][r]['pins']) >= BIG for r in refs):
            out.append(f'block {name!r} has no main path: give path = [parts and nets, left to right] in [blocks."{name}"]')
        if not t.get('blocks', {}).get(name, {}).get('notes'):
            out.append(f'block {name!r} has no notes: say in [blocks."{name}"] how it works and what sets its values')
    long = [r for r, p in t['parts'].items() if len(p['pins']) == 2 and re.search(r'\b(X[5678][RST]|C0G|NP0|\d+(\.\d+)?\s?%)', str(p.get('value', '')))]
    if long:
        out.append(f'{draw.span(long)}: dielectric or tolerance in the value: move it to rating, unless the circuit depends on it')
    solo = [n for n in blocks_of(t) if not t.get('blocks', {}).get(n, {}).get('sheet')]
    if len(solo) > 6:
        out.append(f'{len(solo)} blocks have a page of their own: put neighbours on the signal path on one page with sheet = "<title>"')
    for name, group in pages_of(t).items():
        if len(group) > 3:
            out.append(f'sheet {name!r} has {len(group)} figures: up to three fit on a page')
    for name in t.get('blocks', {}):
        if not any(p.get('block', 'Circuit') == name for p in t['parts'].values()):
            out.append(f'[blocks."{name}"] has no parts')
    return out


def lint(t, lib):
    fails, unv, syms = [], [], {}
    for ref, p in t['parts'].items():
        try:
            syms[ref] = lib.get(p['symbol']) if p.get('symbol') else box_symbol(ref, p, t.get('board'))
        except Bad as e:
            fails.append(f'{ref}: {e}')
            continue
        have = {}
        for rows in units_of(syms[ref]).values():
            for num, name, typ, *_ in rows:
                have[num] = (name, typ)
        for num in sorted(set(have) - set(p['pins'])):
            fails.append(f'{ref} pin {num} ({have[num][0]}) is not in the table: give its net, or "NC"')
        for num in sorted(set(p['pins']) - set(have)):
            fails.append(f'{ref} pin {num} is in the table, but the symbol has no such pin')
        for num, net in p['pins'].items():
            if not net:
                fails.append(f'{ref} pin {num}: empty net: give its net, or "NC"')
            elif NC.match(net) and have.get(num, ('', ''))[1] == 'power_in':
                fails.append(f'{ref} pin {num} ({have[num][0]}) is a supply pin marked NC')
        if not p.get('value'):
            fails.append(f'{ref}: no value')
        gaps = [k for k in ('mpn', 'footprint') if not p.get(k)] if not p.get('no_part') else []
        if len(p['pins']) > 2 and not p.get('source'):
            gaps.append('source (where the pin table was read)')
        if gaps:
            unv.append(f'{ref}: no {", ".join(gaps)}')
    for name, refs in blocks_of(t).items():
        try:
            draw.follow(t.get('blocks', {}).get(name, {}).get('path', ()), refs, t['parts'], t.get('board', {}))
        except ValueError as e:
            fails.append(f'path of block {name!r}: {e}')
    nets = table_nets(t)
    for net, nodes in nets.items():
        if len(nodes) == 1:
            fails.append(f'net {net} has one pin ({nodes[0]}): a typo, or a pin that should be "NC"')
    folded = {}
    for net in nets:
        folded.setdefault(re.sub(r'[^a-z0-9+]', '', net.lower()), []).append(net)
    for same in folded.values():
        if len(same) > 1:
            fails.append(f'nets {" and ".join(same)} differ only in case or punctuation: one name each')
    for net in t.get('board', {}).get('driven', []):
        if net not in nets:
            fails.append(f'driven net {net} is on no pin')
    return fails, unv, syms


# ---------------------------------------------------------------- drawing

FONT = ['effects', ['font', ['size', 1.27, 1.27]]]
PAPERS = (('A4', 297.0, 210.0), ('A3', 420.0, 297.0), ('A2', 594.0, 420.0), ('A1', 841.0, 594.0))
SIZES = tuple(q for p in PAPERS for q in (p, (p[0], p[2], p[1], 'portrait')))
WIDEST = 260.0               # wider than this, a figure is hard to read on an A4 page
TITLE_BLOCK = (122.0, 48.0)  # width and height kept free at the bottom right for the title block, border included
MARGIN, GAP = 16.0, 12.0     # from the edge of the paper to a figure, and between two figures, mm
NOTE = 1.13                  # width of a letter of a note, mm
NOTE_WIDTHS = (110, 90, 72)  # letters in a line of notes: shorter lines only where the page needs it


HEAD = 6                     # height of a figure's title, in units


def font(size=1.27, *style):
    return ['effects', ['font', ['size', size, size], *style]]


def mm(v):
    return round(v * draw.U, 4)


def body_of(sym, unit):
    """The box of a symbol's own graphics, without its pins."""
    xs, ys = [], []

    def walk(n):
        for i in n:
            if isinstance(i, list) and i and i[0] not in ('pin', 'property', 'text', 'effects'):
                if i[0] == 'circle':
                    c, r = kids(i, 'center')[0], float(kids(i, 'radius')[0][1])
                    xs.extend((float(c[1]) - r, float(c[1]) + r))
                    ys.extend((float(c[2]) - r, float(c[2]) + r))
                elif i[0] in ('start', 'end', 'mid', 'xy'):
                    xs.append(float(i[1]))
                    ys.append(float(i[2]))
                walk(i)
    for sub in kids(sym, 'symbol'):
        if int(sub[1].rsplit('_', 2)[1]) in (0, unit) and int(sub[1].rsplit('_', 1)[1]) < 2:
            walk(sub)
    return (min(xs), max(xs), min(ys), max(ys)) if xs else (-1.27, 1.27, -1.27, 1.27)


def power_symbol(net, kind):
    """A supply or ground symbol whose name is the net."""
    line = [['stroke', ['width', 0.2], ['type', 'default']], ['fill', ['type', 'none']]]

    def poly(*pts):
        return ['polyline', ['pts', *(['xy', x, y] for x, y in pts)], *line]
    name = ('GND_' if kind == 'ground' else 'PWR_') + re.sub(r'[^A-Za-z0-9_.+-]', '_', net)
    if kind == 'ground':
        art = [poly((0, 0), (0, -1.27)), poly((-1.27, -1.27), (1.27, -1.27)), poly((-0.76, -1.78), (0.76, -1.78)), poly((-0.25, -2.29), (0.25, -2.29))]
        at = -3.6
    else:
        art, at = [poly((0, 0), (0, 1.78)), poly((-1.27, 1.78), (1.27, 1.78))], 3.0
    return ['symbol', Q(f'project:{name}'), ['power'], ['pin_numbers', 'hide'], ['pin_names', ['offset', 0], 'hide'], ['in_bom', 'yes'], ['on_board', 'yes'],
            ['property', Q('Reference'), Q('#PWR'), ['at', 0, 0, 0], FONT + ['hide']],
            ['property', Q('Value'), Q(net), ['at', 0, at, 0], FONT],
            ['property', Q('Footprint'), Q(''), ['at', 0, 0, 0], FONT + ['hide']], ['property', Q('Datasheet'), Q(''), ['at', 0, 0, 0], FONT + ['hide']],
            ['symbol', Q(f'{name}_0_1'), *art],
            ['symbol', Q(f'{name}_1_1'), ['pin', 'power_in', 'line', ['at', 0, 0, 90 if kind == 'supply' else 270], ['length', 0],
                                          ['name', Q(net), FONT], ['number', Q('1'), FONT]]]], at


def blocks_of(t):
    """{block: [refs]}, in the order of [blocks], then of the parts."""
    out = {name: [] for name in t.get('blocks', {})}
    for ref, p in t['parts'].items():
        out.setdefault(p.get('block', 'Circuit'), []).append(ref)
    return {k: v for k, v in out.items() if v}


def pages_of(t):
    """{sheet title: [blocks]}: blocks with the same `sheet` stand on one page; any other block has its own."""
    out = {}
    for name in blocks_of(t):
        out.setdefault(str(t.get('blocks', {}).get(name, {}).get('sheet') or name), []).append(name)
    return out


def figures_of(t):
    """{block: letter}, in the order of the pages: A to Z, then AA."""
    names = [b for group in pages_of(t).values() for b in group]
    return {b: ('' if i < 26 else chr(64 + i // 26)) + chr(65 + i % 26) for i, b in enumerate(names)}


def sources(t, refs, syms):
    """source(net): the part that drives a net, if one does. And the pins of each net, and the types of the pins."""
    pins = {n: [x.split('.') for x in v] for n, v in table_nets(t).items()}
    types = {ref: {r[0]: r[2] for rows in units_of(syms[ref]).values() for r in rows} for ref in refs}
    board = t.get('board', {})

    def source(net):
        nodes = pins.get(net, [])
        for r, p in nodes:
            if types[r].get(p) in ('output', 'power_out'):
                return r
        if draw.is_power(net, board):
            for kind in ('L', 'F', 'FB', *(['J'] if net in board.get('driven', []) else [])):     # any other connector takes the supply
                found = [r for r in dict.fromkeys(r for r, _ in nodes) if re.fullmatch(kind + r'\d+', r)]
                if found and (kind != 'J' or len(found) == 1):                  # of several connectors, nobody can tell which one feeds it
                    return found[0]
        return None
    return source, pins, types


def goes_to(t, blocks, syms):
    """where(block, net): where a net of this figure comes from or goes to, in words. A part and its figure, not every pin."""
    fig, board = figures_of(t), t.get('board', {})
    home = {ref: b for b, refs in blocks.items() for ref in refs}
    source, pins, _ = sources(t, home, syms)

    def rank(ref):
        return (ref.startswith('TP'), not re.match(r'(U|Q|J|P|K|SW)\d', ref), -len(t['parts'][ref]['pins']), draw.span([ref]))

    def where(block, net):
        far = sorted({r for r, _ in pins.get(net, []) if home[r] != block}, key=rank)
        if not far:
            return ''
        src = source(net)
        if src in far:
            return f'from {src}, fig. {fig[home[src]]}'
        letters = sorted({fig[home[r]] for r in far if not r.startswith('TP')} or {fig[home[r]] for r in far}, key=lambda x: (len(x), x))
        if len(letters) == 1 and not draw.is_power(net, board):
            busy = [r for r in far if not rank(r)[1] and not rank(r)[0]] or far
            return f'to {", ".join(busy[:2])}, fig. {letters[0]}'
        return 'to fig. ' + ', '.join(letters)
    return where


def wrap(text, width):
    out, line = [], ''
    for word in str(text).split():
        if line and len(line) + 1 + len(word) > width:
            out.append(line)
            line = '  ' + word
        else:
            line = (line + ' ' + word) if line else word
    return out + [line] if line else out


def note_lines(fig, notes, chars):
    b = fig['box']
    return [ln for n in notes for ln in wrap(n, max(chars, int((b[2] - b[0]) * draw.U / NOTE)))]


def size_of(fig, notes, title, chars):
    """Width and height of a figure with its title and notes, mm."""
    b, lines = fig['box'], note_lines(fig, notes, chars)
    wide = max([mm(math.ceil(b[2]) - math.floor(b[0])), 1.8 * len(title)] + [NOTE * len(ln) for ln in lines])
    return wide, mm(HEAD + math.ceil(b[3]) - math.floor(b[1])) + 5 + 2.4 * len(lines)


def columns(sizes, w, h):
    """[(room, corners)] for figures on a page of w x h mm, read down, then across, clear of the title block: every way that fits.
    The space that is left is shared out; room is the smallest share, mm."""
    n, out = len(sizes), []
    for cols in range(1, min(n, 4) + 1):
        for cut in itertools.combinations(range(1, n), cols - 1):
            groups = [range(a, b) for a, b in zip((0, *cut), (*cut, n))]
            wide = [max(sizes[i][0] for i in g) for g in groups]
            spare = w - 2 * MARGIN - sum(wide) - GAP * (cols - 1)
            for step in (spare / (cols + 1), 0) if spare >= 0 else ():         # evenly, or as far left as it goes, away from the title block
                spots, xs = [], [MARGIN + step * (k + 1) + sum(wide[:k]) + GAP * k for k in range(cols)]
                floors = [h - (TITLE_BLOCK[1] if x + cw > w - TITLE_BLOCK[0] else MARGIN) for x, cw in zip(xs, wide)]
                shares = [(f - MARGIN - sum(sizes[i][1] for i in g) - GAP * (len(g) - 1)) / (len(g) + 1) for f, g in zip(floors, groups)]
                room = [spare / (cols + 1), *shares]
                for g, x, share in zip(groups, xs, shares):
                    y = MARGIN + min(24, *shares)             # the columns start at one height
                    for i in g:
                        spots.append((x, y))
                        y += sizes[i][1] + GAP + min(18, share)
                if min(room) >= 0:
                    out.append((min(room), spots))
                    break
    return out


def page_for(options):
    """The smallest paper that holds the figures, and there the layout with the most even space; from 10 mm on, long lines of notes and
    few columns are worth more. options: {letters in a line: sizes}."""
    for p in SIZES:
        found = [(min(10, round(room, 1)), chars, spots) for chars, sizes in options.items() for room, spots in columns(sizes, p[1], p[2])]
        if found:
            _, chars, spots = max(found, key=lambda f: f[0])
            return p, chars, spots
    chars, sizes = next(iter(options.items()))                # one column on paper made for it
    w, h = max(841.0, max(q[0] for q in sizes) + 2 * MARGIN), max(594.0, sum(q[1] + GAP for q in sizes) + MARGIN + TITLE_BLOCK[1])
    return ('User', w, h), chars, columns(sizes, w, h)[0][1]


def sheet_items(fig, t, syms, name, path, tag, notes, title, chars, left=0, top=0, flags=()):
    """KiCad items of one drawn block. path: this sheet in the hierarchy. chars: letters in a line of notes.
    left, top: the corner of the figure on the page, in units. flags: nets whose supply flag stands here. Returns items and used symbols."""
    parts, libs, items = t['parts'], {}, []
    b = fig['box']
    ox, oy = left - math.floor(b[0]), top + HEAD - math.floor(b[1])

    def at(x, y):
        return mm(x + ox), mm(y + oy)
    count = 0
    for s in fig['symbols']:
        ref, part, sym = s['ref'], parts[s['ref']], syms[s['ref']]
        libs[sym[1]] = sym
        x, y = at(s['x'], s['y'])
        inst = ['symbol', ['lib_id', sym[1]], ['at', x, y, s['rot']], *([['mirror', 'y']] if s['mirror'] else []), ['unit', s['unit']], ['in_bom', 'yes'],
                ['on_board', 'yes'], ['dnp', 'yes' if part.get('dnp') else 'no'], ['uuid', uid(name, ref, s['unit'])]]
        flat = s['rot'] in (90, 270)
        x0, y0, x1, _ = s['text']
        lines = s['lines']
        keys = ['Reference', *(['Value'] if part.get('value') else []), 'Package', 'Pins']
        many = fig.get('stacks', {}).get(s.get('under', ref))
        if many:                                              # a stack: its own fields stay hidden, and one text speaks for all
            inst.append(['property', Q('Reference'), Q(ref), ['at', x, y, 0], FONT + ['hide']])
            if part.get('value'):
                inst.append(['property', Q('Value'), Q(str(part['value'])), ['at', x, y, 0], FONT + ['hide']])
            keys = ['Stack', *(['Stack value'] if part.get('value') else []), 'Package']
        for i, (k, v) in enumerate(zip(keys, lines)):
            fx, fy = at((x0 + x1) / 2 if s['just'] == 'centre' else x0, y0 + draw.LINE * (i + .5))
            just = []
            if s['just'] != 'centre':
                just = [['justify', 'right' if s['mirror'] != (s['rot'] in (90, 180)) else 'left']]
            text = ref if k == 'Reference' else v
            inst.append(['property', Q(k), Q(text), ['at', fx, fy, 90 if flat else 0], \
                        ['effects', ['font', ['size', *([1.0] * 2 if k in ('Package', 'Pins') else [1.27] * 2)], *(['bold'] if k in ('Reference', 'Stack') else []),
                                     *([['color', 0, 100, 100, 1]] if k.startswith('Stack') else [])]] + just])
        if not part.get('value'):
            inst.append(['property', Q('Value'), Q(''), ['at', x, y, 0], FONT + ['hide']])
        for k, v in (('Footprint', part.get('footprint', '')), ('Datasheet', part.get('datasheet', '')),
                     ('MPN', str(part.get('mpn', ''))), ('Rating', str(part.get('rating', ''))), ('Pin source', part.get('source', ''))):
            if v or k in ('Footprint', 'Datasheet'):
                inst.append(['property', Q(k), Q(v), ['at', x, y, 0], FONT + ['hide']])
        for num, *_ in units_of(sym)[s['unit']]:
            inst.append(['pin', Q(num), ['uuid', uid(name, ref, s['unit'], num)]])
        inst.append(['instances', ['project', Q(name), ['path', Q(path), ['reference', Q(ref)], ['unit', s['unit']]]]])
        items.append(inst)
    for x, y, kind, net in dict.fromkeys(fig['power']):
        sym, dy = power_symbol(net, kind)
        libs[sym[1]] = sym
        px, py = at(x, y)
        count += 1
        ref = f'#PWR{tag:02d}{count:02d}'
        items.append(['symbol', ['lib_id', sym[1]], ['at', px, py, 0], ['unit', 1], ['in_bom', 'yes'], ['on_board', 'yes'], ['dnp', 'no'],
                      ['uuid', uid(name, tag, ref)], ['property', Q('Reference'), Q(ref), ['at', px, py, 0], FONT + ['hide']],
                      ['property', Q('Value'), Q(net), ['at', px, round(py - dy, 4), 0], FONT], ['property', Q('Footprint'), Q(''), ['at', px, py, 0], FONT + ['hide']],
                      ['property', Q('Datasheet'), Q(''), ['at', px, py, 0], FONT + ['hide']], ['pin', Q('1'), ['uuid', uid(name, tag, ref, 1)]],
                      ['instances', ['project', Q(name), ['path', Q(path), ['reference', Q(ref)], ['unit', 1]]]]])
    for i, (p, q) in enumerate(dict.fromkeys(fig['wires'])):
        items.append(['wire', ['pts', ['xy', *at(*p)], ['xy', *at(*q)]], ['stroke', ['width', 0], ['type', 'default']], ['uuid', uid(name, tag, 'wire', i)]])
    for i, p in enumerate(dict.fromkeys(fig['dots'])):
        items.append(['junction', ['at', *at(*p)], ['diameter', 0], ['color', 0, 0, 0, 0], ['uuid', uid(name, tag, 'dot', i)]])
    for i, p in enumerate(dict.fromkeys(fig['nc'])):
        items.append(['no_connect', ['at', *at(*p)], ['uuid', uid(name, tag, 'nc', i)]])

    def text(words, x, y, size=1.27, just='left', *style):
        items.append(['text', Q(words), ['at', x, y, 0], font(size, *style) + [['justify', just]], ['uuid', uid(name, tag, 'text', words, x, y)]])

    def glabel(net, x, y, side, shape):
        items.append(['global_label', Q(net), ['shape', shape], ['at', x, y, side], FONT + [['justify', 'right' if side in (180, 270) else 'left']],
                      ['uuid', uid(name, tag, 'label', net, x, y)]])
    leaving = {g['net'] for g in fig['tags']}
    for g in fig['tags']:
        x, y = at(g['x'], g['y'])
        right = g['side'] == 'right'
        glabel(g['net'], x, y, 0 if right else 180, 'output' if g['out'] else 'input')
        far = draw.tag_width(g['net']) * draw.U
        if g['note']:
            text(g['note'], round(x + (far if right else -far), 2), y, 1.0, 'left' if right else 'right')
    for net, x, y, d, why in fig['names']:
        px, py = at(x, y)
        if why == 'tag' or why == 'join' and (net in leaving or draw.is_power(net, t.get('board', {}))):
            glabel(net, px, py, d, 'passive')
        else:
            items.append(['label', Q(net), ['at', px, py, d], ['effects', ['font', ['size', 0.9, 0.9], ['color', 110, 110, 110, 1]]] + [['justify', 'right' if d in (180, 270) else 'left', 'bottom']],
                          ['uuid', uid(name, tag, 'name', net, px, py)]])
    for x, y, words in fig['captions']:
        px, py = at(x, y)
        text(words, px, py, 1.0)
    flag = flag_symbol()
    for i, net in enumerate(flags):
        px, py = at(*fig['rails'][net])
        libs[flag[1]] = flag
        items.append(flag_item(flag, px, py, f'#FLG{tag:02d}{i + 1:02d}', name, path, True))
    text(title, mm(left), round(mm(top) + 1.5, 2), 2.0, 'left', 'bold')
    y = mm(b[3] + oy) + 5
    for ln in note_lines(fig, notes, chars):
        text(ln, mm(left), round(y, 2), 1.27)
        y += 2.4
    return items, libs


def flag_item(flag, x, y, ref, name, path, quiet=False):
    return ['symbol', ['lib_id', flag[1]], ['at', x, y, 0], ['unit', 1], ['in_bom', 'yes'], ['on_board', 'yes'], ['dnp', 'no'], ['uuid', uid(name, ref)],
            ['property', Q('Reference'), Q(ref), ['at', x, y, 0], FONT + ['hide']],
            ['property', Q('Value'), Q('PWR_FLAG'), ['at', x, round(y - 3.81, 4), 0], font(1.0) + (['hide'] if quiet else [])],
            ['pin', Q('1'), ['uuid', uid(name, ref, 1)]],
            ['instances', ['project', Q(name), ['path', Q(path), ['reference', Q(ref)], ['unit', 1]]]]]


def draw_all(jobs):
    """One process per block where the machine allows it: a big board takes a minute instead of several."""
    if len(jobs) > 2 and (os.cpu_count() or 1) > 1:
        try:
            with ProcessPoolExecutor() as pool:
                return [f.result() for f in [pool.submit(draw.draw, *j) for j in jobs]]
        except (OSError, BrokenProcessPool):
            pass
    return [draw.draw(*j) for j in jobs]


def slug(title):
    return re.sub(r'[^a-z0-9]+', '-', title.lower()).strip('-') or 'sheet'


def prepare(t, syms, blocks, where, flags):
    """The symbols as they are drawn: boxes turned to the main path, big parts with the used pins only. And the options of each figure."""
    board, info, syms, jobs = t.get('board', {}), t.get('blocks', {}), dict(syms), []
    nets, order = table_nets(t), {b: i for i, b in enumerate(figures_of(t))}
    home = {ref: b for b, refs in blocks.items() for ref in refs}
    for title, refs in blocks.items():
        meta, parts = info.get(title, {}), {r: dict(t['parts'][r]) for r in refs}
        steps, links = draw.follow(meta.get('path', ()), refs, parts, board)
        for i, (kind, ref, _) in enumerate(steps):
            if kind == 'part':
                parts[ref]['_in'], parts[ref]['_out'] = links[i - 1:i] if i else [], links[i:i + 1]
        here = {n for n, v in nets.items() if len({x.split('.')[0] for x in v} & set(refs)) > 1}
        far = {n: min((order[home[x.split('.')[0]]] for x in v if home[x.split('.')[0]] != title), default=0) for n, v in nets.items()}
        far = {n: k for n, k in far.items() if any(home[x.split('.')[0]] != title for x in nets[n])}
        for ref, p in parts.items():
            if big := big_box(ref, p, syms[ref], here, far, board):
                syms[ref] = big[0]
                p['_big'] = True
                if big[1]:
                    p['_lines'] = [*draw.label_text(ref, p), f'{big[1]} open pins not drawn']
            elif p.get('names') and 'amps' not in p and (p.get('_in') or p.get('_out')):
                syms[ref] = box_symbol(ref, p, board)
        jobs.append((refs, parts, {r: syms[r] for r in refs}, shown_units, body_of, board, {n: where(title, n) for n in nets},
                     int(meta.get('tries', 5)), int(meta.get('seed', 1)), tuple(meta.get('path', ())), bool(meta.get('stack', True)), tuple(flags)))
    return syms, jobs


def links_of(t, syms, pages):
    """What runs between the sheets: {(sheet, sheet): {'supply': nets, 'signal': nets, 'open': nets}}, from the first to the second; open:
    neither side is known to drive it. And {sheet: supplies it takes from another sheet}. Grounds are left out."""
    board, order = t.get('board', {}), list(pages)
    page = {b: s for s, group in pages.items() for b in group}
    home = {ref: page[b] for b, refs in blocks_of(t).items() for ref in refs}
    source, pins, types = sources(t, home, syms)
    links, takes = {}, {}
    for net, nodes in pins.items():
        kind = draw.is_power(net, board)
        here = sorted({home[r] for r, _ in nodes}, key=order.index)
        if kind == 'ground' or len(here) < 2 or NC.match(net):
            continue
        src = source(net)
        first = home[src] if src else None
        if not first:                                         # a net that only one sheet reads comes from the other ones
            reads = [s for s in here if any(home[r] == s and types[r].get(p) == 'input' for r, p in nodes)]
            first = next(s for s in here if s not in reads) if len(reads) == len(here) - 1 else None
        if kind:
            for s in here:
                if s != first:
                    takes.setdefault(s, []).append(net)
        if first:
            for s in here:
                if s != first:
                    links.setdefault((first, s), {}).setdefault('supply' if kind else 'signal', []).append(net)
        elif not kind:
            hub = max(here, key=lambda s: sum(home[r] == s and re.match(r'U\d', r) is not None for r, _ in nodes))
            for s in here:
                if s != hub:
                    links.setdefault((hub, s), {}).setdefault('open', []).append(net)
    return links, takes


def front_plan(pages, links):
    """The middle sheet of the block diagram, and the sheets at its left and right, top down. The middle one shares the most signals."""
    names = list(pages)
    weight = {s: sum(len(n) for k, v in links.items() if s in k for w, n in v.items() if w != 'supply') for s in names}
    hub = max(names, key=lambda s: weight[s])
    rest = [s for s in names if s != hub]
    if len(rest) < 2:
        return hub, rest, []
    pairs = {frozenset(k) for k in links if hub not in k and any(w != 'supply' for w in links[k])}
    flow = {s: sum(len(n) for n in links.get((s, hub), {}).values()) - sum(len(n) for w, n in links.get((hub, s), {}).items() if w != 'open') for s in rest}

    def apart(col):
        return sum(p <= set(col) and abs(col.index(min(p)) - col.index(max(p))) > 1 for p in pairs)
    best = None
    masks = range(2 ** len(rest)) if len(rest) <= 9 else [sum(1 << i for i in range(0, len(rest), 2))]
    for m in masks:
        left, right = [s for i, s in enumerate(rest) if m >> i & 1], [s for i, s in enumerate(rest) if not m >> i & 1]
        cost = 4 * abs(len(left) - len(right)) + sum(flow[s] < 0 for s in left) + sum(flow[s] > 0 for s in right) + 0.1 * bool(rest[0] in right)
        cost += 3 * sum(len(p & set(left)) == 1 for p in pairs)
        if best is None or cost < best[0]:
            best = cost, left, right
    cols = [min(itertools.permutations(c), key=apart) if len(c) <= 6 else c for c in best[1:]]
    return hub, list(cols[0]), list(cols[1])


BOX, HUB, BLUE, RED = 62.0, 50.0, (0, 0, 132, 1), (150, 0, 0, 1)      # widths of the boxes of the first page, mm; colours of its arrows


def front_page(t, name, pages, letters, links, takes):
    """The first page as a block diagram: a box per sheet, and what runs between them. Returns items, {sheet: (x, y, w, h)}, paper and the
    height from which the page is free at the left."""
    info, items = t.get('blocks', {}), []
    number = {s: i + 2 for i, s in enumerate(pages)}
    hub, left, right = front_plan(pages, links)
    beside = {frozenset(p) for col in (left, right) for p in zip(col, col[1:])}

    def text(words, x, y, size=1.2, just='left', *style):
        items.append(['text', Q(words), ['at', round(x, 2), round(y, 2), 0], font(size, *style) + [['justify', just]], ['uuid', uid(name, 'root', words, x, y)]])

    def line(points, colour, solid=False):
        items.append(['polyline', ['pts', *(['xy', round(a, 2), round(b, 2)] for a, b in points)], ['stroke', ['width', 0.25], ['type', 'solid'], ['color', *colour]],
                      ['fill', *([['type', 'color'], ['color', *colour]] if solid else [['type', 'none']])], ['uuid', uid(name, 'root', 'line', *points[0], *points[-1], solid)]])

    def arrow(x0, y0, x1, y1, kind):
        colour = RED if kind == 'supply' else BLUE
        line([(x0, y0), (x1, y1)], colour)
        if kind != 'open':
            d = math.hypot(x1 - x0, y1 - y0)
            ux, uy = (x1 - x0) / d, (y1 - y0) / d
            a, b = (x1 - 2.4 * ux - uy, y1 - 2.4 * uy + ux), (x1 - 2.4 * ux + uy, y1 - 2.4 * uy - ux)
            line([(x1, y1), a, b, (x1, y1)], colour, True)

    def between(a, b):
        """[(from, to, kind, nets)] of two sheets."""
        return [(p, q, kind, nets) for p, q in ((a, b), (b, a)) for kind, nets in links.get((p, q), {}).items()]

    def words_of(s):
        """[(line, bold)] in the box of a sheet."""
        group, wide = pages[s], int((HUB if s == hub else BOX) / 1.12) - 2
        out = [f'Sheet {number[s]}']
        for b in group:
            out += wrap(f'Figure {letters[b]}: {b}', wide)
        if len(group) == 1 and info.get(group[0], {}).get('purpose'):
            out += wrap(info[group[0]]['purpose'], wide)[:3]
        if s != hub and takes.get(s):
            out += wrap('Supplies: ' + ', '.join(takes[s]), wide)
        for o in pages:                                       # what no arrow shows
            if hub not in (s, o) and o != s and frozenset((s, o)) not in beside:
                for p, q, kind, nets in between(s, o):
                    if kind != 'supply' and p == s:
                        out += wrap(f'{", ".join(nets)} {"to" if kind == "signal" else "shared with"} sheet {number[o]}', wide)
        return out
    words = {s: words_of(s) for s in pages}
    paper = 0
    while True:
        p = PAPERS[paper]
        lane = (p[1] - 26 - (2 if right else 1) * BOX - HUB) / (2 if right else 1) if left else 0
        lane = min(lane, 110)
        chars = max(16, int((lane - 6) / 1.05))
        runs = {s: [(*r, wrap(', '.join(r[3]), chars)) for r in between(s, hub)] for s in left + right}
        need = {s: max(3.0 * len(words[s]) + 3, sum(2.2 * len(r[4]) + 3 for r in runs[s]) + 3, 15) for s in pages if s != hub}
        steps = {(a, b): [(*r, wrap(', '.join(r[3]), 40)) for r in between(a, b) if r[2] != 'supply'] for col in (left, right) for a, b in zip(col, col[1:])}
        gaps = {k: 9 + sum(2.2 * len(r[4]) + 1 for r in v) for k, v in steps.items()}
        tall = [sum(need[s] for s in col) + sum(gaps[k] for k in zip(col, col[1:])) for col in (left, right)]
        top, room = 42.0, [p[2] - 42 - 20, p[2] - 42 - TITLE_BLOCK[1] - 2]
        if all(a <= b for a, b in zip(tall, room)) or paper == len(PAPERS) - 1:
            break
        paper += 1
    boxes, low = {}, max(*tall, 3.0 * len(words[hub]) + 3, 20, min(95, 45 * max(len(left), len(right))))
    x_hub = 13 + (BOX + lane if left else 0)
    for col, high, x in ((left, tall[0], 13), (right, tall[1], x_hub + HUB + lane)):
        y, more = top, min(32, (min(low, room[1]) - high) / max(1, len(col) - 1)) if high < low else 0
        for i, s in enumerate(col):
            boxes[s] = x, y, BOX, need[s]
            for (p_, q_, kind, nets, lines), k in zip(runs[s], range(len(runs[s]))):
                yy = y + 1.5 + sum(2.2 * len(r[4]) + 3 for r in runs[s][:k]) + 2.2 * len(lines) + 1.5
                near, far = (x + BOX, x_hub) if x < x_hub else (x, x_hub + HUB)
                arrow(*((near, yy, far, yy) if p_ == s else (far, yy, near, yy)), kind)
                for j, ln in enumerate(lines):
                    text(ln, min(near, far) + 3, yy - 1.3 - 2.2 * (len(lines) - 1 - j), 1.1)
            y += need[s]
            if i + 1 < len(col):
                gap = gaps[s, col[i + 1]] + more
                for k, (p_, q_, kind, nets, lines) in enumerate(steps[s, col[i + 1]]):
                    xx = x + BOX - 6 - 5 * k
                    arrow(*((xx, y, xx, y + gap) if p_ == s else (xx, y + gap, xx, y)), kind)
                    for j, ln in enumerate(lines):
                        text(ln, x + BOX - 3 - 5 * len(steps[s, col[i + 1]]), y + 2.5 + 2.2 * (j + sum(len(r[4]) for r in steps[s, col[i + 1]][:k])) + k, 1.1, 'right')
                y += gap
    foot = max([b[1] + b[3] for b in boxes.values()] + [top + 3.0 * len(words[hub]) + 3, top + 20])
    boxes[hub] = x_hub, top, HUB, foot - top
    for s, (x, y, _, _) in boxes.items():
        for k, ln in enumerate(words[s]):
            text(ln, x + 2, y + 3.2 + 3 * k, 1.2)
    if len(pages) > 1:
        text('An arrow comes from the part that drives the net (red: a supply). A line without an arrow: the pin types do not tell.', 13, 33, 1.0)
    return items, boxes, PAPERS[paper], max(boxes[s][1] + boxes[s][3] for s in [hub, *left])


def build(t, syms, name):
    """{file name: s-expression}: a first page with a block diagram of the sheets, then the sheets with their figures. And what to tell the person."""
    board, info = t.get('board', {}), t.get('blocks', {})
    root, blocks, letters, pages = uid(name, 'root'), blocks_of(t), figures_of(t), pages_of(t)
    where = goes_to(t, blocks, syms)
    files, own, said = {}, {}, []
    front, boxes, size, y = front_page(t, name, pages, letters, *links_of(t, syms, pages))

    def head(ident, paper, title):
        return ['kicad_sch', ['version', 20230121], ['generator', 'supercircuits'], ['uuid', ident],
                ['paper', Q(paper[0]), *(paper[1:] if paper[0] == 'User' else paper[3:])],
                ['title_block', ['title', Q(title)], *([['date', Q(str(board['date']))]] if board.get('date') else []), ['rev', Q(str(board.get('rev', '')))],
                 ['company', Q(board.get('title', name))], ['comment', 1, Q('Drawn by sch_tool.py from the connection table')]]]
    typed = {}
    for ref, p in t['parts'].items():
        for rows in units_of(syms[ref]).values():
            for num, _, typ, *_ in rows:
                typed.setdefault(p['pins'].get(num), set()).add(typ)
    quiet = [n for n in table_nets(t) if draw.is_power(n, board) and not typed.get(n, set()) & {'power_in', 'power_out'}]
    flags = list(dict.fromkeys([*board.get('driven', []), *quiet]))
    syms, jobs = prepare(t, syms, blocks, where, flags)
    figs = dict(zip(blocks, draw_all(jobs)))
    for i, (sheet_title, group) in enumerate(pages.items()):
        file, sheet = f'{name}-{slug(sheet_title)}.kicad_sch', uid(name, 'sheet', sheet_title)
        if file in files:
            raise Bad(f'sheets {sheet_title!r} and another one give the same file name {file}: rename one')
        items, libs = [], {}
        words = {b: [str(n) for n in info.get(b, {}).get('notes', [])] for b in group}
        heads = {b: f'Figure {letters[b]}: {b}' for b in group}
        paper, chars, spots = page_for({c: [size_of(figs[b], words[b], heads[b], c) for b in group] for c in NOTE_WIDTHS})
        for title, (left, top) in zip(group, spots):
            fig = figs[title]
            mine = [n for n in flags if n in fig['rails']]
            flags = [n for n in flags if n not in mine]
            got, used = sheet_items(fig, t, syms, name, f'/{root}/{sheet}', list(blocks).index(title) + 2, words[title], heads[title], chars,
                                    int(left / draw.U), int(top / draw.U), mine)
            items += got
            libs.update(used)
            said.append((title, len(blocks[title]), fig['by_name'], letters[title], sheet_title, mm(fig['box'][2] - fig['box'][0])))
        own.update({k: v for k, v in libs.items() if k.startswith('project:')})
        files[file] = [*head(uid(name, 'file', sheet_title), paper, sheet_title), ['lib_symbols', *libs.values()], *items]
        x, top, w, h = boxes[sheet_title]
        front.append(['sheet', ['at', round(x, 2), round(top, 2)], ['size', round(w, 2), round(h, 2)], ['stroke', ['width', 0.2], ['type', 'solid']], ['fill', ['color', 0, 0, 0, 0.0]], ['uuid', sheet],
                      ['property', Q('Sheetname'), Q(sheet_title), ['at', round(x, 2), round(top - 0.8, 2), 0], font(1.5, 'bold') + [['justify', 'left', 'bottom']]],
                      ['property', Q('Sheetfile'), Q(file), ['at', round(x, 2), round(top + h + 0.6, 2), 0], font(1.0) + [['justify', 'left', 'top'], 'hide']],
                      ['instances', ['project', Q(name), ['path', Q('/' + root), ['page', Q(str(i + 2))]]]]])
    y += 16
    flag = flag_symbol()
    if any(k == flag[1] for f in files.values() for s in kids(f, 'lib_symbols') for k in [z[1] for z in kids(s, 'symbol')]):
        own[flag[1]] = flag
    if flags:
        own[flag[1]] = flag
        front.append(['text', Q('Supply flags: tell the rule check that these nets are fed from a connector, or feed no supply pin'), ['at', 13, round(y - 7, 2), 0],
                      font(1.2) + [['justify', 'left']], ['uuid', uid(name, 'root', 'flags')]])
    x = snap(17)
    y = snap(y)
    for i, net in enumerate(flags):
        ref, w = f'#FLG{i + 1:02d}', snap(text_len(net) + 6)
        if x + w > size[1] - TITLE_BLOCK[0]:
            x, y = snap(17), y + snap(10)
        front.append(flag_item(flag, x, y, ref, name, '/' + root))
        front.append(['global_label', Q(net), ['shape', 'passive'], ['at', x, y, 0], FONT + [['justify', 'left']], ['uuid', uid(name, ref, 'label')]])
        x = round(x + w, 4)
    front.append(['text', Q(board.get('title', name)), ['at', 13, 25, 0], font(3.5, 'bold') + [['justify', 'left']], ['uuid', uid(name, 'root', 'title')]])
    size = next((p for p in PAPERS if p[1] >= size[1] and y + 14 <= p[2]), PAPERS[-1])
    files[f'{name}.kicad_sch'] = [*head(root, size, 'Sheets'),
                                  ['lib_symbols', *([flag] if flags else [])], *front, ['sheet_instances', ['path', Q('/'), ['page', Q('1')]]]]
    return files, own, said


def snap(v):
    return round(-(-v // GRID) * GRID, 4)


def text_len(s):
    return len(s) * 1.1 + 3.5


def flag_symbol():
    font = ['effects', ['font', ['size', 1.27, 1.27]]]
    return ['symbol', Q('project:PWR_FLAG'), ['power'], ['pin_numbers', 'hide'], ['pin_names', ['offset', 0], 'hide'],
            ['in_bom', 'yes'], ['on_board', 'yes'],
            ['property', Q('Reference'), Q('#FLG'), ['at', 0, 1.905, 0], font + ['hide']],
            ['property', Q('Value'), Q('PWR_FLAG'), ['at', 0, 3.81, 0], font],
            ['symbol', Q('PWR_FLAG_0_0'), ['pin', 'power_out', 'line', ['at', 0, 0, 90], ['length', 0],
                                          ['name', Q('pwr'), font], ['number', Q('1'), font]]],
            ['symbol', Q('PWR_FLAG_0_1'), ['polyline', ['pts', ['xy', 0, 0], ['xy', 0, 1.27], ['xy', -1.016, 1.905],
             ['xy', 0, 2.54], ['xy', 1.016, 1.905], ['xy', 0, 1.27]], ['stroke', ['width', 0], ['type', 'default']], ['fill', ['type', 'none']]]]]


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def made_by_us(made):
    """{file name: hash} of what this tool wrote last time."""
    if not made.exists():
        return {}
    rows = [ln.split() for ln in made.read_text().splitlines() if ln.strip()]
    first = made.name[:-len('.made')]
    return {(r[1] if len(r) > 1 and r[1].endswith('.kicad_sch') else first): r[0] for r in rows}


def write_schematic(t, syms, out, force):
    """The .made file holds the hash of every sheet written, so a sheet a person has edited is never lost."""
    made = out.with_name(out.name + '.made')
    before = made_by_us(made)
    files, own, said = build(t, syms, out.stem)
    texts = {f: dump(x) + '\n' for f, x in files.items()}
    for f in sorted(set(before) | set(texts)):
        p = out.with_name(f)
        if p.exists() and not force and before.get(f) != digest(p.read_text(encoding='utf-8')):
            raise Bad(f'{p} was not made by this tool, or was edited since: draw the change in KiCad and use '
                      '"check", write to another file, or pass --force to lose the edits')
    out.parent.mkdir(parents=True, exist_ok=True)
    for f in set(before) - set(texts):                       # a block that is gone
        out.with_name(f).unlink(missing_ok=True)
    if own:
        flat = [['symbol', Q(s[1].partition(':')[2]), *s[2:]] for s in own.values()]
        (out.parent / 'project.kicad_sym').write_text(dump(['kicad_symbol_lib', ['version', 20220914], ['generator', 'supercircuits'], *flat]) + '\n',
                                                      encoding='utf-8')
        table = out.parent / 'sym-lib-table'
        if not table.exists():
            table.write_text('(sym_lib_table\n  (version 7)\n  (lib (name "project")(type "KiCad")'
                             '(uri "${KIPRJMOD}/project.kicad_sym")(options "")(descr "Symbols made from pin tables"))\n)\n')
    pro = out.with_suffix('.kicad_pro')
    if not pro.exists():
        pro.write_text('{\n  "meta": { "filename": "%s", "version": 1 }\n}\n' % pro.name)
    for f, text in texts.items():
        out.with_name(f).write_text(text, encoding='utf-8')
    made.write_text(''.join(f'{digest(x)}  {f}  {MARK}\n' for f, x in texts.items()))
    return said


# ---------------------------------------------------------------- compare

def compare(t, net_path):
    try:
        comps, nets, _ = kn.load(net_path)
    except (OSError, ValueError, IndexError) as e:
        raise Bad(f'cannot read netlist {net_path}: {e}')
    drawn = {}
    for net, nodes in nets.items():
        for node in nodes:
            if not node.startswith('#'):
                drawn[node] = net
    fails = []
    want = {}
    for ref, p in t['parts'].items():
        for num, net in p['pins'].items():
            want[f'{ref}.{num}'] = None if NC.match(net) else net
    refs = set(comps)
    for ref in sorted(set(t['parts']) - refs):
        fails.append(f'{ref} is in the table but not in the schematic')
    for ref in sorted(r for r in refs - set(t['parts']) if not r.startswith('#')):
        fails.append(f'{ref} is in the schematic but not in the table')
    # Compare as groups of pins, so a net named differently is still the same connection.
    groups = {}
    for pin, net in drawn.items():
        groups.setdefault(net, set()).add(pin)
    for net, nodes in table_nets(t).items():
        nodes = {n for n in nodes if n.split('.')[0] in refs}
        seen = {drawn.get(n) for n in nodes}
        if len(seen) > 1 or None in seen:
            split = '; '.join(f'{s or "nothing"}: {", ".join(sorted(n for n in nodes if drawn.get(n) == s))}' for s in sorted(seen, key=str))
            fails.append(f'net {net} is not one connection in the schematic ({split})')
        for s in seen - {None}:
            extra = {n for n in groups[s] if want.get(n) != net and n.split('.')[0] in t['parts']}
            if extra:
                others = ', '.join(sorted(f'{n} (table: {want.get(n) or "NC"})' for n in extra))
                fails.append(f'net {net} also reaches {others}')
    for pin, net in want.items():
        if net is None and pin in drawn and len(groups[drawn[pin]]) > 1:
            fails.append(f'{pin} is NC in the table but connected to {drawn[pin]} in the schematic')
    for ref, p in t['parts'].items():
        if ref in refs:
            got = comps[ref]
            for key, have in (('value', got.get('value')), ('mpn', got.get('mpn')), ('footprint', got.get('footprint'))):
                if p.get(key) and str(p[key]) != str(have or ''):
                    fails.append(f'{ref} {key}: table {p[key]!r}, schematic {have or "missing"!r}')
    return list(dict.fromkeys(fails)), len(want)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('cmd', choices=['lint', 'build', 'check'])
    ap.add_argument('table')
    ap.add_argument('netlist', nargs='?')
    ap.add_argument('-o', '--out')
    ap.add_argument('--symbols', help='folder of KiCad .kicad_sym libraries')
    ap.add_argument('--force', action='store_true')
    a = ap.parse_args(argv)
    try:
        t = load_table(a.table)
        if a.cmd == 'check':
            if not a.netlist:
                raise Bad('check needs the netlist exported from the schematic')
            fails, n = compare(t, a.netlist)
            for f in fails:
                print(f'FAIL  {f}')
            print(f'sch_tool check: {len(fails)} FAIL, {n} pins of {len(t["parts"])} parts compared')
            return 1 if fails else 0
        fails, unv, syms = lint(t, Library(a.symbols))
        for f in fails:
            print(f'FAIL        {f}')
        for u in unv:
            print(f'UNVERIFIED  {u}')
        for h in drawing_hints(t):
            print(f'DRAWING     {h}')
        print(f'sch_tool lint: {len(fails)} FAIL, {len(unv)} UNVERIFIED, {len(t["parts"])} parts, {len(table_nets(t))} nets')
        if a.cmd == 'build':
            if fails:
                print('not drawn: fix the table first')
                return 1
            if not a.out:
                raise Bad('build needs -o <file.kicad_sch>')
            for title, n, loose, letter, page, wide in write_schematic(t, syms, Path(a.out), a.force):
                print(f'figure {letter}  {title}: {n} parts' + (f' (sheet {page})' if page != title else '') + (f'; joined by name, not by a wire: {", ".join(loose)}' if loose else ''))
                if wide > WIDEST:
                    print(f'DRAWING     figure {letter} is {wide:.0f} mm wide, and its text gets too small on a page: end the path at a net, and go on from there in a new block')
            print(f'drawn: {a.out}. Look at every sheet, export the netlist and run "check"; ERC needs KiCad 8 or newer.')
            return 0
        return 1 if fails else (3 if unv else 0)
    except Bad as e:
        print(f'sch_tool: {e}', file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
