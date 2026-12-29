"""sch_doc.py - build the schematic document: the drawn sheets with their notes, and how the board behaves.

A schematic says what is connected. A reader who has to review, build, program, test or repair the board also needs
to know how each block works, what happens in which order, and what was only calculated. This tool puts both in one
document, from one source file (template: templates/docs/schematic-document.md):

    python3 sch_doc.py check docs/schematic.md [--root .]        what is missing, before a person reads it
    python3 sch_doc.py build docs/schematic.md [-o docs/schematic.html] [--no-pdf]

The source is Markdown (headings, tables, lists, **bold**, `code`, images) with a front block of `Key: value` lines:

    Title: Vent controller             Design revision: B
    Connections: design/connections.toml       Schematic: hw/vent-ctrl.kicad_sch
    Previous: revisions/A              (optional: each part then says whether it changed since that revision)

`# Heading` is a section with a banner; every sheet starts a page. On lines of their own:

    {{contents}}            the list of headings
    {{sheet: Supply}}       that sheet: its figures, each with the notes from [blocks."<name>"] in the table
    {{sheets}}              every sheet, one after the other
    {{connectors}}          pin tables of every connector (J, P, CN, TB, X), from the table
    {{bom}}                 the parts, grouped. If the project has a bom.csv ("BOM:" line in the front block for another
                            path), its columns Specification (or Spec), Unit price and Price basis are printed too

Three kinds of drawing are written as data, in a fence, so that a change is a changed number:

    ```timing                                      ```flow
    title = "Overcurrent cut-off"                  title = "Start and fault handling"
    basis = "calculated, delays typical"           basis = "proposed firmware"
    unit = "us"                                    [[node]]
    range = [-5, 60]                               id = "on"
    phases = [ { at = 0, text = "start" } ]        at = [0, 0]              # column, row
    [[signal]]                                     kind = "wait"            # step, firmware, hardware, fault,
    name = "EN (U3.4)"                             text = "Power on"        #   wait, decision
    by = "firmware"                                [[edge]]
    start = 0                                      from = "on"
    edges = [0, 40]          # toggles here        to = "arm"
    [[signal]]                                     text = "yes"
    name = "I_OUT"                                 dashed = true
    points = [[0, 0], [10, 2], [40, 2], [41, 0]]   [[group]]
    levels = [ { at = 2.5, text = "trip" } ]       text = "1  Start"
    spans = [ { from = 0, to = 10, text = "rise" } ]    nodes = ["on", "arm"]
    notes = [ { at = 42, text = "off" } ]
    over = true              # drawn on the axis of the signal before it

    ```plot                                        # a curve from an analysis or simulation
    title = "Load step, 2 A to 0.2 A"
    basis = "simulated, averaged model, 24 V, 25 C"
    x = "Time, ms"
    y = "Output, V"
    log = "x"                                      # optional: x, y or xy
    limits = [ { at = 5.5, text = "trip 5.5 V" } ]
    [[line]]
    name = "nominal"
    csv = "analysis/shed.csv"                      # or points = [[0, 5.0], [1, 5.1]]
    columns = [1, 2]

`basis` says what a drawing or plot rests on: calculated, simulated, datasheet typical, proposed, assumed, measured. A
drawing without it is refused. An image needs it too: ![Loop gain | basis: simulated, 3 corners](analysis/loop.svg)

Needs kicad-cli for the sheets, and Chrome or Chromium for the PDF (CHROME overrides the search); without a browser
open the HTML and print it. Exit codes: 0 ok, 1 any FAIL, 2 bad input. Python 3.11+, standard library only.
"""
import argparse
import base64
import csv
import html
import io
import math
import mimetypes
import os
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import kicad_netlist as kn  # noqa: E402
import ledger_check as lc  # noqa: E402
import sch_draw as draw  # noqa: E402
import sch_tool as st  # noqa: E402

CONNECTOR = re.compile(r'^(J|P|CN|TB|X)\d+$')
CHROMES = ('google-chrome', 'google-chrome-stable', 'chromium', 'chromium-browser', 'chrome', 'msedge')
CHROME_FILES = ('/opt/pw-browsers/chromium', '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
                'C:/Program Files/Google/Chrome/Application/chrome.exe', 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe')
# What a reader needs, and the words a heading may use for it. Each is there, or says "Not applicable: why".
SECTIONS = {
    'Overview': r'overview|what (it|the board) (is|does)|introduction',
    'Changes': r'chang(es|ed)|revision history',
    'Power-up and power-down': r'power[- ]?(up|on)|start[- ]?up|sequenc',
    'States and controls': r'state|mode|control|operat',
    'Protection and faults': r'fault|protect',
    'Interfaces and connectors': r'interface|connector|protocol|pinout',
    'Analysis results': r'simulat|analysis|calculat|results',
    'Still to confirm on the bench': r'bench|confirm|measure|open (points|items)',
    'Parts list': r'parts list|bill of materials|\bbom\b',
}
COLOURS = {'firmware': '#2b7a63', 'hardware': '#a06a1c', 'fault': '#b03a3a', 'power': '#8a5a2b', 'input': '#2f65a7', '': '#2f65a7'}
FILL = {'firmware': '#e3f3ee', 'hardware': '#f7eddb', 'fault': '#f9e4e4', 'wait': '#efefeb', 'step': '#ffffff', 'decision': '#ffffff'}
# KiCad's screen colours to ink on paper: black lines, pale bodies, pin numbers in brown
INK = {'#840000': '#8a4b2a', '#009600': '#3c3c3c', '#006464': '#1d1d1d', '#840084': '#6b6b6b', '#A90000': '#a2512d', '#0000C2': '#5a5a5a', '#0F0F0F': '#3c3c3c',
       '#FFFFC2': '#f6efdf', '#C20000': '#a2512d', '#000084': '#3c3c3c', '#724800': '#5a5a5a', '#B400B4': '#6b6b6b'}


class Bad(Exception):
    pass


def esc(s):
    return html.escape(str(s), quote=True)


# ---------------------------------------------------------------- source

def read_source(path):
    """(front matter, body lines)"""
    try:
        lines = Path(path).read_text(encoding='utf-8').splitlines()
    except FileNotFoundError:
        raise Bad(f'cannot read {path}')
    front, i = {}, 0
    while i < len(lines) and not lines[i].startswith('#'):
        found = list(re.finditer(r'(?:^|\s{2,})([A-Z][A-Za-z ]{2,24}):\s+', lines[i]))
        for m, n in zip(found, found[1:] + [None]):
            front[m[1].strip().lower()] = lines[i][m.end():n.start() if n else None].strip()
        if not found and lines[i].strip():
            break
        i += 1
    return front, lines[i:]


def blocks(lines):
    """[(kind, value)] in order: head, fence, call, image, table, list, text."""
    out, i = [], 0
    while i < len(lines):
        ln = lines[i]
        if not ln.strip() or ln.strip().startswith('<!--'):
            while ln.strip().startswith('<!--') and '-->' not in lines[i] and i + 1 < len(lines):
                i += 1
            i += 1
        elif m := re.match(r'(#{1,4})\s+(.*)', ln):
            out.append(('head', (len(m[1]), m[2].strip())))
            i += 1
        elif m := re.match(r'```(\w*)', ln):
            j = i + 1
            while j < len(lines) and not lines[j].startswith('```'):
                j += 1
            if j == len(lines):
                raise Bad(f'a ``` fence is not closed (after "{(out[-1][1] if out else "the start")}")')
            out.append(('fence', (m[1], '\n'.join(lines[i + 1:j]))))
            i = j + 1
        elif m := re.match(r'\{\{\s*(\w+)\s*(?::\s*(.*?))?\s*\}\}\s*$', ln):
            out.append(('call', (m[1], m[2] or '')))
            i += 1
        elif m := re.match(r'!\[(.*?)\]\((.*?)\)\s*$', ln):
            words, _, basis = m[1].partition('| basis:')
            out.append(('image', (words.strip(), basis.strip(), m[2])))
            i += 1
        elif ln.lstrip().startswith('|'):
            rows = []
            while i < len(lines) and lines[i].lstrip().startswith('|'):
                rows.append([c.strip().replace('\\|', '|') for c in re.split(r'(?<!\\)\|', lines[i].strip().strip('|'))])
                i += 1
            out.append(('table', [r for r in rows if not all(re.fullmatch(r':?-{2,}:?', c) for c in r)]))
        elif re.match(r'\s*([-*]|\d+\.)\s+', ln):
            items = []
            ordered = bool(re.match(r'\s*\d', ln))
            while i < len(lines) and lines[i].strip():
                m = re.match(r'\s*([-*]|\d+\.)\s+(.*)', lines[i])
                if m:
                    items.append(m[2])
                elif lines[i].startswith(' '):
                    items[-1] += ' ' + lines[i].strip()
                else:
                    break
                i += 1
            out.append(('list', (ordered, items)))
        else:
            para = [ln.strip()]
            i += 1
            while i < len(lines) and lines[i].strip() and not re.match(r'(#|```|\{\{|!\[|\||\s*[-*]\s)', lines[i]):
                para.append(lines[i].strip())
                i += 1
            out.append(('text', ' '.join(para)))
    return out


def plain(name, names=()):
    """A block name without the number it may start with, as the sheet has its own. "5 V supply" keeps its 5: a number without
    a dot is a running number only if all blocks of the board have one."""
    counted = len(names) > 1 and all(re.match(r'\d+[.)]?\s', n) for n in names)
    return re.sub(r'^\d+[.)]?\s+' if counted else r'^\d+[.)]\s+', '', name)


def inline(s):
    s = esc(s)
    s = re.sub(r'`([^`]+)`', r'<code>\1</code>', s)
    s = re.sub(r'\*\*(.+?)\*\*', r'<b>\1</b>', s)
    s = re.sub(r'(?<![\w*])\*([^*]+)\*(?![\w*])', r'<i>\1</i>', s)
    s = re.sub(r'\[([^\]]+)\]\(([^)\s]+)\)', r'<a href="\2">\1</a>', s)
    return re.sub(r'\[((?:REQ-|L:|A:|T:|DS:|D:)[^\]]*)\]', r'<span class="tag">[\1]</span>', s)       # evidence tags: see doc_check.py


# ---------------------------------------------------------------- timing

def num(v, what):
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        raise Bad(f'{what} must be a number, not {v!r}')
    return float(v)


def fence(kind, text):
    try:
        d = tomllib.loads(text)
    except tomllib.TOMLDecodeError as e:
        raise Bad(f'{kind}: {e}')
    if not d.get('title'):
        raise Bad(f'a {kind} drawing has no title')
    if not str(d.get('basis', '')).strip():
        raise Bad(f'{d["title"]!r} has no basis: say whether it is calculated, simulated, datasheet typical, proposed, assumed or measured')
    return d


def nice_step(span):
    raw = span / 8
    mag = 10 ** math.floor(math.log10(raw))
    return next(m * mag for m in (1, 2, 5, 10) if m * mag >= raw - 1e-12)


def timing(d):
    try:
        t0, t1 = (num(v, 'range') for v in d['range'])
    except (KeyError, TypeError, ValueError):
        raise Bad(f'{d["title"]!r}: range = [first, last] is missing')
    if t1 <= t0 or not d.get('signal'):
        raise Bad(f'{d["title"]!r}: needs a range that runs forward and at least one [[signal]]')
    L, W, H, GAP = 150, 600, 40, 30
    X = lambda t: L + (min(max(t, t0), t1) - t0) / (t1 - t0) * W  # noqa: E731
    out, y, rows = [], 34 + (16 if d.get('phases') else 0), []
    for s in d['signal']:
        name = str(s.get('name', ''))
        if not name:
            raise Bad(f'{d["title"]!r}: a signal has no name')
        if 'edges' in s:
            lev, pts = int(bool(s.get('start', 0))), [(t0, int(bool(s.get('start', 0))))]
            last = None
            for e in s['edges']:
                e = num(e, f'{name}: an edge')
                if last is not None and e < last:
                    raise Bad(f'{name}: edges must run forward in time')
                last = e
                pts += [(e, lev), (e, 1 - lev)]
                lev = 1 - lev
            pts.append((t1, lev))
        elif 'points' in s:
            pts = [(num(a, name), num(b, name)) for a, b in s['points']]
            if any(a[0] > b[0] for a, b in zip(pts, pts[1:])):
                raise Bad(f'{name}: points must run forward in time')
            pts = [(t0, pts[0][1])] + pts + [(t1, pts[-1][1])] if pts else pts
        else:
            raise Bad(f'{name}: give edges (it toggles there) or points')
        if s.get('over') and rows:
            rows[-1].append((s, pts))
        else:
            rows.append([(s, pts)])
    total = y + len(rows) * (H + GAP)
    marks = sorted({num(x, 'marks') for x in d.get('marks', [])} | {num(p['at'], 'phases') for p in d.get('phases', [])})
    for m in marks:
        out.append(f'<line x1="{X(m):.1f}" x2="{X(m):.1f}" y1="{y - 6}" y2="{total - 14}" class="mark"/>')
    ph = sorted(d.get('phases', []), key=lambda p: p['at'])
    for p, q in zip(ph, ph[1:] + [None]):
        mid = (X(p['at']) + (X(q['at']) if q else L + W)) / 2
        out.append(f'<text x="{mid:.1f}" y="{y - 14}" class="phase">{esc(p["text"])}</text>')
    for row in rows:
        vals = [v for _, pts in row for _, v in pts] + [num(k['at'], 'levels') for s, _ in row for k in s.get('levels', [])]
        lo, hi = min(vals + [0]), max(vals + ([1] if all('edges' in s for s, _ in row) else []))
        hi = hi if hi > lo else lo + 1
        Y = lambda v: y + H - (v - lo) / (hi - lo) * (H - 6)  # noqa: E731
        out.append(f'<line x1="{L}" x2="{L + W}" y1="{y + H + 5}" y2="{y + H + 5}" class="axis"/>')
        for i, (s, pts) in enumerate(row):
            colour = COLOURS.get(s.get('by', ''), COLOURS[''])
            words = st.wrap(s['name'], 24)
            for k, w in enumerate(words):
                out.append(f'<text x="{L - 12}" y="{y + H / 2 + 4 + 12 * k + 13 * i - 6 * (len(words) - 1):.0f}" class="name" fill="{colour}">{esc(w)}</text>')
            dash = ' stroke-dasharray="5 3"' if i else ''
            out.append(f'<polyline fill="none" stroke="{colour}" stroke-width="1.8"{dash} points="' + ' '.join(f'{X(a):.1f},{Y(b):.1f}' for a, b in pts if t0 <= a <= t1) + '"/>')
            for k in s.get('levels', []):
                out.append(f'<line x1="{L}" x2="{L + W}" y1="{Y(k["at"]):.1f}" y2="{Y(k["at"]):.1f}" class="level"/><text x="{L + W}" y="{Y(k["at"]) - 3:.1f}" class="small end">{esc(k["text"])}</text>')
            for k in s.get('spans', []):
                a, b = X(num(k['from'], 'spans')), X(num(k['to'], 'spans'))
                out.append(f'<path d="M{a:.1f} {y - 4} H{b:.1f}" class="span" marker-start="url(#a0)" marker-end="url(#a1)"/><text x="{(a + b) / 2:.1f}" y="{y - 8}" class="small mid">{esc(k["text"])}</text>')
            for k in s.get('notes', []):
                at = X(num(k['at'], 'notes'))
                right = at > L + 0.75 * W
                level = [b for a, b in pts if a <= k['at']] or [lo]
                yy = Y(level[-1])
                yy = yy + 13 if yy < y + H / 2 else yy - 5
                out.append(f'<text x="{at + (-4 if right else 4):.1f}" y="{yy:.1f}" class="small{" end" if right else ""}">{esc(k["text"])}</text>')
        y += H + GAP
    y -= GAP - 6
    if d.get('to_scale', True):
        step, t = nice_step(t1 - t0), None
        t = -(-t0 // step) * step
        while t <= t1 + 1e-9:
            t = round(t, 9) + 0.0
            out.append(f'<line x1="{X(t):.1f}" x2="{X(t):.1f}" y1="{y - 1}" y2="{y + 4}" class="axis"/><text x="{X(t):.1f}" y="{y + 16}" class="small mid">{t:g}</text>')
            t += step
        foot = f'time ({d.get("unit", "s")})'
    else:
        foot = 'time (sequence only, not to scale)'
    out.append(f'<text x="{L + W / 2}" y="{y + 31}" class="small mid">{esc(foot)}</text>')
    defs = '<defs>' + ''.join(f'<marker id="a{i}" viewBox="0 0 8 8" refX="{x}" refY="4" markerWidth="7" markerHeight="7"><path d="{p}" fill="none" stroke="#333"/></marker>'
                              for i, x, p in ((0, 1, 'M7 1L1 4L7 7'), (1, 7, 'M1 1L7 4L1 7'))) + '</defs>'
    return f'<svg class="drawing" viewBox="0 10 {L + W + 14} {y + 28}">{defs}{"".join(out)}</svg>'


# ---------------------------------------------------------------- plot

LINES = ('#2f65a7', '#b03a3a', '#2b7a63', '#a06a1c', '#6b4c9a', '#444444')


def ticks(lo, hi, log):
    if log:
        out = [10.0 ** e for e in range(math.floor(lo), math.ceil(hi) + 1) if lo - 1e-9 <= e <= hi + 1e-9]
        return [(math.log10(t), f'{t:g}') for t in out]
    step = nice_step(hi - lo)
    first = math.ceil(lo / step - 1e-9)
    return [(k * step, f'{round(k * step, 12):g}') for k in range(first, math.floor(hi / step + 1e-9) + 1)]


def csv_points(path, columns):
    a, b = columns
    out = []
    for row in csv.reader(line.replace('\t', ',') if ',' not in line else line for line in path.read_text(encoding='utf-8').splitlines()):
        row = row if len(row) > 1 else row[0].split() if row else []
        try:
            out.append((float(row[a - 1]), float(row[b - 1])))
        except (ValueError, IndexError):
            continue                                                                # a heading line
    if not out:
        raise Bad(f'{path}: no numbers in columns {a} and {b}')
    return out


def plot(d, dirs=(Path('.'),)):
    lx, ly = 'x' in d.get('log', ''), 'y' in d.get('log', '')
    curves = []
    for k in d.get('line', []):
        if 'csv' in k:
            file = next((q / k['csv'] for q in dirs if (q / k['csv']).exists()), None)
            if not file:
                raise Bad(f'{d["title"]!r}: {k["csv"]} is not there')
            pts = csv_points(file, k.get('columns', [1, 2]))
        else:
            pts = [(num(a, 'points'), num(b, 'points')) for a, b in k.get('points', [])]
        pts = [(math.log10(a) if lx else a, math.log10(b) if ly else b) for a, b in pts if (a > 0 or not lx) and (b > 0 or not ly)]
        if len(pts) < 2:
            raise Bad(f'{d["title"]!r}: a line needs at least two points')
        if len(pts) > 1200:                                                         # keep the lowest and highest of each stretch
            n = len(pts) // 500 + 1
            pts = [p for i in range(0, len(pts), n) for p in sorted({min(pts[i:i + n], key=lambda q: q[1]), max(pts[i:i + n], key=lambda q: q[1])})]
        curves.append((str(k.get('name', '')), pts))
    if not curves or not d.get('x') or not d.get('y'):
        raise Bad(f'{d["title"]!r}: needs x and y (what and unit) and at least one [[line]]')
    limits = [(math.log10(num(k['at'], 'limits')) if ly else num(k['at'], 'limits'), k['text']) for k in d.get('limits', [])]
    xs = [a for _, pts in curves for a, _ in pts]
    ys = [b for _, pts in curves for _, b in pts] + [a for a, _ in limits]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    if 'yrange' in d:
        y0, y1 = (math.log10(v) if ly else v for v in d['yrange'])
    else:
        pad = (y1 - y0 or abs(y1) or 1) * 0.06
        y0, y1 = (0 if y0 == 0 else y0 - pad), y1 + pad
    if x1 <= x0 or y1 <= y0:
        raise Bad(f'{d["title"]!r}: the axes have no length')
    L, T, W, H = 62, 26, 600, 230
    X = lambda v: L + (v - x0) / (x1 - x0) * W  # noqa: E731
    Y = lambda v: T + H - (min(max(v, y0), y1) - y0) / (y1 - y0) * H  # noqa: E731
    out = [f'<rect x="{L}" y="{T}" width="{W}" height="{H}" fill="none" stroke="#888"/>']
    for v, t in ticks(x0, x1, lx):
        out.append(f'<line x1="{X(v):.1f}" x2="{X(v):.1f}" y1="{T}" y2="{T + H}" class="mark"/><text x="{X(v):.1f}" y="{T + H + 14}" class="small mid">{t}</text>')
    for v, t in ticks(y0, y1, ly):
        out.append(f'<line x1="{L}" x2="{L + W}" y1="{Y(v):.1f}" y2="{Y(v):.1f}" class="mark"/><text x="{L - 6}" y="{Y(v) + 3:.1f}" class="small end">{t}</text>')
    for v, t in limits:
        out.append(f'<line x1="{L}" x2="{L + W}" y1="{Y(v):.1f}" y2="{Y(v):.1f}" class="level"/><text x="{L + W - 4}" y="{Y(v) - 4:.1f}" class="small end">{esc(t)}</text>')
    at = L
    for i, (name, pts) in enumerate(curves):
        c = LINES[i % len(LINES)]
        dash = ' stroke-dasharray="6 3"' if i % 2 else ''
        out.append(f'<polyline fill="none" stroke="{c}" stroke-width="1.6"{dash} points="' + ' '.join(f'{X(a):.1f},{Y(b):.1f}' for a, b in pts) + '"/>')
        if name:
            out.append(f'<line x1="{at}" x2="{at + 20}" y1="{T - 12}" y2="{T - 12}" stroke="{c}" stroke-width="1.8"{dash}/><text x="{at + 25}" y="{T - 8}" class="small">{esc(name)}</text>')
            at += 40 + 5.6 * len(name)
    out.append(f'<text x="{L + W / 2}" y="{T + H + 30}" class="small mid">{esc(d["x"])}</text><text transform="translate(14 {T + H / 2}) rotate(-90)" class="small mid">{esc(d["y"])}</text>')
    return f'<svg class="drawing" viewBox="0 0 {L + W + 14} {T + H + 36}">{"".join(out)}</svg>'


# ---------------------------------------------------------------- flow chart

def flow(d):
    nodes = {}
    for n in d.get('node', []):
        if not n.get('id') or n['id'] in nodes or not n.get('text') or len(n.get('at', [])) != 2:
            raise Bad(f'{d["title"]!r}: every node needs its own id, at = [column, row] and text ({n.get("id", "no id")!r})')
        if n.get('kind', 'step') not in FILL:
            raise Bad(f'{d["title"]!r}: node {n["id"]!r} has kind {n["kind"]!r}: use {", ".join(FILL)}')
        nodes[n['id']] = n
    if len({tuple(n['at']) for n in nodes.values()}) < len(nodes):
        raise Bad(f'{d["title"]!r}: two nodes have the same place')
    for e in d.get('edge', []):
        for k in ('from', 'to'):
            if e.get(k) not in nodes:
                raise Bad(f'{d["title"]!r}: edge {k} {e.get(k)!r} is no node')
    CW, RH, items, index, lines = 34, 11, [], {}, {}
    for i, (key, n) in enumerate(nodes.items()):
        lines[key] = [w for part in str(n['text']).split('\n') for w in st.wrap(part, 25 if n.get('kind') != 'decision' else 20)]
        hh = max(2, round(0.95 * len(lines[key]) + 1)) + (1 if n.get('kind') == 'decision' else 0)
        hw = 11
        pins = {'n': (0, -hh, 90), 's': (0, hh, 270), 'w': (-hw, 0, 180), 'e': (hw, 0, 0)}
        if n.get('kind') != 'decision':
            pins |= {'n2': (4, -hh, 90), 'n3': (-4, -hh, 90), 'w2': (-hw, 1, 180), 'e2': (hw, 1, 0), 's2': (4, hh, 270)}
        core = (-hw + 0.3, -hh + 0.3, hw - 0.3, hh - 0.3)
        it = draw.Item(key, 'node', [{'pins': pins, 'core': core, 'box': (-hw, -hh, hw, hh)}], w=hw, h=hh)
        it.x, it.y = round(CW * n['at'][0]), round(RH * n['at'][1])
        index[key] = i
        items.append(it)
    used, wires = set(), []

    def take(key, order):
        for p in order:
            if p in items[index[key]].v['pins'] and (key, p) not in used:
                used.add((key, p))
                return p
        raise Bad(f'{d["title"]!r}: too many edges at {key!r}')
    order = sorted(d.get('edge', []), key=lambda e: 0 if nodes[e['from']]['at'][0] == nodes[e['to']]['at'][0] and nodes[e['to']]['at'][1] > nodes[e['from']]['at'][1] else 1)
    for e in order:
        (ax, ay), (bx, by) = nodes[e['from']]['at'], nodes[e['to']]['at']
        if ax == bx and by > ay:
            p, q = ['s', 's2', 'e', 'w'], ['n', 'n2', 'n3', 'e']
        elif ax == bx and not any(n['at'][0] == ax and by < n['at'][1] < ay for n in nodes.values()):
            p, q = ['n', 'n2', 'n3', 'w', 'e'], ['s', 's2', 'w', 'e']
        elif ax == bx:
            p, q = ['w', 'w2', 'e', 's2', 's'], ['w', 'w2', 'e', 'n3']
        elif by == ay:
            p, q = (['e', 'e2'], ['w', 'w2', 'n']) if bx > ax else (['w', 'w2'], ['e', 'e2', 'n'])
            p, q = p + ['s'], q + ['n']
        elif by > ay:
            p, q = ['e' if bx > ax else 'w', 's', 's2', 'e2', 'w2'], ['n', 'w' if bx > ax else 'e', 'n2', 'n3', 'w2', 'e2']
        else:
            p, q = ['e' if bx > ax else 'w', 'n', 's', 'e2', 'w2'], ['e' if bx < ax else 'w', 'e2', 'w2', 's', 's2', 'n2']
        wires.append({'net': e, 'ends': [(index[e['from']], take(e['from'], p)), (index[e['to']], take(e['to'], q))]})
    b = draw.union([i.box() for i in items])
    r, loose = draw.route(items, wires) if wires else (None, {})
    if loose:
        e = wires[next(iter(loose))]['net']
        raise Bad(f'{d["title"]!r}: no way to draw {e["from"]!r} to {e["to"]!r}: move the nodes apart')
    K = 7.0
    out, xs, ys = [], [b[0], b[2]], [b[1], b[3]]
    for g in d.get('group', []):
        missing = [n for n in g.get('nodes', []) if n not in nodes]
        if missing or not g.get('nodes'):
            raise Bad(f'{d["title"]!r}: group {g.get("text")!r} names no node, or {missing}')
        q = draw.union([items[index[n]].box() for n in g['nodes']])
        out.append(f'<rect x="{(q[0] - 2.5) * K}" y="{(q[1] - 3.4) * K}" width="{(q[2] - q[0] + 5) * K}" height="{(q[3] - q[1] + 5) * K}" rx="6" class="group"/>'
                   f'<text x="{(q[0] - 1.7) * K}" y="{(q[1] - 1.5) * K}" class="grouptext">{esc(g["text"])}</text>')
        xs += [q[0] - 2.5, q[2] + 2.5]
        ys += [q[1] - 3.4, q[3] + 1.6]
    for k, w in enumerate(wires):
        e = w['net']
        a, z = (items[i].pin(p) for i, p in w['ends'])
        segs, _ = r.segments(k)
        near = {}
        for p, q in segs:
            near.setdefault(p, []).append(q)
            near.setdefault(q, []).append(p)
        way, prev = [a[:2]], None
        while way[-1] != z[:2]:
            step = next(q for q in near[way[-1]] if q != prev)
            prev = way[-1]
            way.append(step)
        xs += [p[0] for p in way]
        ys += [p[1] for p in way]
        out.append(f'<polyline fill="none" class="edge"{" stroke-dasharray=" + chr(34) + "4 3" + chr(34) if e.get("dashed") else ""} marker-end="url(#ar)" points="' + ' '.join(f'{x * K:.1f},{y * K:.1f}' for x, y in way) + '"/>')
        if e.get('text'):
            ux, uy = draw.DIRS[a[2]]
            out.append(f'<text x="{(a[0] + 1.0 * ux + (0.8 if uy else 0)) * K:.1f}" y="{(a[1] + 1.8 * uy - (0.6 if ux else 0)) * K:.1f}" class="small{" end" if ux < 0 else ""}">{esc(e["text"])}</text>')
    for key, n in nodes.items():
        it, kind = items[index[key]], n.get('kind', 'step')
        x, y, w, h = it.x * K, it.y * K, it.w * K, it.h * K
        line = COLOURS.get(kind, '#555')
        if kind == 'decision':
            out.append(f'<polygon points="{x - w},{y} {x},{y - h} {x + w},{y} {x},{y + h}" fill="#fff" stroke="{line}"/>')
        else:
            out.append(f'<rect x="{x - w}" y="{y - h}" width="{2 * w}" height="{2 * h}" rx="{12 if kind == "wait" else 4}" fill="{FILL[kind]}" stroke="{line}"/>')
        for i, t in enumerate(lines[key]):
            out.append(f'<text x="{x}" y="{y + 4 + 13 * (i - (len(lines[key]) - 1) / 2):.1f}" class="mid node">{esc(t)}</text>')
    x0, y0, x1, y1 = (min(xs) - 1.5) * K, (min(ys) - 1.5) * K, (max(xs) + 1.5) * K, (max(ys) + 1.5) * K
    kinds = [k for k in ('firmware', 'hardware', 'fault', 'wait') if any(n.get('kind') == k for n in nodes.values())]
    names = {'firmware': 'firmware acts', 'hardware': 'hardware acts by itself', 'fault': 'fault handling', 'wait': 'waiting'}
    key = ''.join(f'<span class="key" style="background:{FILL[k]};border-color:{COLOURS.get(k, "#555")}">{names[k]}</span>' for k in kinds)
    return (f'<svg class="drawing flow" style="max-width:{min(100, (x1 - x0) / 7.2):.0f}%" viewBox="{x0:.0f} {y0:.0f} {x1 - x0:.0f} {y1 - y0:.0f}"><defs><marker id="ar" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="7" '
            f'markerHeight="7" orient="auto"><path d="M0 0L8 4L0 8z" fill="#444"/></marker></defs>{"".join(out)}</svg><div class="keys">{key}</div>')


# ---------------------------------------------------------------- sheets

EVERYWHERE = (-1e9, -1e9, 1e9, 1e9)


def drawn_box(tree, area=EVERYWHERE):
    """The part of a sheet that holds the circuit, mm: symbols, wires and labels; not titles and notes. area: only what stands in it."""
    libs = {s[1]: s for s in st.kids(st.kids(tree, 'lib_symbols')[0], 'symbol')} if st.kids(tree, 'lib_symbols') else {}
    xs, ys = [], []

    def add(x, y, a=0.0, b=0.0):
        xs.extend((float(x) - a, float(x) + a))
        ys.extend((float(y) - b, float(y) + b))
    def here(at):
        return area[0] <= float(at[1]) < area[2] and area[1] <= float(at[2]) < area[3]
    for s in st.kids(tree, 'symbol'):
        if not here(st.kids(s, 'at')[0]):
            continue
        at, sym = st.kids(s, 'at')[0], libs.get(st.kids(s, 'lib_id')[0][1])
        unit = int(st.kids(s, 'unit')[0][1]) if st.kids(s, 'unit') else 1
        x0, x1, y0, y1 = st.extent(sym, unit) if sym and not st.kids(sym, 'extends') else (-3, 3, -3, 3)
        for px, py in ((x0, y0), (x1, y1)):
            x, y = draw.turn(px, py, float(at[3]) if len(at) > 3 else 0, bool(st.kids(s, 'mirror')))
            add(float(at[1]) + x, float(at[2]) + y)
        for p in st.kids(s, 'property'):
            if p[1] in ('Reference', 'Value', 'Package', 'Stack', 'Stack value', 'Pins') and 'hide' not in st.dump(p):
                q = st.kids(p, 'at')[0]
                add(q[1], q[2], 1.1 * len(p[2]) if p[1] != 'Reference' else 2, 1)
    for w in st.kids(tree, 'wire'):
        for p in st.kids(st.kids(w, 'pts')[0], 'xy'):
            if here(p):
                add(p[1], p[2])
    notes = {}                                                # "to U5, fig. J" beside an arrow
    for g in st.kids(tree, 'text'):
        if re.match(r'(to|from) ', g[1]) and here(st.kids(g, 'at')[0]):
            y = round(float(st.kids(g, 'at')[0][2]), 1)
            notes[y] = max(notes.get(y, 0), len(g[1]))
    for k in ('global_label', 'label', 'hierarchical_label'):
        for g in st.kids(tree, k):
            at = st.kids(g, 'at')[0]
            if not here(at):
                continue
            wide = max(1.1 * len(g[1]) + 5, 8 + 1.1 * len(g[1]) + 1.0 * notes.get(round(float(at[2]), 1), 0) if k == 'global_label' else 0)
            add(float(at[1]) + (wide / 2 if float(at[3]) < 180 else -wide / 2), at[2], wide / 2, 3)
    return (min(xs) - 3, min(ys) - 3, max(xs) + 3, max(ys) + 3) if xs else None


def figures_on(tree):
    """[(title, area)] of the figures on a sheet, in columns, read down, then across; a drawing without figure titles is one figure."""
    at = [(*map(float, st.kids(x, 'at')[0][1:3]), re.sub(r'^Figure [A-Z]+: ', '', x[1])) for x in st.kids(tree, 'text') if re.match(r'Figure [A-Z]+: ', x[1])]
    cols = []
    for x, y, title in sorted(at):
        if not cols or x - cols[-1][0] > 25:                  # a title that somebody moved a little stays in its column
            cols.append((x, []))
        cols[-1][1].append((y, title))
    out = []
    for i, (x, col) in enumerate(cols):
        left, right = x - 4 if i else -1e9, cols[i + 1][0] - 4 if i + 1 < len(cols) else 1e9
        col.sort()
        for (y, title), end in zip(col, [q[0] for q in col[1:]] + [1e9]):
            out.append((title, (left, y, right, end)))
    return out or [(None, EVERYWHERE)]


def sheet_files(root):
    """{sheet name: file} of a KiCad schematic; the first page itself under its own name."""
    tree = st.parse(root.read_text(encoding='utf-8'))
    out = {}
    for s in st.kids(tree, 'sheet'):
        p = {q[1]: q[2] for q in st.kids(s, 'property')}
        out[p.get('Sheetname', p.get('Sheet name', ''))] = root.parent / p.get('Sheetfile', p.get('Sheet file', ''))
    return out


def kicad_svgs(root):
    """{figure name: svg text cut to the circuit}; under the sheet name if the sheet has no figure titles"""
    cli = os.environ.get('KICAD_CLI') or shutil.which('kicad-cli')
    if not cli:
        raise Bad('kicad-cli is not installed: the sheets cannot be drawn into the document')
    out = {}
    with tempfile.TemporaryDirectory() as tmp:
        p = subprocess.run([cli, 'sch', 'export', 'svg', '--exclude-drawing-sheet', '--no-background-color', '-o', tmp, str(root)], capture_output=True, text=True)
        files = {f.stem: f for f in Path(tmp).glob('*.svg')}
        if not files:
            raise Bad(f'KiCad exported no sheet from {root}: {p.stderr.strip()[:300]}')
        for name, file in {**sheet_files(root), root.stem: root}.items():
            stem = root.stem if file == root else f'{root.stem}-{name}'
            svg = files.get(stem) or next((f for s, f in files.items() if re.sub(r'\W', '', s) == re.sub(r'\W', '', stem)), None)
            if not svg or not file.exists():
                continue
            whole, tree = svg.read_text(encoding='utf-8'), st.parse(file.read_text(encoding='utf-8'))
            whole = whole[whole.index('<svg'):]
            m = re.search(r'viewBox="([\d.\s-]+)"', whole)
            for a, c in INK.items():
                whole = re.sub(re.escape(a), c, whole, flags=re.I)
            whole = re.sub(r'<(title|desc)>.*?</\1>', '', whole, flags=re.S)
            whole = re.sub(r'<text[^>]*opacity="0"[^>]*>.*?</text>', '', whole, flags=re.S)
            whole = re.sub(r'(\d+\.\d\d)\d+', r'\1', whole)
            for title, area in figures_on(tree) if file != root else [(None, EVERYWHERE)]:         # the first page only lists them
                text, box = whole, drawn_box(tree, area)
                if box and m:
                    w, h = map(float, m[1].split()[2:])
                    x0, y0, x1, y1 = max(0, box[0], area[0]), max(0, box[1], area[1] + 3), min(w, box[2], area[2]), min(h, box[3])
                    head = f'<svg class="sheet" xmlns="http://www.w3.org/2000/svg" viewBox="{x0:.2f} {y0:.2f} {x1 - x0:.2f} {y1 - y0:.2f}" style="width:{min(100, (x1 - x0) / 1.7):.0f}%; max-height:{min(205, max(80, 0.75 * (y1 - y0))):.0f}mm">'
                    text = head + text[text.index('>') + 1:]
                out[title or name] = text
    return out


def fit(figs, page=258.0, wide=182.0, least=0.5):
    """Figures of one sheet at one scale, as large as the page they share allows; left as they are if that is below `least`. Heights in mm, text estimated."""
    if len(figs) < 2:
        return figs
    text, size = 14.0 + 10 * (len(figs) - 1), []
    for f in figs:
        art = re.search(r'<svg class="sheet".*?viewBox="[\d.-]+ [\d.-]+ ([\d.]+) ([\d.]+)" style="width:(\d+)%', f)
        w, h, share = map(float, art.groups()) if art else (1, 0, 0)
        size.append((h, wide * share / 100 / w))                                                     # height on the sheet, scale at full width
        said = re.sub(r'<svg.*?</svg>', '', f, flags=re.S)
        lines = [re.sub(r'<[^>]+>', '', x) for x in re.findall(r'<(?:p|li)\b[^>]*>.*?</(?:p|li)>', said, flags=re.S)]
        text += 14 + 5.2 * sum(1 + len(x) // 110 for x in lines)
    scale = next((k / 100 for k in range(110, int(100 * least) - 1, -1) if sum(h * min(k / 100, most) for h, most in size) <= page - text), None)
    if not scale:
        return figs
    return [re.sub(r'(<svg class="sheet"[^>]*max-height:)\d+mm', lambda m: f'{m[1]}{h * min(scale, most):.0f}mm', f, count=1) for f, (h, most) in zip(figs, size)]


# ---------------------------------------------------------------- the document

class Doc:
    def __init__(self, path, root):
        self.path, self.root = Path(path), Path(root)
        self.front, lines = read_source(path)
        self.body = blocks(lines)
        self.fails, self.look, self.table, self.old = [], [], None, None
        con = self.front.get('connections')
        if con:
            try:
                self.table = st.load_table(self.root / con)
            except st.Bad as e:
                raise Bad(str(e))
        prev = self.front.get('previous')
        if prev and con:
            p = self.root / prev
            p = p if p.suffix == '.toml' else p / con
            if p.exists():
                self.old = st.load_table(p)
            else:
                self.fails.append(f'Previous: {p} is not there')
        self.sch = self.root / self.front['schematic'] if self.front.get('schematic') else None
        self.blocks = st.blocks_of(self.table) if self.table else {}
        self.pages = st.pages_of(self.table) if self.table else {}
        self.letters = st.figures_of(self.table) if self.table else {}

    def page_of(self, name):
        """The sheet with this name, or the one that holds the block with this name."""
        return name if name in self.pages else next((p for p, group in self.pages.items() if name in group), None)

    def changed(self, block):
        """What differs in one block since the previous revision; None if there is no previous one."""
        if not self.old:
            return None
        a = {r: p for r, p in self.old['parts'].items() if p.get('block', 'Circuit') == block}
        b = {r: p for r, p in self.table['parts'].items() if p.get('block', 'Circuit') == block}
        skip = {'at', 'rot', 'mirror', 'source', 'compact', 'left', 'right', 'top', 'bottom'}
        slim = lambda p: {k: v for k, v in p.items() if k not in skip}  # noqa: E731
        return sorted([r for r in a.keys() | b.keys() if r not in a or r not in b or slim(a[r]) != slim(b[r])], key=kn.ref_key)

    def calls(self, name):
        return [v for k, v in self.body if k == 'call' and v[0] == name]

    def check(self):
        heads = [(i, lv, t) for i, (k, v) in enumerate(self.body) if k == 'head' for lv, t in [v]]
        for need, words in SECTIONS.items():
            at = next((i for i, _, t in heads if re.search(words, t, re.I)), None)
            if at is None:
                self.fails.append(f'no section on "{need}": add it, or the heading with "Not applicable: <why>"')
                continue
            level = self.body[at][1][0]
            end = next((i for i, lv, _ in heads if i > at and lv <= level), len(self.body))
            if not any(k != 'head' for k, _ in self.body[at + 1:end]):
                self.fails.append(f'section "{self.body[at][1][1]}" is empty')
        for key in ('title', 'design revision', 'connections', 'schematic'):
            if not self.front.get(key):
                self.fails.append(f'the front block has no "{key.capitalize()}:" line')
        asked = {v[1]: self.page_of(v[1]) for v in self.calls('sheet')}
        shown = {b for p in (self.pages if self.calls('sheets') else asked.values()) for b in self.pages.get(p, ())}
        for name in self.blocks:
            if name not in shown:
                self.fails.append(f'the sheet of block {name!r} is not in the document')
            if not self.table.get('blocks', {}).get(name, {}).get('notes'):
                self.fails.append(f'block {name!r} has no notes: [blocks."{name}"] notes = [...] in {self.front["connections"]}')
        for name in [n for n, p in asked.items() if p is None]:
            self.fails.append(f'{{{{sheet: {name}}}}}: no such block or sheet')
        first = next((i for i, (k, v) in enumerate(self.body) if k == 'call' and v[0] in ('sheets', 'sheet')), None)
        early = [t for i, lv, t in heads if first is not None and i < first and lv == 1 and not re.search(SECTIONS['Overview'] + '|schematic|circuit|figures', t, re.I)]
        if early:
            self.look.append(f'before the schematic: {", ".join(early)}. A reader wants the overview, then the figures; the rest goes behind them')
        fences = [v for k, v in self.body if k == 'fence']
        for kind, text in fences:
            if kind in ('timing', 'flow', 'plot'):
                try:
                    self.drawing(kind, text)
                except Bad as e:
                    self.fails.append(str(e))
        if not any(k == 'timing' for k, _ in fences):
            self.look.append('no timing diagram: right only for a board where nothing happens in an order')
        for k, v in self.body:
            if k == 'image':
                if not v[1]:
                    self.fails.append(f'image {v[2]}: no "| basis: ..." in its caption')
                if not (self.path.parent / v[2]).exists() and not (self.root / v[2]).exists():
                    self.fails.append(f'image {v[2]} is not there')
            if k == 'text' and re.search(r'<[a-z][^>]*>|\bTBD\b(?!.*owner)', v, re.I) or k == 'table' and any(re.search(r'<[a-z][^>]*>', c) for r in v for c in r):
                self.fails.append(f'left from the template, or a TBD without an owner: "{(v if k == "text" else " | ".join(v[-1]))[:70]}"')
        if self.table and self.calls('bom'):
            try:
                self.look += [f'parts list: {x}' for x in self.bom_differs()]
            except Bad as e:
                self.fails.append(str(e))
        if self.table and self.sch and not self.sch.exists():
            self.fails.append(f'{self.sch} is not there')
        return self.fails

    def drawing(self, kind, text):
        d = fence(kind, text)
        try:
            return d, plot(d, (self.path.parent, self.root)) if kind == 'plot' else (timing if kind == 'timing' else flow)(d)
        except (KeyError, TypeError, ValueError) as e:
            raise Bad(f'{d["title"]!r}: {type(e).__name__} {e}: compare it with the example in sch_doc.py')

    def figure(self, inner, title='', basis=''):
        head = f'<div class="ftitle">{esc(title)}</div>' if title else ''
        foot = f'<div class="basis">Basis: {esc(basis)}</div>' if basis else ''
        return f'<figure>{head}{inner}{foot}</figure>'

    def drawn(self, name, svgs, head):
        """One figure: title, purpose, drawing, notes."""
        info = self.table.get('blocks', {}).get(name, {})
        diff = self.changed(name)
        state = '' if diff is None else f'<span class="same">unchanged since {esc(Path(self.front["previous"]).name)}</span>' if not diff else \
            f'<span class="diff">changed since {esc(Path(self.front["previous"]).name)}: {esc(", ".join(diff[:12]))}{" ..." if len(diff) > 12 else ""}</span>'
        art = svgs.get(name) or '<div class="missing">not drawn</div>'
        notes = ''.join(f'<li>{inline(x)}</li>' for x in info.get('notes', []))
        why = f'<p>{inline(info["purpose"])}</p>' if info.get('purpose') else ''
        return f'<{head}>Figure {self.letters[name]}: {esc(plain(name, self.blocks))} {state}</{head}>{why}<figure>{art}</figure>' + (f'<ul class="notes">{notes}</ul>' if notes else '')

    def sheet(self, page, svgs, n):
        group = self.pages[page]
        if len(group) == 1:
            return f'<section class="sheetpage" id="s{n}">{self.drawn(group[0], svgs, "h2")}</section>'
        parts = fit([self.drawn(b, svgs, 'h3') for b in group])
        return f'<section class="sheetpage" id="s{n}"><h2>Sheet {n}: {esc(plain(page, self.pages))}</h2>' + ''.join(f'<div class="fig">{x}</div>' for x in parts) + '</section>'

    def connectors(self):
        out = []
        where = {n: v for n, v in st.table_nets(self.table).items()}
        for ref, p in sorted(self.table['parts'].items(), key=lambda x: kn.ref_key(x[0])):
            if not CONNECTOR.match(ref):
                continue
            rows, same = '', {}
            for pin, net in p['pins'].items():
                same.setdefault('' if st.NC.match(net) else net, []).append(pin)
            for net, pins in same.items():
                far = [x for x in where.get(net, []) if not x.startswith(ref + '.')]
                to = '' if not net else 'supply or return' if draw.is_power(net, self.table.get('board', {})) else ', '.join(far[:4]) + (f' and {len(far) - 4} more' if len(far) > 4 else '')
                rows += f'<tr><td>{esc(", ".join(pins))}</td><td>{esc(net or "not connected")}</td><td>{esc(to)}</td></tr>'
            out.append(f'<h3>{esc(ref)}: {esc(p.get("value", ""))} <small>{esc(p.get("mpn", ""))}</small></h3><table><tr><th>Pins</th><th>Net</th><th>Goes to</th></tr>{rows}</table>')
        return ''.join(out)

    def buying(self):
        """{ref: {mpn, spec, price, basis}} from the project's bom.csv, or nothing if there is none."""
        named = self.front.get('bom')
        file = self.root / (named or 'bom.csv')
        if not file.exists():
            if named:
                raise Bad(f'BOM: {file} is not there')
            return {}
        rows = list(csv.reader(io.StringIO(file.read_text(encoding='utf-8-sig'))))
        if not rows:
            return {}
        head = [h.strip() for h in rows[0]]
        find = lambda want: next((i for i, h in enumerate(head) if re.fullmatch(want, h.replace('_', ' '), re.I)), None)  # noqa: E731
        ref = next((i for i, h in enumerate(head) if h.lower() in [n.lower() for n in lc.COLS['ref']]), None)
        mpn = next((i for i, h in enumerate(head) if h.lower() in [n.lower() for n in lc.COLS['mpn']]), None)
        spec, price, basis = find('spec(ification)?s?'), find(r'unit( price| cost)?\W*([A-Z]{3})?\W*|price( each)?\W*([A-Z]{3})?\W*'), find('price (basis|source)')
        if ref is None:
            raise Bad(f'{file}: no column with the references')
        money = re.search(r'\b(USD|EUR|CAD|GBP|CNY|JPY|CHF|AUD|INR)\b', head[price].replace('_', ' ').upper()) if price is not None else None
        out = {}
        for row in rows[1:]:
            get = lambda i: row[i].strip() if i is not None and i < len(row) else ''  # noqa: E731, B023
            for one in lc.expand_refs(get(ref)):
                out[one] = {'mpn': get(mpn), 'spec': get(spec), 'price': get(price) + (f' {money[1]}' if money and get(price) else ''), 'basis': get(basis)}
        return out

    def bom_differs(self):
        """Parts whose number in bom.csv is not the one in the table, and parts that bom.csv does not have."""
        bought = self.buying()
        parts = {r: str(p.get('mpn', '')) for r, p in self.table['parts'].items()}
        wrong = [f'{r} is {parts[r]} in the table and {b["mpn"]} in the BOM' for r, b in bought.items() if parts.get(r) and b['mpn'] and b['mpn'] != parts[r]]
        gone = [r for r in parts if bought and r not in bought and not kn.VIRTUAL_REF.match(r)]
        return wrong + ([f'not in the BOM: {", ".join(gone[:8])}{" ..." if len(gone) > 8 else ""}'] if gone else [])

    def bom(self):
        comps = {r: {'ref': r, 'value': str(p.get('value', '')), 'mpn': str(p.get('mpn', '')), 'manufacturer': p.get('manufacturer', ''), 'footprint': p.get('footprint', ''),
                     'dnp': bool(p.get('dnp')), 'rating': str(p.get('rating', '')), 'description': ''} for r, p in self.table['parts'].items()}
        rows = list(csv.reader(io.StringIO(kn.bom_csv(comps))))
        bought = self.buying()
        for title, key in (('Specification', 'spec'), ('Unit price', 'price'), ('Price basis', 'basis')):
            if any(b[key] for b in bought.values()):
                rows[0].append(title)
                for r in rows[1:]:
                    r.append(' / '.join(dict.fromkeys(bought[x][key] for x in r[0].split(',') if bought.get(x, {}).get(key))))
        if 'Specification' in rows[0]:                                              # it says more than these do
            for i, h in enumerate(rows[0]):
                if h == 'Rating':
                    for r in rows[1:]:
                        r[i] = ''
        keep = [i for i, h in enumerate(rows[0]) if any(r[i] for r in rows[1:])]
        cell = lambda r, i: esc(draw.short_package(r[i]) if 'ootprint' in rows[0][i] else r[i].replace(',', ', ') if rows[0][i] == 'Reference' else r[i])  # noqa: E731
        return '<table class="bom"><tr>' + ''.join(f'<th>{esc(rows[0][i])}</th>' for i in keep) + '</tr>' + \
            ''.join('<tr>' + ''.join(f'<td>{cell(r, i)}</td>' for i in keep) + '</tr>' for r in rows[1:]) + '</table>'

    def render(self):
        svgs = kicad_svgs(self.sch) if self.sch and (self.calls('sheets') or self.calls('sheet')) else {}
        number = {p: i + 2 for i, p in enumerate(self.pages)}
        out, toc, hid = [], [], 0
        for kind, v in self.body:
            if kind == 'head':
                hid += 1
                lv, text = v
                out.append(f'<h{lv} id="h{hid}">{inline(text)}</h{lv}>')
                if lv < 3:
                    toc.append((lv, f'h{hid}', text))
            elif kind == 'text':
                out.append(f'<p>{inline(v)}</p>')
            elif kind == 'list':
                tag = 'ol' if v[0] else 'ul'
                out.append(f'<{tag}>' + ''.join(f'<li>{inline(x)}</li>' for x in v[1]) + f'</{tag}>')
            elif kind == 'table':
                out.append('<table><tr>' + ''.join(f'<th>{inline(c)}</th>' for c in v[0]) + '</tr>' + ''.join('<tr>' + ''.join(f'<td>{inline(c)}</td>' for c in r) + '</tr>' for r in v[1:]) + '</table>')
            elif kind == 'image':
                p = self.path.parent / v[2]
                p = p if p.exists() else self.root / v[2]
                if not p.exists():
                    raise Bad(f'image {v[2]} is not there')
                mime = mimetypes.guess_type(p.name)[0] or 'image/png'
                out.append(self.figure(f'<img src="data:{mime};base64,{base64.b64encode(p.read_bytes()).decode()}" alt="{esc(v[0])}">', v[0], v[1]))
            elif kind == 'fence':
                if v[0] in ('timing', 'flow', 'plot'):
                    d, art = self.drawing(*v)
                    out.append(self.figure(art, d['title'], d['basis']))
                else:
                    out.append(f'<pre>{esc(v[1])}</pre>')
            elif kind == 'call':
                name, arg = v
                if name == 'contents':
                    out.append('<!--toc-->')
                elif name in ('sheet', 'sheets', 'connectors', 'bom') and not self.table:
                    raise Bad(f'{{{{{name}}}}} needs a "Connections:" line in the front block')
                elif name in ('sheet', 'sheets'):
                    for p in self.pages if name == 'sheets' else [self.page_of(arg)]:
                        if p is None:
                            raise Bad(f'{{{{sheet: {arg}}}}}: no such block or sheet; there are {", ".join(self.pages)}')
                        out.append(self.sheet(p, svgs, number[p]))
                        figs = [self.letters[b] for b in self.pages[p]]
                        toc.append((2, f's{number[p]}', f'Figure {figs[0]}: {plain(p, self.pages)}' if len(figs) == 1 else f'Figures {figs[0]} to {figs[-1]}: {plain(p, self.pages)}'))
                elif name in ('connectors', 'bom'):
                    out.append(getattr(self, name)())
                else:
                    raise Bad(f'{{{{{name}}}}} is not known')
        f = self.front
        title = f.get('title', self.path.stem)
        rows = ''.join(f'<tr><td>{esc(k.capitalize())}</td><td>{esc(x)}</td></tr>' for k, x in f.items() if k != 'title')
        listing = '<nav>' + ''.join(f'<a class="l{lv}" href="#{i}">{inline(t)}</a>' for lv, i, t in toc) + '</nav>'
        foot = f"{title}, rev {f.get('design revision', '-')}"
        body = ''.join(out).replace('<!--toc-->', listing)
        body = re.sub(r'(<table[^>]*>)(<tr>(?:<th>.*?</th>)+</tr>)', r'\1<thead>\2</thead>', body)              # repeated on every page
        return (f'<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>{esc(title)}: schematic</title><style>{CSS.replace("@FOOT@", foot.replace(chr(34), chr(39)))}</style></head><body>'
                f'<header><h1 class="cover">{esc(title)}</h1><table class="front">{rows}</table></header>{body}</body></html>')


CSS = '''
@page { size: A4; margin: 16mm 14mm 18mm; @bottom-left { content: "@FOOT@"; font: 8pt sans-serif; color: #777 } @bottom-right { content: "Page " counter(page); font: 8pt sans-serif; color: #777 } }
* { box-sizing: border-box } body { font: 10pt/1.45 "Helvetica Neue", Arial, "Liberation Sans", sans-serif; color: #222; max-width: 190mm; margin: 0 auto; padding: 12px }
h1 { font-size: 13pt; color: #fff; background: #35582f; padding: 5px 10px; margin: 26px 0 10px; break-after: avoid; text-transform: uppercase; letter-spacing: .03em }
h1.cover { background: none; color: #222; font-size: 24pt; padding: 0; text-transform: none; letter-spacing: 0; margin-top: 0 }
h2 { font-size: 11.5pt; color: #23604f; background: #e6f2ee; padding: 4px 9px; margin: 18px 0 8px; break-after: avoid } h3 { font-size: 10.5pt; color: #23604f; margin: 14px 0 5px; break-after: avoid }
h3 small, .same { color: #777; font-weight: normal } .same, .diff { font-size: 8.5pt; font-weight: normal; float: right; margin-top: 2px } .diff { color: #a2512d }
p { margin: 6px 0 } table { border-collapse: collapse; width: 100%; margin: 8px 0; font-size: 9pt } th { background: #f1ede3; text-align: left } th, td { border: 1px solid #cfcabd; padding: 4px 7px; vertical-align: top }
tr { break-inside: avoid } .front { width: auto; margin: 6px 0 14px } .front td { border: 0; padding: 1px 14px 1px 0 } .front td:first-child { color: #777 } .bom td { font-size: 8pt; overflow-wrap: anywhere }
figure { margin: 8px 0; break-inside: avoid; text-align: center } .ftitle { font-weight: bold; text-align: left; margin-bottom: 4px } .basis { font-size: 8.5pt; color: #666; text-align: left; margin-top: 3px }
svg.sheet, svg.drawing, figure img { max-width: 100%; max-height: 205mm; height: auto } .fig { break-inside: avoid } .fig + .fig { margin-top: 8mm; border-top: 1px solid #cfcabd; padding-top: 2mm } .sheetpage { break-before: page } h1:has(+ .sheetpage), .sheetpage + h1 { break-before: page; margin-top: 0 } h1 + .sheetpage { break-before: avoid } .notes { font-size: 9.5pt; margin: 6px 0; padding-left: 18px }
svg text { font-family: "Helvetica Neue", Arial, "Liberation Sans", sans-serif } svg.drawing { width: 100% } .drawing .name { font-size: 11px; font-weight: bold; text-anchor: end } .drawing .small { font-size: 9.5px; fill: #444; paint-order: stroke; stroke: #fff; stroke-width: 3px } .drawing .phase { font-size: 9.5px; fill: #444; text-anchor: middle }
.mid { text-anchor: middle } .end { text-anchor: end } .drawing .node { font-size: 11px; fill: #222 } .axis { stroke: #888; stroke-width: 1 } .mark { stroke: #ddd } .level { stroke: #888; stroke-dasharray: 3 3; stroke-width: .8 } .span { stroke: #333; fill: none }
.edge { stroke: #444; stroke-width: 1.2 } .group { fill: #f8f8f5; stroke: #dcdcd4 } .grouptext { font-size: 11px; font-weight: bold; fill: #444 } .keys { text-align: left; margin-top: 4px } .key { font-size: 8.5pt; border: 1px solid; border-radius: 4px; padding: 1px 7px; margin-right: 6px }
nav a { display: block; color: #222; text-decoration: none; padding: 1px 0 } nav .l2 { padding-left: 16px; color: #555 } nav .l1 { font-weight: bold; margin-top: 5px } code { font-size: 9pt; background: #f4f3ee; padding: 0 3px } pre { background: #f4f3ee; padding: 8px; font-size: 8.5pt; white-space: pre-wrap } .tag { color: #999; font-size: 7.5pt } .missing { border: 1px dashed #b03a3a; padding: 20px; color: #b03a3a }
'''


def browser():
    for c in [os.environ.get('CHROME'), *map(shutil.which, CHROMES), *CHROME_FILES]:
        if c and Path(c).is_file():
            return c
    return None


def to_pdf(page, pdf):
    exe = browser()
    if not exe:
        return False
    with tempfile.TemporaryDirectory() as tmp:
        root = ['--no-sandbox'] if hasattr(os, 'geteuid') and os.geteuid() == 0 else []
        subprocess.run([exe, '--headless', *root, '--disable-gpu', f'--user-data-dir={tmp}', '--no-pdf-header-footer', f'--print-to-pdf={pdf.resolve()}', page.resolve().as_uri()],
                       capture_output=True, timeout=180)
    return pdf.exists()


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('cmd', choices=['check', 'build'])
    ap.add_argument('source')
    ap.add_argument('--root', default='.', help='project folder: paths in the front block start here')
    ap.add_argument('-o', '--out')
    ap.add_argument('--no-pdf', action='store_true')
    a = ap.parse_args(argv)
    try:
        doc = Doc(a.source, a.root)
        fails = doc.check()
        for f in fails:
            print(f'FAIL  {f}')
        for k in doc.look:
            print(f'LOOK  {k}')
        print(f'sch_doc: {len(fails)} FAIL, {len(doc.pages)} sheets with {len(doc.blocks)} figures, {sum(k == "fence" for k, _ in doc.body)} drawings')
        if a.cmd == 'check':
            return 1 if fails else 0
        out = Path(a.out) if a.out else Path(a.source).with_suffix('.html')
        text = doc.render()
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text, encoding='utf-8')
        print(f'written: {out}')
        if not a.no_pdf:
            pdf = out.with_suffix('.pdf')
            pdf.unlink(missing_ok=True)
            print(f'written: {pdf}' if to_pdf(out, pdf) else 'no PDF: no Chrome or Chromium found. Open the HTML and print it, or set CHROME')
        return 1 if fails else 0
    except (Bad, st.Bad) as e:
        print(f'sch_doc: {e}', file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
