"""pcb_tool.py - turn a reviewed netlist and a layout table into a KiCad board, and prove what the board holds.

The table (design/board.toml) holds every layout decision before anything is drawn. Millimetres, from the board's
top left corner, x right, y down; rot turns counter-clockwise, as in KiCad:

    [board]
    file = "hw/relay-node.kicad_pcb"
    netlist = "hw/relay-node.net"          # exported from the reviewed schematic
    connections = "design/connections.toml"    # optional: lets a region name a block instead of its parts
    title = "Relay node"
    rev = "A"
    date = "2026-12"
    outline = [60, 45]                     # width, height; or a list of corner points
    layers = 2                             # copper_oz = 1, thickness = 1.6 unless given
    stack = [0.21, 1.07, 0.21]             # insulation between the copper layers, top to bottom: [[loop]] needs it above 2 layers
    open = ["In2.Cu"]                      # inner layers with a zone where the autorouter may still draw tracks; it stays out of the others
    holes = [ { at = [4, 4], footprint = "MountingHole:MountingHole_3.2mm_M3", clear = 7 } ]   # clear: copper-free diameter

    [fab]                                  # the fab's limits for the ordered service, and where you read them
    source = "https://... read 2026-12-24"
    assumed = ["ring"]                     # limits that no source gives: reported until the fab confirms them
    track = 0.15
    gap = 0.15
    via = 0.6
    drill = 0.3
    ring = 0.13
    edge = 0.3                             # copper to board edge
    hole_to_hole = 0.5
    silk_line = 0.15
    silk_height = 1.0
    silk_gap = 0.15                        # silkscreen to bare copper

    [classes.Default]                      # what the router uses for every other net
    track = 0.25
    gap = 0.2
    via = 0.8
    drill = 0.4
    [classes.Contacts]
    nets = ["COM", "NO"]
    track = 1.5
    gap = 0.5
    amps = 1.0                             # checked against IPC-2221 at [layout] track_rise_c

    [place]                                # fixed parts. One of: at (footprint origin), centre, or edge + along
    J1 = { edge = "left", along = 22, rot = 270 }     # at the edge, its silkscreen just inside; inset = 0 puts
                                                      # the body flush, -1 lets it stick out
    K1 = { centre = [38, 22], rot = 90 }              # side = "bottom" for the other side
    [[region]]                             # the tool places these parts inside the box for short connections
    name = "Supply"
    box = [12, 3, 30, 20]                  # left, top, right, bottom
    block = "Supply"                       # or parts = ["U1", "C1"]; gap = 1.0 is the space between parts
    [[near]]                               # a layout constraint, checked on the finished board, pad centre to pad centre
    part = "C2"
    pin = "U1.2"
    max_mm = 4
    why = "LC-2 output capacitor at the regulator"
    [[apart]]
    parts = ["L1", "U3"]
    min_mm = 10
    why = "LC-5"

    [[route]]                              # copper you decide yourself; the autorouter leaves it alone
    net = "COM"
    path = ["K1.1", [40, 12], "via", "J2.2"]          # pins, points, "via" to change side; width = 1.5, layer = "F.Cu"
    [[zone]]
    net = "GND"
    layers = ["F.Cu", "B.Cu"]              # whole board unless box or points; solid = true, priority = 1, stitch = 8
                                           # a zone with box or points on an outer layer gets tracks under it from pad to pad, so
                                           # that the autorouter knows what it joins; links = false leaves them out. A net with an
                                           # inner plane gets vias to that plane instead, unless links = true
    [[keepout]]
    box = [32, 0, 60, 45]                  # what stays out: tracks = true, zones = true, vias = the same as tracks, and layers.
                                           # a via crosses every layer, so vias = true on one layer keeps vias out of all of them.
                                           # stitching vias stay out of every keepout, whatever it says
    [[loop]]                               # a loop that switches fast: its inductance from the copper, by "loop" and "check"
    name = "Pulse loop"
    parts = ["C30", "C31", "R20", { ref = "Q2", nets = ["VIN", "SW"] }]    # everything the current passes; parallel parts all named
    gap = "Q1"                             # the part that opens the loop; its own inductance is not in the result
    max_nh = 1.5
    extra_nh = 0.2                         # what the copper does not show: the packages, a load on wires. Say where it is from in why
    why = "LC-1"                           # also: box, layers, height = 0.55 (of the current in the parts), step = 0.5

    [[spacing]]                            # distances that one gap per class cannot say; "check" measures them
    name = "Contacts to logic"
    between = [["COM", "NO"], "rest"]      # two groups of nets, * allowed; "rest" is every other net
    mm = 6.4
    source = "IEC 62368-1 table 14, read 2026-12-24"       # "assumed: ..." is reported until somebody confirms it
    [[spacing]]
    name = "1 kV area"
    volts = { HVOUT = 1100, "DIV*" = 1000 }  # highest working voltage of each net; every other net counts as 0 V
    base = 0.6                             # mm needed = base + per_kv x the difference in kV, from a difference of 60 V
    per_kv = 3.4                           #   (from = 60)
    over = 200                             # copper directly over or under on the next layer: report above this difference
    edge = 5                               # these nets to the board edge
    source = "..."

    [labels]                               # the function of each connector pin, printed beside it
    J1 = { 1 = "+12V", 2 = "GND" }         # side = "right" to choose where
    [silk]
    legend = ["RELAY NODE", "REV A  2026-12", "S/N ________"]     # legend_at = [x, y]; this is the default text
    text = [ { text = "24V 1A MAX", at = [46, 12], height = 1.2 } ]
    skip = { R7 = "under the display" }    # part or connector without its text, and why

    python3 pcb_tool.py sizes design/board.toml [--pins] part sizes by region; with --pins each pin's net and place
                                                         on the board, or from the part's origin if not placed yet
    python3 pcb_tool.py lint  design/board.toml
    python3 pcb_tool.py place design/board.toml [--redo all|REGION]    writes design/placement.toml
    python3 pcb_tool.py build design/board.toml          draws the board: parts, your copper, zones, silkscreen, rules;
                                                         FAIL where your copper is too close to another net's pad
    python3 pcb_tool.py route design/board.toml          autoroutes what is left, stitches and fills the zones
    python3 pcb_tool.py loop  design/board.toml          inductance of each [[loop]] from the board as it is, routed or not
    python3 pcb_tool.py check design/board.toml          rule check, schematic match, constraints, silkscreen

Net names are those of the connection table; the sheet that KiCad puts in front (/Supply/FB) can be left out.
build and route overwrite only a board this tool made and nobody has edited since; --force overrides. check does
not care who drew the board. It cannot see whether a placement is wise, a connector faces the right way or a
footprint matches the part: that needs the datasheets, a picture and a reviewer.

Needs KiCad 8 or newer: its kicad-cli and its Python (module pcbnew) are looked for in the usual places, or set
KICAD_CLI and KICAD_PYTHON. route needs Freerouting 2 and its Java: set FREEROUTING_JAR.
Exit codes: 0 pass, 1 any FAIL, 2 bad input or missing program, 3 only UNVERIFIED.
Python 3.11+, standard library only; [[loop]] also needs numpy.
"""
import argparse
import fnmatch
import hashlib
import json
import math
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import hwcalc  # noqa: E402
import kicad_netlist as kn  # noqa: E402
import pcb_copper  # noqa: E402

MAC = '/Applications/KiCad/KiCad.app/Contents/'
WIN = [f'C:/Program Files/KiCad/{v}/' for v in ('10.0', '9.0', '8.0')]
PYTHONS = [sys.executable, '/usr/bin/python3', MAC + 'Frameworks/Python.framework/Versions/Current/bin/python3',
           *(w + 'bin/python.exe' for w in WIN)]
CLIS = [MAC + 'MacOS/kicad-cli', *(w + 'bin/kicad-cli.exe' for w in WIN)]
FOOTPRINT_DIRS = ['/usr/share/kicad/footprints', '/usr/local/share/kicad/footprints', MAC + 'SharedSupport/footprints',
                  *(w + 'share/kicad/footprints' for w in WIN)]
JAR = '/opt/freerouting/freerouting.jar'
FAB_KEYS = ('track', 'gap', 'via', 'drill', 'ring', 'edge', 'hole_to_hole', 'silk_line', 'silk_height', 'silk_gap')
LAYOUT = {'track_rise_c': 10, 'neck_mm': 2.0, 'silk_height_mm': 1.0, 'silk_line_mm': 0.15, 'silk_gap_mm': 0.15,
          'silk_edge_mm': 0.25, 'ref_max_mm': 3.0, 'label_max_mm': 10.0, 'label_pins_max': 8,
          'thermal_spokes': 1,
          'connectors': ['J', 'P', 'CN', 'TB'], 'polarised': ['U', 'Q', 'D', 'K', 'J', 'P', 'CN', 'LED', 'T']}
SILK_RULES = ('silk_overlap', 'silk_over_copper', 'silk_edge_clearance', 'text_height', 'text_thickness')
MARK = 'made by pcb_tool.py'


class Bad(Exception):
    pass


# ---------------------------------------------------------------- KiCad

def run_kicad(job, folder):
    """Run one job of pcb_kicad.py in KiCad's Python."""
    found = [os.environ['KICAD_PYTHON']] if os.environ.get('KICAD_PYTHON') else [c for c in PYTHONS if c and Path(c).exists()]
    last = 'no Python with the module pcbnew found'
    folder.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.pcb_tool-', dir=folder) as tmp:
        ask, answer = (Path(os.path.relpath(tmp)) / n for n in ('job.json', 'answer.json'))
        for exe in found:
            for j in ({'job': 'version'}, job):
                answer.unlink(missing_ok=True)
                ask.write_text(json.dumps(j), encoding='utf-8')
                r = subprocess.run([exe, str(HERE / 'pcb_kicad.py'), str(ask), str(answer)], capture_output=True, text=True)
                if not answer.exists():
                    if j['job'] == 'version' and "No module named 'pcbnew'" in r.stderr:
                        break
                    raise Bad(f"KiCad's Python failed on '{j['job']}':\n{r.stderr.strip()[-1500:]}")
                got = json.loads(answer.read_text(encoding='utf-8'))
                if j['job'] == 'version':
                    if int(re.match(r'\D*(\d+)', got['version'])[1]) < 8:
                        last = f"{exe} has KiCad {got['version']}, and this tool needs 8 or newer"
                        break
            else:
                return got
    raise Bad(f'{last}. Install KiCad, or set KICAD_PYTHON to the Python that comes with it')


def kicad_cli(*args):
    exe = os.environ.get('KICAD_CLI') or shutil.which('kicad-cli') or next((c for c in CLIS if Path(c).exists()), None)
    if not exe:
        raise Bad('kicad-cli not found: install KiCad 8 or newer, or set KICAD_CLI')
    return subprocess.run([exe, *args], capture_output=True, text=True)


def footprint_dirs(t):
    own = t['board'].get('footprints')
    env = [v for k, v in os.environ.items() if re.fullmatch(r'KICAD\d*_FOOTPRINT_DIR', k)]
    return ([own] if own else []) + env + FOOTPRINT_DIRS


# ---------------------------------------------------------------- reading

def policy():
    """The [layout] numbers of the team's policy; a policy without that section gets the defaults, and lint says so."""
    p = dict(LAYOUT, defaults=Path('design/policy.toml').exists())
    for f in (Path('design/policy.toml'), HERE.parent / 'templates' / 'policy.toml'):
        if f.exists():
            own = tomllib.loads(f.read_text(encoding='utf-8')).get('layout', {})
            p.update(own, defaults=p['defaults'] and not own)
            break
    return p


def need(d, keys, where):
    for k in keys:
        if k not in d:
            raise Bad(f'{where}: {k} is missing')


def load_table(path):
    try:
        t = tomllib.loads(Path(path).read_text(encoding='utf-8'))
    except (OSError, tomllib.TOMLDecodeError) as e:
        raise Bad(f'{path}: {e}') from None
    known = {'board', 'fab', 'classes', 'place', 'region', 'near', 'apart', 'route', 'zone', 'keepout', 'spacing', 'loop', 'labels', 'silk'}
    if set(t) - known:
        raise Bad(f'{path}: unknown section {sorted(set(t) - known)}. Known: {sorted(known)}')
    need(t, ['board', 'fab', 'classes'], path)
    need(t['board'], ['file', 'netlist', 'title', 'rev', 'date', 'outline', 'layers'], '[board]')
    need(t['fab'], ['source', *FAB_KEYS], '[fab]')
    if 'Default' not in t['classes']:
        raise Bad('[classes.Default] is missing')
    for n, c in t['classes'].items():
        need(c, ['track', 'gap'], f'[classes.{n}]')
        c.setdefault('via', t['classes']['Default'].get('via', t['fab']['via']))
        c.setdefault('drill', t['classes']['Default'].get('drill', t['fab']['drill']))
    for k in ('region', 'near', 'apart', 'route', 'zone', 'keepout', 'spacing', 'loop'):
        t.setdefault(k, [])
    for k in ('place', 'labels', 'silk'):
        t.setdefault(k, {})
    for i, r in enumerate(t['region'], 1):
        need(r, ['name', 'box'], f'[[region]] {i}')
    for i, r in enumerate(t['spacing'], 1):
        need(r, ['name', 'source', *(['between', 'mm'] if 'between' in r else ['volts', 'base', 'per_kv'])], f'[[spacing]] {i}')
    for k, keys in (('near', ['part', 'pin', 'max_mm']), ('apart', ['parts', 'min_mm']), ('route', ['net', 'path']), ('zone', ['net', 'layers']), ('loop', ['name', 'parts', 'gap'])):
        for i, r in enumerate(t[k], 1):
            need(r, keys, f'[[{k}]] {i}')
    o = t['board']['outline']
    t['outline'] = [[0, 0], [o[0], 0], [o[0], o[1]], [0, o[1]]] if len(o) == 2 and not isinstance(o[0], list) else o
    t['path'] = Path(path)
    t['policy'] = policy()
    for mine, fabs in (('silk_height_mm', 'silk_height'), ('silk_line_mm', 'silk_line'), ('silk_gap_mm', 'silk_gap')):
        t['policy'][mine] = max(t['policy'][mine], t['fab'][fabs])      # the stricter of the two
    connections = t['board'].get('connections')
    blocks = {}
    if connections:
        for ref, part in tomllib.loads(Path(connections).read_text(encoding='utf-8')).get('parts', {}).items():
            blocks.setdefault(part.get('block', ''), []).append(ref)
    for r in t['region']:
        if 'parts' not in r:
            if r.get('block') not in blocks:
                raise Bad(f"region {r['name']}: give parts, or a block of [board] connections. Blocks: {sorted(blocks)}")
            r['parts'] = [x for x in blocks[r['block']] if x not in t['place']]
    return t


def load_netlist(path):
    """Parts with what the board must carry over, and the net of every pin."""
    try:
        tree = kn.parse_sexpr(Path(path).read_text(encoding='utf-8'))
    except (OSError, ValueError) as e:
        raise Bad(f'{path}: {e}') from None
    parts = {}
    for c in kn.children(kn.child(tree, 'components') or ['components'], 'comp'):
        sheet = kn.child(c, 'sheetpath') or ['sheetpath']
        props = {kn.scalar(q, 'name'): kn.scalar(q, 'value') for q in kn.children(c, 'property')}
        fields = {kn.scalar(f, 'name'): next((x for x in f[1:] if isinstance(x, str)), '')
                  for f in kn.children(kn.child(c, 'fields') or ['fields'], 'field')}
        stamp = kn.scalar(c, 'tstamps').split()
        parts[kn.scalar(c, 'ref')] = {
            'value': kn.scalar(c, 'value'), 'footprint': kn.scalar(c, 'footprint'), 'pads': {},
            'path': kn.scalar(sheet, 'tstamps', '/') + (stamp[0] if stamp else ''),
            'sheetname': kn.scalar(sheet, 'names', '/'), 'sheetfile': props.get('Sheetfile', ''), 'dnp': 'dnp' in props,
            'in_bom': 'exclude_from_bom' not in props,
            'fields': {k: v for k, v in fields.items() if k not in ('Footprint', 'Datasheet', 'Description', 'Reference', 'Value')}}
    nets = {}
    for n in kn.children(kn.child(tree, 'nets') or ['nets'], 'net'):
        name = kn.scalar(n, 'name')
        nets[name] = [(kn.scalar(d, 'ref'), kn.scalar(d, 'pin')) for d in kn.children(n, 'node')]
        for ref, pin in nets[name]:
            if ref in parts:
                parts[ref]['pads'][pin] = name
    return parts, nets


# ---------------------------------------------------------------- geometry

def turn(x, y, rot):
    a = math.radians(rot)
    return x * math.cos(a) + y * math.sin(a), -x * math.sin(a) + y * math.cos(a)


def turn_box(b, rot, mirror=False):
    pts = [turn(x, y, rot) for x in (b[0], b[2]) for y in (b[1], b[3])]
    xs = [-q[0] if mirror else q[0] for q in pts]
    ys = [q[1] for q in pts]
    return (min(xs), min(ys), max(xs), max(ys))


def shift(b, x, y):
    return (b[0] + x, b[1] + y, b[2] + x, b[3] + y)


def grow(b, d):
    return (b[0] - d, b[1] - d, b[2] + d, b[3] + d)


def hits(a, b):
    return a[0] < b[2] - 1e-6 and b[0] < a[2] - 1e-6 and a[1] < b[3] - 1e-6 and b[1] < a[3] - 1e-6


def outline_box(pts):
    return (min(q[0] for q in pts), min(q[1] for q in pts), max(q[0] for q in pts), max(q[1] for q in pts))


def inset(pts, d):
    """A polygon moved inwards by d."""
    area = sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(pts, pts[1:] + pts[:1]))
    s = 1 if area > 0 else -1
    lines = []
    for a, b in zip(pts, pts[1:] + pts[:1]):
        dx, dy = b[0] - a[0], b[1] - a[1]
        n = math.hypot(dx, dy)
        lines.append(((a[0] - s * dy / n * d, a[1] + s * dx / n * d), (dx, dy)))
    out = []
    for (p, u), (q, v) in zip(lines[-1:] + lines[:-1], lines):
        k = u[0] * v[1] - u[1] * v[0]
        if abs(k) < 1e-9:
            out.append([q[0], q[1]])
            continue
        f = ((q[0] - p[0]) * v[1] - (q[1] - p[1]) * v[0]) / k
        out.append([round(p[0] + f * u[0], 4), round(p[1] + f * u[1], 4)])
    return out


def inside(q, pts):
    r = False
    for a, b in zip(pts, pts[1:] + pts[:1]):
        if (a[1] > q[1]) != (b[1] > q[1]) and q[0] < (b[0] - a[0]) * (q[1] - a[1]) / (b[1] - a[1]) + a[0]:
            r = not r
    return r


def corners(b):
    return [(b[0], b[1]), (b[2], b[1]), (b[2], b[3]), (b[0], b[3])]


def yard(g):
    """Courtyard, or what there is instead."""
    if g['yard']:
        return g['yard']
    all_ = [d['box'] for d in g['pads']] + g['silk'] + ([g['body']] if g['body'] else [])
    return grow((min(b[0] for b in all_), min(b[1] for b in all_), max(b[2] for b in all_), max(b[3] for b in all_)), 0.25)


def seen(s):
    """What a reader sees of a part: body and pads."""
    b = ([s['body']] if s['body'] else []) + [d['box'] for d in s['pads']]
    return (min(x[0] for x in b), min(x[1] for x in b), max(x[2] for x in b), max(x[3] for x in b))


def where(ref, spec, g, t):
    """Origin of a fixed part."""
    rot, back = spec.get('rot', 0), spec.get('side') == 'bottom'
    if 'at' in spec:
        x, y = spec['at']
    elif 'centre' in spec:
        b = turn_box(g['body'] or yard(g), rot, back)
        x, y = spec['centre'][0] - (b[0] + b[2]) / 2, spec['centre'][1] - (b[1] + b[3]) / 2
    elif 'edge' in spec and 'along' in spec:
        b, e, i = turn_box(g['body'] or yard(g), rot, back), outline_box(t['outline']), spec.get('inset')
        if i is None:       # as close as its silkscreen allows
            i = t['policy']['silk_edge_mm']
            around = [b] + [turn_box(x, rot, back) for x in g['silk']]
            b = (min(x[0] for x in around), min(x[1] for x in around), max(x[2] for x in around), max(x[3] for x in around))
        cx, cy = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
        x, y = {'left': (e[0] + i - b[0], spec['along'] - cy), 'right': (e[2] - i - b[2], spec['along'] - cy),
                'top': (spec['along'] - cx, e[1] + i - b[1]), 'bottom': (spec['along'] - cx, e[3] - i - b[3])}[spec['edge']]
    else:
        raise Bad(f'[place] {ref}: give at, centre, or edge and along')
    return {'at': [round(x, 3), round(y, 3)], 'rot': rot, 'side': spec.get('side', 'top')}


def put(g, pos):
    """A footprint's shapes where it is placed."""
    r, m, (x, y) = pos['rot'], pos['side'] == 'bottom', pos['at']
    def mv(b):
        return shift(turn_box(b, r, m), x, y)
    pads = []
    for d in g['pads']:
        b = mv(d['box'])
        q = turn(*d['at'], r)
        pads.append({**d, 'at': ((-q[0] if m else q[0]) + x, q[1] + y), 'box': b,
                     'top': d['bottom'] if m else d['top'], 'bottom': d['top'] if m else d['bottom']})
    return {'pads': pads, 'silk': [mv(b) for b in g['silk']], 'body': mv(g['body']) if g['body'] else None, 'yard': mv(yard(g)),
            'side': pos['side']}


def holes(t):
    out = {}
    for i, h in enumerate(t['board'].get('holes', []), 1):
        need(h, ['at', 'footprint'], f'hole {i}')
        out[f'H{i}'] = h
    return out


def plain(net):
    """KiCad puts the sheet before the name of a net that stays on one sheet: /Supply/FB is FB in the tables."""
    return net.rsplit('/', 1)[-1]


def use_board_names(t, nets):
    """Every net the table names, as the netlist spells it."""
    full = {}
    for n in nets:
        full.setdefault(plain(n), []).append(n)

    def name(n):
        hits_ = full.get(n, [])
        if n in nets or not hits_:
            return n
        if len(hits_) > 1:
            raise Bad(f'net {n} is on more than one sheet: write one of {hits_}')
        return hits_[0]
    for c in t['classes'].values():
        if 'nets' in c:
            c['nets'] = [name(n) for n in c['nets']]
    for k in ('route', 'zone'):
        for r in t[k]:
            r['net'] = name(r['net'])
    for r in t['loop']:
        for x in [*r['parts'], r['gap']]:
            if isinstance(x, dict) and 'nets' in x:
                x['nets'] = [name(n) for n in x['nets']]


# ---------------------------------------------------------------- lint

def pin(name, parts):
    ref, _, n = str(name).partition('.')
    if ref not in parts or n not in parts[ref]['pads']:
        raise Bad(f'{name}: no such pin in the netlist')
    return ref, n


def assumed(t):
    extra = set(t['fab'].get('assumed', [])) - set(FAB_KEYS)
    if extra:
        raise Bad(f'[fab] assumed: {sorted(extra)} are not limits')
    return [f"fab limit {k} = {t['fab'][k]} mm is assumed: confirm it with the fab" for k in t['fab'].get('assumed', [])]


def class_of(t, net):
    return next((n for n, c in t['classes'].items() if net in c.get('nets', [])), 'Default')


def width_needed(t, amps, internal=False):
    return hwcalc.ipc2221(amps, t['policy']['track_rise_c'], t['board'].get('copper_oz', 1), internal)['width_mm']


def inner_layers(t):
    return [f'In{i}.Cu' for i in range(1, t['board']['layers'] - 1)]


def loop_part(x):
    return (x, None) if isinstance(x, str) else (x['ref'], x['nets'])


def lint_loops(t, parts):
    out, stack = [], t['board'].get('stack')
    if stack and len(stack) != t['board']['layers'] - 1:
        out.append(f"[board] stack: {len(stack)} distances for {t['board']['layers']} copper layers, needs {t['board']['layers'] - 1}")
    if t['loop'] and not stack and t['board']['layers'] > 2:
        out.append('[[loop]] needs [board] stack: the insulation between the copper layers, from the fab')
    for r in t['loop']:
        for x in [*r['parts'], r['gap']]:
            if not isinstance(x, str) and set(x) != {'ref', 'nets'}:
                raise Bad(f"loop {r['name']}: {x} must be a part or {{ ref = \"Q1\", nets = [\"A\", \"B\"] }}")
            ref, nets = loop_part(x)
            on = set(parts[ref]['pads'].values()) if ref in parts else None
            if on is None:
                out.append(f"loop {r['name']}: {ref} is not in the netlist")
            elif len(nets or on) != 2 or set(nets or on) - on:
                out.append(f"loop {r['name']}: {ref} is on nets {sorted(plain(n) for n in on)}: say which two carry the loop, {{ ref = \"{ref}\", nets = [...] }}")
    return out


def loop_values(t, board):
    """(fails, unverified, held) of every [[loop]], from the copper on the board."""
    out = [], [], []
    copper = run_kicad({'job': 'copper', 'board': str(board)}, board.parent) if t['loop'] else None
    for r in t['loop']:
        parts, gap = [loop_part(x) for x in r['parts']], loop_part(r['gap'])
        try:
            nh, step, low, high = pcb_copper.inductance(copper, parts, gap, t['board'].get('stack') or [t['board'].get('thickness', 1.6)], r.get('height', 0.55),
                                             r.get('box'), r.get('layers'), r.get('step', 0.5))
        except pcb_copper.Bad as e:
            out[1].append(f"loop {r['name']}: not calculated: {e}")
            continue
        extra, top = r.get('extra_nh', 0), r.get('max_nh')
        say = f"loop {r['name']}: {nh + extra:.2f} nH" + (f' ({nh:.2f} copper and parts, {extra} given)' if extra else '') + f', on a {step} mm grid ({low:.2f} to {high:.2f})'
        if top is None:
            out[1].append(say + '; no max_nh to judge it by')
        elif nh + extra > top:
            out[0].append(f'{say}, limit {top}')
        elif high > 1.3 * low and high + extra > top:
            out[1].append(f'{say}, limit {top}: the grid changes the result, give a smaller box, fewer layers or a finer step')
        elif nh * 1.3 + extra > top:
            out[1].append(f'{say}, limit {top}: closer than the 30 % this calculation is good for')
        else:
            out[2].append(f'{say}, limit {top}')
    return out


def lint(t, parts, nets, geo):
    fails, unv, fab, pol = [], [], t['fab'], t['policy']
    if not re.search(r'https?://|datasheet|quote|capabilit|rev', str(fab['source']), re.I):
        unv.append('[fab] source: say where the limits were read, and when')
    unv += assumed(t)
    for n, c in t['classes'].items():
        for k in ('track', 'gap', 'via', 'drill'):
            if c[k] < fab[k]:
                fails.append(f'class {n}: {k} {c[k]} mm is below the fab limit {fab[k]} mm')
        if (c['via'] - c['drill']) / 2 < fab['ring'] - 1e-9:
            fails.append(f"class {n}: annular ring {(c['via'] - c['drill']) / 2:.3f} mm is below the fab limit {fab['ring']} mm")
        for net in c.get('nets', []):
            if net not in nets:
                fails.append(f'class {n}: net {net} is not in the netlist')
        if 'amps' in c:
            w = width_needed(t, c['amps'])
            carried = [x for x in c.get('nets', []) if any(z['net'] == x for z in t['zone'])]
            if c['track'] < w and len(carried) < len(c.get('nets', [])):
                fails.append(f"class {n}: {c['track']} mm for {c['amps']} A, IPC-2221 asks {w:.2f} mm for {pol['track_rise_c']} C rise")
    seen = {}
    for ref in t['place']:
        seen[ref] = '[place]'
    for r in t['region']:
        for ref in r['parts']:
            if ref in seen:
                fails.append(f"{ref} is placed twice: {seen[ref]} and region {r['name']}")
            seen[ref] = f"region {r['name']}"
        b = r['box']
        if len(b) != 4 or b[0] >= b[2] or b[1] >= b[3] or not all(inside(c, inset(t['outline'], -0.01)) for c in corners(b)):
            fails.append(f"region {r['name']}: box must be left, top, right, bottom inside the outline")
    for ref in seen:
        if ref not in parts:
            fails.append(f'{ref} is placed but is not in the netlist')
    for ref in parts:
        if ref not in seen:
            fails.append(f'{ref} is in the netlist but has no place')
        if not parts[ref]['footprint']:
            fails.append(f'{ref} has no footprint')
    for r in t['near']:
        pin(r['pin'], parts)
        if r['part'] not in parts:
            fails.append(f"near: {r['part']} is not in the netlist")
    for r in t['apart']:
        if set(r['parts']) - set(parts):
            fails.append(f"apart: {r['parts']} not all in the netlist")
    for r in t['near'] + t['apart']:
        if not r.get('why'):
            unv.append(f"constraint on {r.get('part') or r['parts']}: no why (which layout constraint or datasheet page)")
    for z in t['zone']:
        if z['net'] not in nets:
            fails.append(f"zone: net {z['net']} is not in the netlist")
    for r in t['route']:
        if r['net'] not in nets:
            fails.append(f"route: net {r['net']} is not in the netlist")
        for q in r['path']:
            if isinstance(q, str) and q != 'via' and parts.get(q.partition('.')[0], {'pads': {}})['pads'].get(q.partition('.')[2]) != r['net']:
                fails.append(f"route {r['net']}: pin {q} is not on that net")
    fails += lint_loops(t, parts)
    inner = inner_layers(t)
    if set(t['board'].get('open', [])) - set(inner):
        fails.append(f"[board] open: {t['board']['open']} are not all inner layers of this board: {inner}")
    for ref in t['labels']:
        if ref not in parts:
            fails.append(f'labels: {ref} is not in the netlist')
    for ref in sorted(parts, key=kn.ref_key):
        if is_connector(ref, pol) and ref not in t['labels'] and ref not in t['silk'].get('skip', {}):
            fails.append(f'{ref} is a connector with no [labels]: name its pins, or give the reason in [silk] skip')
    if geo is None:
        unv.append('footprints not opened, so sizes, pads and overlaps are unchecked')
        return fails, unv
    placed = {}
    for ref, p in parts.items():
        g = geo.get(p['footprint'])
        if p['footprint'] and not g:
            fails.append(f"{ref}: footprint {p['footprint']} not found in the KiCad libraries or [board] footprints")
            continue
        if not g:
            continue
        gone = set(p['pads']) - {d['n'] for d in g['pads']}
        if gone:
            fails.append(f"{ref}: the schematic uses pins {sorted(gone)} that {p['footprint']} does not have")
        if ref in t['place']:
            placed[ref] = put(g, where(ref, t['place'][ref], g, t))
    for ref, h in holes(t).items():
        if not geo.get(h['footprint']):
            fails.append(f"hole {ref}: footprint {h['footprint']} not found")
        else:
            placed[ref] = put(geo[h['footprint']], {'at': h['at'], 'rot': 0, 'side': 'top'})
    fails += overlaps(placed)
    for ref, s in placed.items():
        for d in s['pads']:
            if not all(inside(c, t['outline']) for c in corners(d['box'])):
                fails.append(f"{ref}: pad {d['n']} is outside the board")
                break
    for r in t['region']:
        areas = [yard(geo[parts[x]['footprint']]) for x in r['parts'] if x in parts and geo.get(parts[x]['footprint'])]
        need_ = sum((b[2] - b[0] + r.get('gap', 1.0)) * (b[3] - b[1] + r.get('gap', 1.0)) for b in areas)
        have = (r['box'][2] - r['box'][0]) * (r['box'][3] - r['box'][1])
        if need_ > 0.85 * have:
            fails.append(f"region {r['name']}: its parts need {need_:.0f} mm2 of {have:.0f} mm2; above 85 % nothing can be routed. Enlarge it")
    return fails, unv


def through(s):
    """Pads that reach the other side of the board, with room for the solder."""
    return [grow(d['box'], 0.25) for d in s['pads'] if d['top'] and d['bottom']]


def overlaps(placed):
    refs, out = list(placed), []
    for i, a in enumerate(refs):
        for b in refs[i + 1:]:
            if placed[a]['side'] == placed[b]['side']:
                if hits(placed[a]['yard'], placed[b]['yard']):
                    out.append(f'{a} and {b}: courtyards overlap')
            elif any(hits(q, seen(placed[y])) for x, y in ((a, b), (b, a)) for q in through(placed[x])):
                out.append(f'{a} and {b}: pins of one come through the board where the other sits')
    return out


def is_connector(ref, pol):
    return re.match(r'[A-Za-z]+', ref) and re.match(r'[A-Za-z]+', ref)[0] in pol['connectors']


# ---------------------------------------------------------------- placement of the free parts

def read_placement(t):
    f = t['path'].with_name('placement.toml')
    return tomllib.loads(f.read_text(encoding='utf-8')).get('place', {}) if f.exists() else {}


def positions(t, parts, geo, drawn):
    """Where every part goes: the table, then the placement file."""
    pos = {ref: where(ref, s, geo[parts[ref]['footprint']], t) for ref, s in t['place'].items()}
    for r in t['region']:
        for ref in r['parts']:
            if ref in drawn:
                pos[ref] = {'side': r.get('side', 'top'), **drawn[ref]}
    return pos


def anneal(t, parts, nets, geo, fixed, free, seed=1, reserved=()):
    """Place the free parts inside their regions: short nets, no overlaps, the near and apart rules held."""
    rnd = random.Random(seed)
    shapes, state, region = {}, {}, {}
    for r in t['region']:
        for ref in r['parts']:
            region[ref] = r
    everyone = {**fixed, **{ref: None for ref in free}}
    for ref in everyone:
        g = geo[parts[ref]['footprint']]
        back = (fixed[ref] if ref in fixed else region[ref]).get('side') == 'bottom'
        half = 0 if ref in fixed else region[ref].get('gap', 1.0) / 2
        rots = [fixed[ref]['rot']] if ref in fixed else (0, 90, 180, 270)
        shapes[ref] = {a: (grow(turn_box(yard(g), a, back), half),
                           {d['n']: ((-1 if back else 1) * turn(*d['at'], a)[0], turn(*d['at'], a)[1]) for d in g['pads']}) for a in rots}
    zoned = {z['net'] for z in t['zone']}
    wires = {n: [(r, q) for r, q in v if r in shapes and q in next(iter(shapes[r].values()))[1]] for n, v in nets.items()}
    wires = {n: v for n, v in wires.items() if n not in zoned and 1 < len(v) <= 24}
    of = {ref: [n for n, v in wires.items() if any(r == ref for r, _ in v)] for ref in free}
    walls = [grow((h['at'][0], h['at'][1], h['at'][0], h['at'][1]), h.get('clear', 6.5) / 2) for h in holes(t).values()] + [tuple(b) for b in reserved]
    side = {ref: (fixed[ref] if ref in fixed else region[ref]).get('side', 'top') for ref in everyone}
    pierce = {ref: {a: [turn_box(b, a, side[ref] == 'bottom') for b in through(geo[parts[ref]['footprint']])] for a in shapes[ref]} for ref in everyone}
    rules = {ref: [] for ref in everyone}
    for r in t['near']:
        ref, n = pin(r['pin'], parts)
        net = parts[ref]['pads'][n]
        mine = [q for q, m in parts[r['part']]['pads'].items() if m == net] or list(parts[r['part']]['pads'])
        rule = ('near', r['part'], mine, ref, n, r['max_mm'])
        rules[r['part']].append(rule); rules[ref].append(rule)
    for r in t['apart']:
        for i, a in enumerate(r['parts']):
            for b in r['parts'][i + 1:]:
                rule = ('apart', a, None, b, None, r['min_mm'])
                rules[a].append(rule); rules[b].append(rule)

    for ref, pos in fixed.items():
        state[ref] = (pos['at'][0], pos['at'][1], pos['rot'])

    def limits(ref, a):
        b, s = region[ref]['box'], shapes[ref][a][0]
        lo = (b[0] - s[0], b[1] - s[1]); hi = (b[2] - s[2], b[3] - s[3])
        return lo, (max(lo[0], hi[0]), max(lo[1], hi[1]))

    def rand_state(ref, near=None, reach=0):
        a = rnd.choice((0, 90, 180, 270)) if near is None or rnd.random() < 0.25 else near[2]
        lo, hi = limits(ref, a)
        if near is None:
            x, y = rnd.uniform(lo[0], hi[0]), rnd.uniform(lo[1], hi[1])
        else:
            x, y = near[0] + rnd.uniform(-reach, reach), near[1] + rnd.uniform(-reach, reach)
        x, y = (min(hi[0], max(lo[0], round(x * 4) / 4)), min(hi[1], max(lo[1], round(y * 4) / 4)))
        return (x, y, a)

    def cost(ref, hard):
        x, y, a = state[ref]
        s = shapes[ref][a][0]
        b = (s[0] + x, s[1] + y, s[2] + x, s[3] + y)
        c = 0.0
        for o, (ox, oy, oa) in state.items():
            if o == ref:
                continue
            if side[o] != side[ref]:
                yard_o = shapes[o][oa][0]
                for one, two in [(shift(m, ox, oy), b) for m in pierce[o][oa]] + [(shift(m, x, y), shift(yard_o, ox, oy)) for m in pierce[ref][a]]:
                    dx, dy = min(one[2], two[2]) - max(one[0], two[0]), min(one[3], two[3]) - max(one[1], two[1])
                    if dx > 0 and dy > 0:
                        c += hard * (dx * dy + min(dx, dy))
                continue
            q = shapes[o][oa][0]
            dx = min(b[2], q[2] + ox) - max(b[0], q[0] + ox)
            if dx > 0:
                dy = min(b[3], q[3] + oy) - max(b[1], q[1] + oy)
                if dy > 0:
                    c += hard * (dx * dy + min(dx, dy))
        for w in walls:
            dx, dy = min(b[2], w[2]) - max(b[0], w[0]), min(b[3], w[3]) - max(b[1], w[1])
            if dx > 0 and dy > 0:
                c += hard * (dx * dy + min(dx, dy))
        for n in of[ref]:
            xs, ys = [], []
            for r, q in wires[n]:
                if r in state:
                    px, py = shapes[r][state[r][2]][1][q]
                    xs.append(px + state[r][0]); ys.append(py + state[r][1])
            c += max(xs) - min(xs) + max(ys) - min(ys)
        for kind, p1, mine, p2, n, lim in rules[ref]:
            if p1 not in state or p2 not in state:
                continue
            (x1, y1, a1), (x2, y2, a2) = state[p1], state[p2]
            if kind == 'near':
                px, py = shapes[p2][a2][1][n]
                d = min(math.hypot(shapes[p1][a1][1][m][0] + x1 - px - x2, shapes[p1][a1][1][m][1] + y1 - py - y2) for m in mine)
                c += 0.5 * d + (20 + 2 * hard) * max(0, d - 0.9 * lim)
            else:
                c += (20 + 2 * hard) * max(0, 1.05 * lim - gap_between(shift(shapes[p1][a1][0], x1, y1), shift(shapes[p2][a2][0], x2, y2)))
        return c

    order = sorted(free, key=lambda r: -(shapes[r][0][0][2] - shapes[r][0][0][0]) * (shapes[r][0][0][3] - shapes[r][0][0][1]))
    for ref in order:
        best = None
        for _ in range(60):
            state[ref] = rand_state(ref)
            c = cost(ref, 5)
            if best is None or c < best[0]:
                best = (c, state[ref])
        state[ref] = best[1]
    steps = max(4000, 1500 * len(free))
    for i in range(steps):
        f = i / steps
        temp, reach, hard = 8 * (1 - f) ** 2 + 0.02, 1 + 14 * (1 - f) ** 1.5, 3 + 40 * f
        ref = rnd.choice(order)
        old = state[ref]
        mates = region[ref]['parts']
        if rnd.random() < 0.1 and len(mates) > 1:
            other = rnd.choice(mates)
            if other == ref or other not in of:
                continue
            was = state[other]
            before = cost(ref, hard) + cost(other, hard)
            lo, hi = limits(ref, old[2]); lo2, hi2 = limits(other, was[2])
            state[ref] = (min(hi[0], max(lo[0], was[0])), min(hi[1], max(lo[1], was[1])), old[2])
            state[other] = (min(hi2[0], max(lo2[0], old[0])), min(hi2[1], max(lo2[1], old[1])), was[2])
            d = cost(ref, hard) + cost(other, hard) - before
            if d > 0 and rnd.random() >= math.exp(-d / temp):
                state[ref], state[other] = old, was
            continue
        before = cost(ref, hard)
        state[ref] = rand_state(ref) if rnd.random() < 0.05 * (1 - f) else rand_state(ref, old, reach)
        d = cost(ref, hard) - before
        if d > 0 and rnd.random() >= math.exp(-d / temp):
            state[ref] = old
    return {ref: {'at': [round(state[ref][0], 3), round(state[ref][1], 3)], 'rot': state[ref][2]} for ref in free}


def gap_between(a, b):
    return math.hypot(max(0, a[0] - b[2], b[0] - a[2]), max(0, a[1] - b[3], b[1] - a[3]))


def constraints(t, parts, shapes):
    """The near and apart rules on placed parts: list of (ok, line)."""
    out = []
    for r in t['near']:
        ref, n = pin(r['pin'], parts)
        net = parts[ref]['pads'][n]
        if r['part'] not in shapes or ref not in shapes:
            continue
        mine = [d for d in shapes[r['part']]['pads'] if parts[r['part']]['pads'].get(d['n']) == net] or shapes[r['part']]['pads']
        there = [d for d in shapes[ref]['pads'] if d['n'] == n]
        d = min(math.dist(a['at'], b['at']) for a in mine for b in there)
        out.append((d <= r['max_mm'] + 1e-6, f"{r['part']} to {r['pin']}: {d:.1f} mm, limit {r['max_mm']} mm ({r.get('why', 'no reason given')})"))
    for r in t['apart']:
        for i, a in enumerate(r['parts']):
            for b in r['parts'][i + 1:]:
                if a in shapes and b in shapes:
                    d = gap_between(shapes[a]['yard'], shapes[b]['yard'])
                    out.append((d >= r['min_mm'] - 1e-6, f"{a} from {b}: {d:.1f} mm, at least {r['min_mm']} mm ({r.get('why', 'no reason given')})"))
    return out


def ratsnest(parts, nets, shapes, zoned):
    """Total half-perimeter of the nets, mm: a number to compare placements with."""
    total = 0
    for n, pins in nets.items():
        at = [d['at'] for r, q in pins if r in shapes for d in shapes[r]['pads'] if d['n'] == q]
        if n not in zoned and len(at) > 1:
            total += max(q[0] for q in at) - min(q[0] for q in at) + max(q[1] for q in at) - min(q[1] for q in at)
    return total


# ---------------------------------------------------------------- silkscreen

def text_box(text, at, height, line, rot=0):
    w, h = 0.95 * height * len(text) + line, 1.1 * height + line
    if rot in (90, 270):
        w, h = h, w
    return (at[0] - w / 2, at[1] - h / 2, at[0] + w / 2, at[1] + h / 2)


class Silk:
    """Finds free places for text: off the pads, the part bodies, other silkscreen and the edge."""

    def __init__(self, t, shapes):
        self.t, self.pol, self.shapes = t, t['policy'], shapes
        self.inner = inset(t['outline'], self.pol['silk_edge_mm'])
        self.taken = {'top': [], 'bottom': []}
        self.bodies = {'top': {}, 'bottom': {}}
        for ref, s in shapes.items():
            for d in s['pads']:
                for side in self.taken:
                    if d[side]:
                        self.taken[side].append(grow(d['box'], self.pol['silk_gap_mm'] + 0.05))
            self.taken[s['side']] += [grow(b, self.pol['silk_gap_mm'] + 0.02) for b in s['silk']]
            if s['body']:
                self.bodies[s['side']][ref] = s['body']
        for h in holes(t).values():
            for side in self.taken:
                self.taken[side].append(grow((*h['at'], *h['at']), h.get('clear', 6.5) / 2))

    def free(self, b, side, under=None):
        return all(inside(c, self.inner) for c in corners(b)) and not any(hits(b, x) for x in self.taken[side]) \
            and not any(hits(b, x) for ref, x in self.bodies[side].items() if ref != under)

    def add(self, text, at, side, height=None, line=None, rot=0):
        height = height or self.pol['silk_height_mm']
        line = line or max(self.pol['silk_line_mm'], round(height * 0.15, 3))
        self.taken[side].append(text_box(text, at, height, line, rot))
        return {'text': text, 'at': [round(at[0], 3), round(at[1], 3)], 'side': side, 'height': height, 'line': line, 'rot': rot}

    def beside(self, ref, text):
        """The nearest free place around a part for its designator."""
        s, h, w = self.shapes[ref], self.pol['silk_height_mm'], self.pol['silk_line_mm']
        b = seen(s)
        others = [seen(x) for r, x in self.shapes.items() if r != ref and x['side'] == s['side'] and x['body']]
        best, span = None, grow(b, self.pol['ref_max_mm'] + 0.95 * h * len(text) + 1.5)
        near = Silk.__new__(Silk)       # only what is within reach, for speed
        near.inner = self.inner
        near.taken = {k: [x for x in v if hits(x, span)] for k, v in self.taken.items()}
        near.bodies = {k: {r: x for r, x in v.items() if hits(x, span)} for k, v in self.bodies.items()}
        others = [x for x in others if hits(x, span)]
        for rot in (0, 90):
            tb = text_box(text, (0, 0), h, w, rot)
            tw, th = tb[2] - tb[0], tb[3] - tb[1]
            for i in range(int((self.pol['ref_max_mm'] - 0.15) / 0.25)):
                out = 0.15 + i * 0.25
                xs = [b[0] - out - tw / 2, b[2] + out + tw / 2]
                ys = [b[1] - out - th / 2, b[3] + out + th / 2]
                cx, cy = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
                spots = []
                for k in range(-8, 9):
                    fx, fy = cx + k / 8 * ((b[2] - b[0]) / 2 + tw / 2), cy + k / 8 * ((b[3] - b[1]) / 2 + th / 2)
                    spots += [(fx, ys[0], abs(k)), (fx, ys[1], abs(k)), (xs[0], fy, abs(k)), (xs[1], fy, abs(k))]
                for x, y, k in spots:
                    score = out + 0.08 * k + (1.0 if rot else 0)
                    if best is not None and score >= best[0]:
                        continue
                    here = text_box(text, (x, y), h, w, rot)
                    if any(gap_between(here, x_) <= gap_between(here, b) for x_ in others):
                        score += 2.0        # it would read as the neighbour's name
                    if (best is None or score < best[0]) and near.free(here, s['side']):
                        best = (score, (x, y), rot)
        return best and self.add(text, best[1], s['side'], rot=best[2])

    def pins(self, ref, names, prefer=None, height=None):
        """One label per pin, in a row outside the body, all on the same side of the connector."""
        s = self.shapes[ref]
        h = height or max(1.2, self.pol['silk_height_mm'])
        w = max(self.pol['silk_line_mm'], round(h * 0.15, 3))
        b = s['body'] or s['yard']
        at = {n: next((d['at'] for d in s['pads'] if d['n'] == n), None) for n in names}
        if None in at.values():
            raise Bad(f'[labels] {ref}: pins {[n for n, a in at.items() if a is None]} are not on the footprint')
        for d in [prefer] if prefer else ['right', 'left', 'bottom', 'top']:
            for rot in (0, 90):
                for i in range(12):
                    out, spots = 0.2 + 0.4 * i, []
                    for n, name in names.items():
                        q = text_box(name, (0, 0), h, w, rot)
                        tw, th = q[2], q[3]
                        spots.append((name, {'right': (b[2] + out + tw, at[n][1]), 'left': (b[0] - out - tw, at[n][1]),
                                             'bottom': (at[n][0], b[3] + out + th), 'top': (at[n][0], b[1] - out - th)}[d]))
                    boxes = [text_box(name, q, h, w, rot) for name, q in spots]
                    if all(self.free(x, s['side']) for x in boxes) and not any(hits(x, y) for k, x in enumerate(boxes) for y in boxes[k + 1:]):
                        return [self.add(name, q, s['side'], h, w, rot) for name, q in spots]
        return None

    def anywhere(self, lines, near=None):
        """A block of text lines in the free space nearest to a point."""
        e = outline_box(self.t['outline'])
        near = near or ((e[0] + e[2]) / 2, e[3])
        spots = sorted(((e[0] + 0.5 * i, e[1] + 0.5 * k) for i in range(int((e[2] - e[0]) * 2)) for k in range(int((e[3] - e[1]) * 2))),
                       key=lambda q: math.dist(q, near))
        for big in (1.6, 1.2, 1.0):
            sizes = [max(self.pol['silk_height_mm'], big * self.pol['silk_height_mm'] if i == 0 else 1.0) for i in range(len(lines))]
            for x, y in spots:
                q, cy = [], y
                for text, h in zip(lines, sizes):
                    q.append((text, (x, cy + 0.8 * h), h))
                    cy += 1.7 * h
                if all(self.free(text_box(a, b, h, h * 0.15), 'top') for a, b, h in q):
                    return [self.add(a, b, 'top', h) for a, b, h in q]
        return None


def legend(t):
    b = t['board']
    return t['silk'].get('legend') or [b['title'].upper(), f"REV {b['rev']}  {b['date']}", 'S/N ________']


def fixed_texts(t, s):
    """The texts whose place does not depend on the free parts: placement keeps clear of them."""
    texts, lost = [], []
    for x in t['silk'].get('text', []):
        need(x, ['text', 'at'], '[silk] text')
        texts.append(s.add(x['text'], x['at'], x.get('side', 'top'), x.get('height'), x.get('line'), x.get('rot', 0)))
    for ref, spec in t['labels'].items():
        if ref not in s.shapes:
            continue
        names = {k: v for k, v in spec.items() if k not in ('side', 'height')}
        got = s.pins(ref, names, spec.get('side'), spec.get('height'))
        if got:
            texts += got
        else:
            lost.append(f'{ref}: no free row for its pin labels; give more room, another side, or place them in [silk] text')
    at = t['silk'].get('legend_at')
    if at:
        got = s.anywhere(legend(t), at)
        texts += got or []
        if not got:
            lost.append('no free place for the board name, revision and serial number')
    return texts, lost


def draw_silk(t, parts, shapes):
    skip = t['silk'].get('skip', {})
    area = {r: (shapes[r]['yard'][2] - shapes[r]['yard'][0]) * (shapes[r]['yard'][3] - shapes[r]['yard'][1]) for r in parts}
    order = sorted((r for r in parts if r not in skip), key=lambda r: (area[r], kn.ref_key(r)))
    for _ in range(12):         # a designator that found no room gets first choice in the next round
        s, refs = Silk(t, shapes), {}
        texts, lost = fixed_texts(t, s)
        for ref in order:
            refs[ref] = s.beside(ref, ref)
        missed = [ref for ref in order if not refs[ref]]
        if not missed:
            break
        order = missed + [ref for ref in order if ref not in missed]
    lost += [f'{ref}: no free place for its designator within {t["policy"]["ref_max_mm"]} mm; give its region more gap' for ref in missed]
    if not t['silk'].get('legend_at'):
        got = s.anywhere(legend(t))
        texts += got or []
        if not got:
            lost.append('no free place for the board name, revision and serial number')
    return texts, refs, lost


# ---------------------------------------------------------------- build

def tracks_of(t, parts, shapes):
    tracks, vias = [], []
    for r in t['route']:
        c = t['classes'][class_of(t, r['net'])]
        layer, last = r.get('layer', 'F.Cu'), None
        for q in r['path']:
            if q == 'via':
                if last is None:
                    raise Bad(f"route {r['net']}: a path cannot start with a via")
                vias.append({'net': r['net'], 'at': last, 'dia': r.get('via', c['via']), 'drill': r.get('drill', c['drill'])})
                layer = 'B.Cu' if layer == 'F.Cu' else 'F.Cu'
                continue
            if isinstance(q, str):
                ref, n = pin(q, parts)
                q = next(d['at'] for d in shapes[ref]['pads'] if d['n'] == n)
            q = [round(q[0], 4), round(q[1], 4)]
            if last is not None and last != q:
                tracks.append({'net': r['net'], 'width': r.get('width', c['track']), 'layer': layer, 'a': last, 'b': q})
            last = q
    return tracks, vias


def too_close(t, parts, shapes, tracks, vias):
    """The table's own copper against the pads of other nets, before the router works around it."""
    out = []
    items = [(q['net'], q['layer'], q['a'], q['b'], q['width'] / 2) for q in tracks]
    items += [(v['net'], side, v['at'], v['at'], v['dia'] / 2) for v in vias for side in ('F.Cu', 'B.Cu')]
    for net, layer, a, b, half in items:
        gap = t['classes'][class_of(t, net)]['gap']
        for ref, s in shapes.items():
            for d in s['pads']:
                other = parts[ref]['pads'].get(d['n'], '') if ref in parts else ''
                if other == net or not d['top' if layer == 'F.Cu' else 'bottom']:
                    continue
                want = max(gap, t['classes'][class_of(t, other)]['gap'])
                r = min(d['box'][2] - d['box'][0], d['box'][3] - d['box'][1]) / 2 if d.get('round') else 0
                core = grow(d['box'], -r)
                n = max(1, int(math.dist(a, b) / 0.1))
                have = min(gap_between((*q, *q), core) for q in ((a[0] + (b[0] - a[0]) * i / n, a[1] + (b[1] - a[1]) * i / n) for i in range(n + 1))) - half - r
                if have < want - 0.02:
                    out.append(f"your {net} copper from {a} to {b} is {max(0, have):.2f} mm from {ref}.{d['n']} ({other or 'no net'}), needs {want}")
    return list(dict.fromkeys(out))


def area_points(z, t, margin):
    if 'points' in z:
        return z['points']
    if 'box' in z:
        return [list(c) for c in corners(z['box'])]
    return inset(t['outline'], margin)


def circle(at, r, n=32):
    return [[at[0] + r * math.cos(2 * math.pi * i / n), at[1] + r * math.sin(2 * math.pi * i / n)] for i in range(n)]


def zones_of(t):
    out, copper = [], ['F.Cu', *[f'In{i}.Cu' for i in range(1, t['board']['layers'] - 1)], 'B.Cu']
    for i, z in enumerate(t['zone'], 1):
        c = t['classes'][class_of(t, z['net'])]
        out.append({'name': z.get('name', f"{z['net']} {i}"), 'net': z['net'], 'layers': z['layers'], 'priority': z.get('priority', 0),
                    'points': area_points(z, t, t['fab']['edge'] + 0.2), 'gap': z.get('gap', max(0.25, c['gap'])), 'min': max(0.2, t['fab']['track']),
                    'spoke': z.get('spoke', 0.5), 'solid': z.get('solid', False)})
    for i, k in enumerate(t['keepout'], 1):
        out.append({'name': k.get('name', f'keepout {i}'), 'layers': k.get('layers', copper), 'points': area_points(k, t, 0),
                    'tracks': k.get('tracks', True), 'vias': k.get('vias', k.get('tracks', True)), 'zones': k.get('zones', True), 'parts': k.get('parts', False)})
    for ref, h in holes(t).items():
        if h.get('clear'):
            out.append({'name': f'{ref} screw head', 'layers': copper, 'points': circle(h['at'], h['clear'] / 2), 'tracks': True, 'zones': True})
    return out


def project_rules(t, path):
    """The fab's limits and the net classes in the .kicad_pro, keeping what else is in it."""
    f, pol = t['fab'], t['policy']
    pro = json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}
    pro['meta'] = {'filename': path.name, 'version': max(3, pro.get('meta', {}).get('version', 3))}
    ds = pro.setdefault('board', {}).setdefault('design_settings', {})
    ds.setdefault('rules', {}).update(
        min_clearance=f['gap'], min_track_width=f['track'], min_via_diameter=f['via'], min_through_hole_diameter=f['drill'],
        min_via_annular_width=f['ring'], min_copper_edge_clearance=f['edge'], min_hole_to_hole=f['hole_to_hole'], min_hole_clearance=max(0.25, f['gap']),
        min_silk_clearance=f['silk_gap'], min_resolved_spokes=pol['thermal_spokes'], min_text_height=f['silk_height'], min_text_thickness=f['silk_line'])
    ds.setdefault('rule_severities', {}).update({k: 'error' for k in SILK_RULES + ('courtyards_overlap', 'unconnected_items', 'track_dangling')})
    grey = 'rgba(0, 0, 0, 0.000)'
    ns = pro.setdefault('net_settings', {})
    ns['meta'] = {'version': 4}
    ns['classes'] = [{'name': n, 'clearance': c['gap'], 'track_width': c['track'], 'via_diameter': c['via'], 'via_drill': c['drill'],
                      'microvia_diameter': 0.3, 'microvia_drill': 0.1, 'diff_pair_width': c.get('pair_track', c['track']),
                      'diff_pair_gap': c.get('pair_gap', c['gap']), 'diff_pair_via_gap': 0.25, 'wire_width': 6, 'bus_width': 12,
                      'line_style': 0, 'pcb_color': grey, 'schematic_color': grey, 'priority': 2147483647 if n == 'Default' else i}
                     for i, (n, c) in enumerate(sorted(t['classes'].items(), key=lambda q: q[0] != 'Default'))]
    ns['netclass_patterns'] = [{'netclass': n, 'pattern': net} for n, c in t['classes'].items() if n != 'Default' for net in c.get('nets', [])]
    path.write_text(json.dumps(pro, indent=2) + '\n', encoding='utf-8')


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def made_file(board):
    return board.with_name(board.name + '.made')


def may_write(board, force):
    made = made_file(board)
    if board.exists() and not force and (not made.exists() or made.read_text().split()[0] != digest(board)):
        raise Bad(f'{board} was not made by this tool, or was edited since: make the change in KiCad and run "check", '
                  'or pass --force to lose the edits')


def stamp(board):
    made_file(board).write_text(f'{digest(board)}  {MARK}\n')


def build(t, parts, nets, geo, pos, force):
    board = Path(t['board']['file'])
    may_write(board, force)
    shapes = {ref: put(geo[parts[ref]['footprint']], pos[ref]) for ref in parts}
    for ref, h in holes(t).items():
        shapes[ref] = put(geo[h['footprint']], {'at': h['at'], 'rot': 0, 'side': 'top'})
    texts, refs, lost = draw_silk(t, parts, shapes)
    tracks, vias = tracks_of(t, parts, shapes)
    lost += too_close(t, parts, shapes, tracks, vias)
    e = outline_box(t['outline'])
    job = {'job': 'build', 'out': str(board), 'libs': footprint_dirs(t), 'layers': t['board']['layers'], 'thickness': t['board'].get('thickness', 1.6),
           'title': t['board']['title'], 'rev': str(t['board']['rev']), 'date': str(t['board']['date']), 'aux': [e[0], e[3]],
           'nets': sorted(nets), 'outline': t['outline'], 'tracks': tracks, 'vias': vias, 'zones': zones_of(t), 'texts': texts,
           'parts': [{'ref': r, **parts[r], **pos[r], 'text': refs.get(r), 'locked': r in t['place']} for r in sorted(parts, key=kn.ref_key)]
           + [{'ref': r, 'value': 'hole', 'footprint': h['footprint'], 'pads': {}, 'at': h['at'], 'rot': 0, 'side': 'top', 'locked': True}
              for r, h in holes(t).items()]}
    board.parent.mkdir(parents=True, exist_ok=True)
    project_rules(t, board.with_suffix('.kicad_pro'))
    run_kicad(job, board.parent)
    stamp(board)
    return shapes, lost


# ---------------------------------------------------------------- route

def pull_in(dsn, d):
    """Keep the router's boundary d mm inside the outline, so its copper keeps the edge distance."""
    text = dsn.read_text(encoding='utf-8')
    m = re.search(r'\(boundary\s*\(path pcb 0\s+([-\d.\s]+)\)', text)
    if not m or d <= 0:
        return
    v = [float(x) for x in m[1].split()]
    unit = 1000 if re.search(r'\(resolution um', text) else 1
    pts = [v[i:i + 2] for i in range(0, len(v), 2)]
    if pts[0] == pts[-1]:
        pts.pop()
    new = inset(pts, d * unit)
    dsn.write_text(text[:m.start(1)] + '  '.join(f'{x:g} {y:g}' for x, y in new + new[:1]) + text[m.end(1):], encoding='utf-8')


def closed_layers(t):
    """Inner layers that hold a zone and are not open to the router."""
    held = {x for z in t['zone'] for x in z['layers']}
    return [x for x in inner_layers(t) if x in held and x not in t['board'].get('open', [])]


def close_layers(dsn, names):
    """A layer of type power gets vias and no tracks."""
    text = dsn.read_text(encoding='utf-8')
    for n in names:
        text = re.sub(rf'(\(layer "?{re.escape(n)}"?\s*\(type )\w+\)', r'\1power)', text)
    dsn.write_text(text, encoding='utf-8')


def told_planes(t):
    """{net: layers} whose zones the router can take as whole copper."""
    layers = {}
    for z in t['zone']:
        layers.setdefault(z['net'], set()).update(z['layers'])
    below = sum(len(r['parts']) for r in t['region'] if r.get('side') == 'bottom') + sum(p.get('side') == 'bottom' for p in t['place'].values())
    quiet = 'F.Cu' if 2 * below > len(t['place']) + sum(len(r['parts']) for r in t['region']) else 'B.Cu'
    return {n: {x for x in v if x.startswith('In')} or v & {quiet} for n, v in layers.items()}


def zone_links(t, board):
    """Tracks under the zones that the router is not told about, so that it does not join their pads again."""
    keep, out = told_planes(t), []
    mine = [(z, layer) for z, spec in zip(zones_of(t), t['zone']) for layer in z['layers']
            if ('box' in spec or 'points' in spec) and spec.get('links', not any(x.startswith('In') for x in keep[z['net']])) and not layer.startswith('In') and layer not in keep[z['net']]]
    if not mine:
        return out
    copper = run_kicad({'job': 'copper', 'board': str(board), 'nets': sorted({z['net'] for z, _ in mine})}, board.parent)
    for z, layer in mine:
        plane = any(x.startswith('In') for x in keep[z['net']])
        for width in dict.fromkeys((t['classes'][class_of(t, z['net'])]['track'], z['min'])):       # a thinner one where the zone is narrow
            new = pcb_copper.links(copper, z, layer, width, plane)
            copper['tracks'] += new
            out += new
    return out


def keep_real_planes(dsn, t):
    """KiCad tells the router that every zone is solid copper. An outer layer full of parts is not: pads left to
    such a zone end up unconnected. Each net keeps its inner planes, or else the outer one with fewer parts, and the
    router connects the rest."""
    text = dsn.read_text(encoding='utf-8')
    unit = 1000 if re.search(r'\(resolution um', text) else 1
    keep = told_planes(t)
    zones = {z['name']: z for z in zones_of(t) if z.get('net')}

    def one(m):
        net, layer = m[1].strip('"'), m[2].strip('"')
        if layer not in keep.get(net, ()):
            return ''
        mine = min((z['priority'] for z in zones.values() if z['net'] == net and layer in z['layers']), default=0)
        cut = ''
        for z in zones.values():        # KiCad does not tell the router where another net's zone cuts this one
            if z['net'] != net and layer in z['layers'] and z['priority'] > mine:
                pts = z['points'] + z['points'][:1]
                cut += f" (window (polygon {m[2]} 0 {'  '.join(f'{(x + 100) * unit:g} {-(y + 60) * unit:g}' for x, y in pts)}))"
        return m[0][:-1] + cut + ')'
    text = re.sub(r'\(plane ("[^"]*"|\S+) \(polygon ("[^"]*"|\S+) 0[-\d.\s]*\)(?:\s*\(window[^()]*\([^()]*\)\s*\))*\s*\)', one, text)
    dsn.write_text(text, encoding='utf-8')


def clock(seconds):
    s = max(5, round(seconds))
    return f'{s // 3600:02d}:{s // 60 % 60:02d}:{s % 60:02d}'


def still_open(text):
    """Connections the router left, from its log: the last count it gives."""
    left = re.findall(r'\((\d+) unrouted', text)
    return int(left[-1]) if left else None


def route(t, force, passes, minutes, jar):
    board = Path(t['board']['file'])
    if not board.exists():
        raise Bad(f'{board} is not there: run build first')
    may_write(board, force)
    jar = jar or os.environ.get('FREEROUTING_JAR') or JAR
    if not jar or not Path(jar).exists() or not shutil.which('java'):
        raise Bad('route needs Freerouting 2 and Java: see docs/INSTALL.md in the Supercircuits repository, then set FREEROUTING_JAR to its jar file')
    dsn, ses, log = (board.with_suffix(x) for x in ('.dsn', '.ses', '.route.log'))
    ses.unlink(missing_ok=True)
    under = zone_links(t, board)
    if not run_kicad({'job': 'dsn', 'board': str(board), 'dsn': str(dsn), 'tracks': under}, board.parent)['ok']:
        raise Bad('KiCad could not export the board for the router')
    stamp(board)
    pull_in(dsn, t['fab']['edge'] - t['classes']['Default']['gap'] + 0.05)
    keep_real_planes(dsn, t)
    close_layers(dsn, closed_layers(t))
    with open(log, 'w', encoding='utf-8') as fh:        # written as it goes: a dense board can take many minutes
        try:
            subprocess.run(['java', '-jar', str(jar), '-de', str(dsn), '-do', str(ses), '-mp', str(passes), '--gui.enabled=false',
                            '--usage_and_diagnostic_data.disable_analytics=true', f'--router.job_timeout={clock(minutes * 60)}'],
                           stdout=fh, stderr=subprocess.STDOUT, timeout=minutes * 60 + 180)     # its own limit makes it hand over what it has
        except subprocess.TimeoutExpired:
            raise Bad(f'the router gave no result {minutes:g} minutes after the start: give power nets zones, spread the parts, or add layers. Log: {log}') from None
    if not ses.exists():
        raise Bad(f'the router made no result, see {log}')
    e = outline_box(t['outline'])
    stitches = []
    for z in t['zone']:
        if z.get('stitch'):
            c, b = t['classes'][class_of(t, z['net'])], z.get('box') or (outline_box(z['points']) if 'points' in z else e)
            m = z['stitch'] / 2
            stitches.append({'net': z['net'], 'pitch': z['stitch'], 'dia': c['via'], 'drill': c['drill'], 'gap': max(0.25, *(k['gap'] for k in t['classes'].values())) + 0.02, 'edge': 0.1,
                             'box': [b[0] + m, b[1] + m, b[2] - m, b[3] - m]})
    got = run_kicad({'job': 'ses', 'board': str(board), 'ses': str(ses), 'stitch': stitches}, board.parent)
    if not got['ok']:
        raise Bad("KiCad could not read the router's result")
    stamp(board)
    left = still_open(log.read_text(encoding='utf-8'))
    dsn.unlink(missing_ok=True); ses.unlink(missing_ok=True)
    return left, got['stitched'], len(under), log


# ---------------------------------------------------------------- check

def looks_the_same_turned(s):
    """True if pads and silkscreen give no sign of which way round the part goes."""
    b = [d['box'] for d in s['pads']]
    if len(b) < 2:
        return False
    cx, cy = (min(x[0] for x in b) + max(x[2] for x in b)) / 2, (min(x[1] for x in b) + max(x[3] for x in b)) / 2

    def same(boxes):
        a = [(x[0] - cx, x[1] - cy, x[2] - cx, x[3] - cy) for x in boxes]
        return all(any(max(abs(-x[2] - y[0]), abs(-x[3] - y[1]), abs(-x[0] - y[2]), abs(-x[1] - y[3])) < 0.11 for y in a) for x in a)
    return same(b) and same(s['silk'] + [x['box'] for x in s.get('texts', [])])


def check_silk(t, got, parts):
    fails, unv, pol, skip = [], [], t['policy'], t['silk'].get('skip', {})
    height, line = pol['silk_height_mm'], pol['silk_line_mm']
    texts = got['texts'] + [x for p in got['parts'].values() for x in p['texts']]
    for x in texts + [p['ref_text'] for p in got['parts'].values() if p['ref_text']]:
        if x['height'] < height - 1e-3 or x['line'] < line - 1e-3:
            fails.append(f"silkscreen text '{x['text']}': {x['height']} mm high, {x['line']} mm line; needs {height} and {line}")
    for ref in sorted(parts, key=kn.ref_key):
        p = got['parts'].get(ref)
        if not p:
            continue
        r = p['ref_text']
        if ref in skip:
            unv.append(f'{ref}: no silkscreen text on purpose: {skip[ref]}')
            continue
        if not r:
            fails.append(f'{ref}: its designator is not on the silkscreen')
        else:
            d = gap_between(r['box'], p['body'] or p['yard'] or p['pads'][0]['box'])
            if d > pol['ref_max_mm']:
                fails.append(f"{ref}: its designator is {d:.1f} mm away, limit {pol['ref_max_mm']} mm")
            if p['body'] and hits(grow(r['box'], -0.3), p['body']):
                fails.append(f'{ref}: its designator is under the part')
        kind = re.match(r'[A-Za-z]+', ref)
        if kind and kind[0] in pol['polarised'] and looks_the_same_turned(p):
            fails.append(f'{ref}: neither its pads nor its silkscreen shows which way round it goes')
        if is_connector(ref, pol):
            live = [d for d in p['pads'] if d['n'] and d['net'] and not d['net'].startswith('unconnected-')]
            pins = {d['n']: d for d in live}
            words = [x for x in texts if x['side'] == p['side']]
            def named(d):
                return any(gap_between(x['box'], (*d['at'], *d['at'])) <= pol['label_max_mm'] for x in words)
            bare = [n for n, d in pins.items() if not named(d)]
            if len(pins) > pol['label_pins_max']:
                bare = bare if len(bare) == len(pins) else []
            if bare:
                fails.append(f'{ref}: no label within {pol["label_max_mm"]} mm of pins {bare}')
            else:
                want = {str(k): v for k, v in t['labels'].get(ref, {}).items() if k not in ('side', 'height')}
                for n, name in want.items():
                    near = [x for x in words if x['text'] == name]
                    if n in pins and not near:
                        fails.append(f"{ref}.{n}: its label '{name}' is not on the silkscreen")
                    elif n in pins:
                        others = {m: min(gap_between(x['box'], (*d['at'], *d['at'])) for x in near) for m, d in pins.items()}
                        if min(others, key=others.get) != n and pins[min(others, key=others.get)]['net'] != pins[n]['net']:
                            fails.append(f"{ref}: label '{name}' is nearest to pin {min(others, key=others.get)}, not pin {n}")
    bodies = {r: seen(p) for r, p in got['parts'].items() if p['body']}
    for ref, p in got['parts'].items():
        if p['ref_text'] and p['body'] and ref in parts:
            mine = gap_between(p['ref_text']['box'], bodies[ref])
            near = [r for r, b in bodies.items() if r != ref and got['parts'][r]['side'] == p['side'] and gap_between(p['ref_text']['box'], b) < mine - 0.05]
            if near:
                unv.append(f'{ref}: its designator is nearer to {near[0]} than to its own part')
    all_text = ' '.join(x['text'] for x in got['texts']).lower()
    for what, word in (('name', legend(t)[0]), ('revision', f"rev {t['board']['rev']}")):
        if word.lower() not in all_text:
            fails.append(f"the board {what} '{word}' is not on the silkscreen")
    return fails, unv


def check(t, parts, nets, board):
    fails, unv, notes = [], [], []
    got = run_kicad({'job': 'inspect', 'board': str(board)}, board.parent)
    e = outline_box(t['outline'])
    size = [round(e[2] - e[0], 3), round(e[3] - e[1], 3)]
    if any(abs(a - b) > 0.02 for a, b in zip(size, got['size'])):
        fails.append(f"outline is {got['size'][0]} x {got['size'][1]} mm, the table says {size[0]} x {size[1]}")
    if got['layers'] != t['board']['layers']:
        fails.append(f"{got['layers']} copper layers, the table says {t['board']['layers']}")
    missing = sorted(set(parts) - set(got['parts']), key=kn.ref_key)
    if missing:
        fails.append(f'not on the board: {missing}')
    # what every pad is connected to, against the netlist this table names
    wrong = [f"{r}.{d['n']}" for r, p in parts.items() if r in got['parts'] for d in got['parts'][r]['pads']
             if d['n'] in p['pads'] and d['net'] != p['pads'][d['n']]]
    if wrong:
        fails.append(f'pads on another net than the netlist says: {wrong[:12]}')
    at = [p['at'] for r, p in got['parts'].items() if p['board_only']]
    for r, h in holes(t).items():
        if not any(math.dist(h['at'], q) < 0.05 for q in at):
            fails.append(f"hole {r} at {h['at']}: not there")
    for ok, line in constraints(t, parts, {r: {**p, 'yard': p['yard'] or p['body']} for r, p in got['parts'].items()}):
        (notes if ok else fails).append(('held: ' if ok else '') + line)
    filled = {z['net'] for z in got['zones'] if z['area'] > 0}
    for name, c in t['classes'].items():
        if 'amps' not in c:
            continue
        for net in c.get('nets', []):
            thin = {}
            if c['track'] < width_needed(t, c['amps']):
                unv.append(f"{net}: its {c['amps']} A is left to the zone, the tracks are only {c['track']} mm: look at the zone's narrowest neck")
            for s in got['tracks']:
                w = width_needed(t, c['amps'], s['layer'].startswith('In'))
                if s['net'] == net and s['width'] < min(w, c['track']) - 1e-3:
                    thin[s['width']] = thin.get(s['width'], 0) + s['length']
            for w, length in thin.items():
                if length > t['policy']['neck_mm']:
                    say = f"{net}: {length:.1f} mm of {w} mm track, {c['amps']} A needs {width_needed(t, c['amps']):.2f} mm"
                    (unv if net in filled else fails).append(say + (' unless the zone carries it' if net in filled else ''))
    planes = {(net, layer) for z in t['zone'] for net in [z['net']] for layer in z['layers'] if layer.startswith('In')}
    for layer in sorted({x for _, x in planes}):
        cut = {}
        for s in got['tracks']:
            if s['layer'] == layer and (s['net'], layer) not in planes:
                cut[s['net']] = cut.get(s['net'], 0) + s['length']
        if cut:
            worst = sorted(cut, key=cut.get, reverse=True)[:5]
            unv.append(f"{layer} is a plane, and {len(cut)} other nets run {sum(cut.values()):.0f} mm of track through it (most: {', '.join(plain(n) for n in worst)}): look whether they cut it in two")
    unv += assumed(t)
    wrong = lint_loops(t, parts)
    f, u, n = (wrong, [], []) if wrong else loop_values(t, board)
    fails += f; unv += u; notes += ['held: ' + x for x in n]
    f, u, n = spacing(t, nets, board)
    fails += f
    unv += u
    notes += n
    f, u = check_silk(t, got, parts)
    fails += f
    unv += u
    f, u, n = drc(board)
    return fails + f, unv + u, notes + n, got


def spacing(t, nets, board):
    """Distances that depend on voltage or on which circuit a net belongs to: a net class has only one gap."""
    rules, fails, unv, notes = [], [], [], []

    def match(patterns, where_):
        out = []
        for q in patterns:
            got = [n for n in nets if fnmatch.fnmatchcase(n, q) or fnmatch.fnmatchcase(plain(n), q)]
            if not got:
                fails.append(f'spacing {where_}: no net {q}')
            out += got
        return out
    for r in t['spacing']:
        if 'between' in r:
            a, b = r['between']
            one = match(a, r['name'])
            two = [n for n in nets if n not in one] if b == 'rest' else match(b, r['name'])
            rules.append({'name': r['name'], 'a': one, 'b': two, 'mm': r['mm']})
        else:
            volts = {n: v for q, v in r['volts'].items() for n in match([q], r['name'])}
            rules.append({'name': r['name'], 'volts': volts, 'base': r['base'], 'per_kv': r['per_kv'], 'from': r.get('from', 60), 'over': r.get('over'), 'edge': r.get('edge')})
        if str(r['source']).lower().startswith('assum'):
            unv.append(f"spacing {r['name']}: its numbers are assumed ({r['source']})")
    if rules and not fails:
        for q in run_kicad({'job': 'spacing', 'board': str(board), 'rules': rules}, board.parent)['found']:
            a, b = (re.sub(r'^/.*/', '', x) for x in (q['a'], q['b']))
            line = f"spacing {q['rule']}: {a} to {b} {q['have']:.2f} mm, needs {q['need']:.2f} mm ({q['layer']})"
            if q['own']:
                unv.append(line + ': the part has its pads this close. Choose another part, coat it, or show that its rating covers it')
            else:
                fails.append(line)
        notes += [f"held: spacing {r['name']}" for r in rules if not any(f"spacing {r['name']}:" in x for x in fails + unv)]
    return fails, unv, notes


def drc(board):
    fails, unv, notes = [], [], []
    version = kicad_cli('version').stdout.strip()
    major = int(re.match(r'\D*(\d+)', version)[1]) if re.match(r'\D*(\d+)', version) else 0
    if major < 8:
        return fails, [f'design rule check NOT RUN: kicad-cli {version or "?"}, needs 8 or newer'], notes
    parity = board.with_suffix('.kicad_sch').exists()
    out = board.with_suffix('.drc.json')
    out.unlink(missing_ok=True)
    r = kicad_cli('pcb', 'drc', '--format', 'json', '--severity-all', *(['--schematic-parity'] if parity else []),
                  *(['--refill-zones'] if major >= 10 else []), '-o', str(out), str(board))
    if not out.exists():
        return [f'design rule check did not run: {(r.stderr or r.stdout).strip()[-300:]}'], unv, notes
    d = json.loads(out.read_text(encoding='utf-8'))
    library = 0
    counts = {}
    for group, items in (('', d.get('violations', [])), ('unconnected: ', d.get('unconnected_items', [])), ('schematic: ', d.get('schematic_parity', []))):
        for v in items:
            if v.get('excluded'):
                unv.append(f"excluded by hand: {v['description']}")
                continue
            if v['type'] == 'lib_footprint_issues':
                library += 1
                continue
            where_ = ' / '.join(re.sub(r'\s+', ' ', i['description']) for i in v['items'][:2])
            key = (v['severity'], group + v['type'])
            counts.setdefault(key, []).append(f"{v['description']}: {where_}")
    for (severity, kind), rows in counts.items():
        for row in rows[:6]:
            (fails if severity == 'error' or kind.startswith('schematic') else unv).append(f'DRC {kind}: {row}')
        if len(rows) > 6:
            (fails if severity == 'error' or kind.startswith('schematic') else unv).append(f'DRC {kind}: {len(rows) - 6} more, see {out}')
    if library:
        notes.append(f'{library} footprints not compared with their library: KiCad has no library table on this machine')
    if not parity:
        unv.append(f"not compared with the schematic: {board.with_suffix('.kicad_sch').name} is not beside the board")
    notes.append(f'design rule check by KiCad {version}, report in {out}')
    return fails, unv, notes


# ---------------------------------------------------------------- command line

def say(fails, unv, notes=()):
    for n in notes:
        print(f'            {n}')
    for f in fails:
        print(f'FAIL        {f}')
    for u in unv:
        print(f'UNVERIFIED  {u}')


def sizes(t, parts, geo, pins):
    pos = positions(t, parts, geo, read_placement(t)) if pins else {}
    groups = [('fixed', list(t['place']))] + [(f"region {r['name']}", r['parts']) for r in t['region']]
    groups.append(('NOT PLACED', [ref for ref in parts if not any(ref in g for _, g in groups)]))
    total = 0
    for name, refs in groups:
        rows, area = [], 0
        for ref in sorted((r for r in refs if r in parts), key=kn.ref_key):
            p, g = parts[ref], geo.get(parts[ref]['footprint'])
            if not g:
                rows.append(f"  {ref:6} footprint not found: {p['footprint']}")
                continue
            b, c = yard(g), g['body'] or yard(g)
            w, h = b[2] - b[0], b[3] - b[1]
            area += w * h
            pads, on = (put(g, pos[ref])['pads'], 'on the board') if ref in pos else (g['pads'], 'from its origin')
            row = f"  {ref:6} {w:5.1f} x {h:4.1f}  body {c[2] - c[0]:.1f} x {c[3] - c[1]:.1f}  {p['value']}"
            rows.append(row + (f'\n         {on}: ' + ' '.join(f"{d['n']}@{d['at'][0]:.4g},{d['at'][1]:.4g}={p['pads'].get(d['n'], '-')}" for d in pads if d['n']) if pins else ''))
        if rows:
            total += area
            print(f'{name}: {len(rows)} parts, {area:.0f} mm2')
            print('\n'.join(rows))
    e = outline_box(t['outline'])
    print(f'all parts {total:.0f} mm2 on a board of {(e[2] - e[0]) * (e[3] - e[1]):.0f} mm2. Sizes in mm at rot = 0, with the clearance around the part.')


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('cmd', choices=['sizes', 'lint', 'place', 'build', 'route', 'loop', 'check'])
    ap.add_argument('table')
    ap.add_argument('--pins', action='store_true', help='sizes: also where each pin is, and its net')
    ap.add_argument('--redo', action='append', default=[], help='place: a region to place again, or all')
    ap.add_argument('--seed', type=int, default=1, help='place: another number gives another placement')
    ap.add_argument('--passes', type=int, default=100, help='route: most passes of the autorouter')
    ap.add_argument('--minutes', type=float, default=30, help='route: stop after this long and keep what is routed')
    ap.add_argument('--jar', help='route: the Freerouting jar file')
    ap.add_argument('--force', action='store_true', help='build, route: overwrite a board that was edited')
    a = ap.parse_args(argv)
    try:
        t = load_table(a.table)
        parts, nets = load_netlist(t['board']['netlist'])
        use_board_names(t, nets)
        board = Path(t['board']['file'])
        if a.cmd == 'check':
            if not board.exists():
                raise Bad(f'{board} is not there')
            fails, unv, notes, got = check(t, parts, nets, board)
            say(fails, unv, notes)
            print(f'pcb_tool check: {len(fails)} FAIL, {len(unv)} UNVERIFIED, {len(parts)} parts, {len(got["tracks"])} tracks, {len(got["vias"])} vias')
            return 1 if fails else (3 if unv else 0)
        if a.cmd == 'loop':
            if not board.exists():
                raise Bad(f'{board} is not there: run build first')
            if not t['loop']:
                raise Bad('the table has no [[loop]]')
            wrong = lint_loops(t, parts)
            fails, unv, held = ([*wrong], [], []) if wrong else loop_values(t, board)
            say(fails, unv, ['held: ' + x for x in held])
            return 1 if fails else (3 if unv else 0)
        if a.cmd == 'route':
            left, stitched, under, log = route(t, a.force, a.passes, a.minutes, a.jar)
            print(f"routed: the router reports {'an unknown number of' if left is None else left} connections left, {under} tracks under zones, {stitched} stitching vias. Log: {log}. Now run check.")
            if left and closed_layers(t):
                print(f"The router kept out of {', '.join(closed_layers(t))}. Move parts first; [board] open = [...] lets it into a layer, and cuts that plane.")
            return 1 if left else 0
        wanted = sorted({p['footprint'] for p in parts.values() if p['footprint']} | {h['footprint'] for h in holes(t).values()})
        try:
            geo = run_kicad({'job': 'footprints', 'footprints': wanted, 'libs': footprint_dirs(t)}, board.parent)
        except Bad as e:
            if a.cmd != 'lint':
                raise
            print(f'            {e}')
            geo = None
        if a.cmd == 'sizes':
            sizes(t, parts, geo, a.pins)
            return 0
        fails, unv = lint(t, parts, nets, geo)
        if a.cmd == 'lint' or fails:
            say(fails, unv, ['design/policy.toml has no [layout] section: using the defaults of templates/policy.toml'] if t['policy']['defaults'] else [])
            print(f'pcb_tool lint: {len(fails)} FAIL, {len(unv)} UNVERIFIED, {len(parts)} parts, {len(nets)} nets')
            if a.cmd != 'lint':
                print('nothing written: fix the table first')
            return 1 if fails else (3 if unv else 0)
        drawn = read_placement(t)
        if a.cmd == 'place':
            for r in t['region']:
                if r['name'] in a.redo or 'all' in a.redo:
                    drawn = {k: v for k, v in drawn.items() if k not in r['parts']}
            if set(a.redo) - {r['name'] for r in t['region']} - {'all'}:
                raise Bad(f"--redo: regions are {[r['name'] for r in t['region']]}")
        pos = positions(t, parts, geo, drawn)
        free = [ref for ref in parts if ref not in pos]
        if a.cmd == 'place' or free:
            if free:
                standing = {ref: put(geo[parts[ref]['footprint']], pos[ref]) for ref in pos}
                reserved = [text_box(x['text'], x['at'], x['height'], x['line'], x['rot']) for x in fixed_texts(t, Silk(t, standing))[0]]
                region_side = {ref: r.get('side', 'top') for r in t['region'] for ref in r['parts']}
                tries = []
                for seed in range(a.seed, a.seed + 4):      # another start when a rule is not held
                    got = anneal(t, parts, nets, geo, pos, free, seed, reserved)
                    trial = {ref: put(geo[parts[ref]['footprint']], {'side': region_side[ref], **got[ref]} if ref in got else pos[ref]) for ref in parts}
                    tries.append((len(overlaps(trial)) + sum(not ok for ok, _ in constraints(t, parts, trial)), seed, got))
                    if not tries[-1][0]:
                        break
                pos |= {k: {'side': region_side[k], **v}
                        for k, v in min(tries, key=lambda q: q[:2])[2].items()}
            rows = [f"{ref} = {{ at = {pos[ref]['at']}, rot = {pos[ref]['rot']} }}" for r in t['region'] for ref in r['parts']]
            t['path'].with_name('placement.toml').write_text(
                '# Written by pcb_tool.py place. A part you move here stays; one you want fixed for good goes in [place] of board.toml.\n[place]\n'
                + '\n'.join(rows) + '\n', encoding='utf-8')
        shapes = {ref: put(geo[parts[ref]['footprint']], pos[ref]) for ref in parts}
        bad = overlaps(shapes) + [line for ok, line in constraints(t, parts, shapes) if not ok]
        if a.cmd == 'place':
            say(bad, [], ['held: ' + line for ok, line in constraints(t, parts, shapes) if ok])
            print(f"pcb_tool place: {len(bad)} FAIL, {len(free)} parts placed, {len(pos) - len(free)} kept, "
                  f"net length {ratsnest(parts, nets, shapes, {z['net'] for z in t['zone']}):.0f} mm")
            if bad:
                print('Move the parts in design/placement.toml, enlarge the region, fix a part in [place], or try --redo with another --seed.')
            return 1 if bad else 0
        if bad:
            say(bad, [])
            print('nothing drawn: move the parts first')
            return 1
        shapes, lost = build(t, parts, nets, geo, pos, a.force)
        say(lost, [])
        after = 'Fix them before routing.' if lost else 'Look at it, then route.'
        print(f'drawn: {board}, {len(lost)} FAIL. {after}')
        return 1 if lost else 0
    except Bad as e:
        print(f'pcb_tool: {e}', file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
