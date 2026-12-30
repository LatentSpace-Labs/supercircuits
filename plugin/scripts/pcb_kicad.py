"""pcb_kicad.py - the part of pcb_tool.py that runs inside KiCad's own Python (module pcbnew).

pcb_tool.py starts this file with KiCad's Python and passes one job as a JSON file; the answer is written to a
second JSON file. Do not call it by hand. Jobs:

    footprints  outline, pads and silkscreen of each library footprint, unrotated, in mm
    build       a new .kicad_pcb from placements, tracks, zones and texts
    dsn / ses   export for an autorouter, import its result, stitch and fill the zones
    copper      the filled zones, pads, tracks and vias of some nets as polygons
    inspect     what a board holds: parts, texts, tracks, holes, outline

All coordinates are in mm from the board's top left corner, x right, y down, as on the screen.
"""
import json
import math
import os
import sys

import pcbnew as p

ORIGIN = (100.0, 60.0)      # where the board's corner sits on the drawing sheet
SILK = {'top': p.F_SilkS, 'bottom': p.B_SilkS}
FAB = {'top': p.F_Fab, 'bottom': p.B_Fab}


def V(x, y, o=ORIGIN):
    return p.VECTOR2I(p.FromMM(float(x + o[0])), p.FromMM(float(y + o[1])))


def mm(v):
    return round(p.ToMM(v), 4)


def box(bb, o=(0, 0)):
    return [round(p.ToMM(bb.GetLeft()) - o[0], 4), round(p.ToMM(bb.GetTop()) - o[1], 4),
            round(p.ToMM(bb.GetRight()) - o[0], 4), round(p.ToMM(bb.GetBottom()) - o[1], 4)]


def union(boxes):
    boxes = list(boxes)
    if not boxes:
        return None
    return [min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes)]


def is_text(item):
    return item.GetClass() in ('PCB_TEXT', 'FP_TEXT', 'PCB_FIELD', 'PCB_TEXTBOX', 'FP_TEXTBOX')


def load(fpid, libs):
    lib, _, name = fpid.partition(':')
    for d in libs:
        folder = os.path.join(d, lib + '.pretty')
        if os.path.exists(os.path.join(folder, name + '.kicad_mod')):
            f = p.FootprintLoad(folder, name)
            if f:
                f.SetFPID(p.LIB_ID(lib, name))
                return f
    return None


def shape_of(f, o=(0, 0), layers=None):
    """Courtyard, body, pads and silkscreen of a footprint where it stands."""
    top = layers != 'bottom'
    silk, fab, yard = (p.F_SilkS, p.F_Fab, p.F_CrtYd) if top else (p.B_SilkS, p.B_Fab, p.B_CrtYd)
    pads = []
    for d in f.Pads():
        q = d.GetPosition()
        pads.append({'n': d.GetNumber(), 'at': [round(p.ToMM(q.x) - o[0], 4), round(p.ToMM(q.y) - o[1], 4)],
                     'box': box(d.GetBoundingBox(), o), 'round': d.GetShape() in (p.PAD_SHAPE_CIRCLE, p.PAD_SHAPE_OVAL), 'drill': mm(d.GetDrillSize().x),
                     'top': d.IsOnLayer(p.F_Cu) or d.GetDrillSize().x > 0, 'bottom': d.IsOnLayer(p.B_Cu) or d.GetDrillSize().x > 0})
    graphics = [g for g in f.GraphicalItems() if not is_text(g)]
    return {'pads': pads, 'silk': [box(g.GetBoundingBox(), o) for g in graphics if g.GetLayer() == silk],
            'body': union(box(g.GetBoundingBox(), o) for g in graphics if g.GetLayer() == fab),
            'yard': union(box(g.GetBoundingBox(), o) for g in graphics if g.GetLayer() == yard)}


def job_footprints(j):
    out = {}
    for fpid in j['footprints']:
        f = load(fpid, j['libs'])
        out[fpid] = shape_of(f) if f else None
    return out


def style(item, height, line):
    item.SetTextSize(p.VECTOR2I(p.FromMM(height), p.FromMM(height)))
    item.SetTextThickness(p.FromMM(line))


def flip(f):
    try:
        f.Flip(f.GetPosition(), p.FLIP_DIRECTION_LEFT_RIGHT)
    except AttributeError:          # KiCad 8
        f.Flip(f.GetPosition(), True)


def add_track(b, net, width, layer, a, c):
    t = p.PCB_TRACK(b)
    t.SetStart(V(*a)); t.SetEnd(V(*c)); t.SetWidth(p.FromMM(width)); t.SetLayer(b.GetLayerID(layer)); t.SetNet(net)
    t.SetLocked(True)
    b.Add(t)


def add_via(b, net, at, dia, drill, locked=True):
    v = p.PCB_VIA(b)
    v.SetPosition(V(*at)); v.SetWidth(p.FromMM(dia)); v.SetDrill(p.FromMM(drill)); v.SetNet(net); v.SetLocked(locked)
    b.Add(v)


def add_zone(b, z, nets):
    a = p.ZONE(b)
    layers = p.LSET()
    for name in z['layers']:
        layers.AddLayer(b.GetLayerID(name))
    a.SetLayerSet(layers)
    a.Outline().NewOutline()
    for x, y in z['points']:
        a.Outline().Append(V(x, y))
    a.SetZoneName(z['name'])
    if z.get('net'):
        a.SetNet(nets[z['net']])
        a.SetAssignedPriority(z['priority'])
        a.SetLocalClearance(p.FromMM(z['gap']))
        a.SetMinThickness(p.FromMM(z['min']))
        a.SetThermalReliefGap(p.FromMM(z['gap']))
        a.SetThermalReliefSpokeWidth(p.FromMM(z['spoke']))
        a.SetPadConnection(p.ZONE_CONNECTION_FULL if z['solid'] else p.ZONE_CONNECTION_THERMAL)
        a.SetIslandRemovalMode(p.ISLAND_REMOVAL_MODE_ALWAYS)
    else:
        a.SetIsRuleArea(True)
        a.SetDoNotAllowTracks(z['tracks']); a.SetDoNotAllowVias(z.get('vias', z['tracks']))
        try:
            a.SetDoNotAllowZoneFills(z['zones'])
        except AttributeError:      # KiCad 8
            a.SetDoNotAllowCopperPour(z['zones'])
        a.SetDoNotAllowPads(False); a.SetDoNotAllowFootprints(z.get('parts', False))
    b.Add(a)


def job_build(j):
    b = p.CreateEmptyBoard()
    b.SetFileName(j['out'])
    b.SetCopperLayerCount(j['layers'])
    b.GetDesignSettings().SetBoardThickness(p.FromMM(j['thickness']))
    b.GetDesignSettings().SetAuxOrigin(V(*j['aux']))
    tb = b.GetTitleBlock()
    tb.SetTitle(j['title']); tb.SetRevision(j['rev']); tb.SetDate(j['date'])
    nets = {}
    for name in j['nets']:
        nets[name] = p.NETINFO_ITEM(b, name)
        b.Add(nets[name])
    for part in j['parts']:
        f = load(part['footprint'], j['libs'])
        f.SetReference(part['ref']); f.SetValue(part['value'])
        if part.get('path'):
            f.SetPath(p.KIID_PATH(part['path']))
            f.SetSheetname(part['sheetname']); f.SetSheetfile(part['sheetfile'])
            for k, v in part['fields'].items():
                f.SetField(k, v)
                q = f.GetField(k) if hasattr(f, 'GetField') else f.GetFieldByName(k)
                q.SetVisible(False); q.SetLayer(p.F_Fab)
            f.SetExcludedFromBOM(not part['in_bom'])
        else:
            f.SetAttributes(p.FP_BOARD_ONLY | p.FP_EXCLUDE_FROM_BOM | p.FP_EXCLUDE_FROM_POS_FILES)
        if part.get('dnp'):
            f.SetDNP(True)
        b.Add(f)
        f.SetPosition(V(*part['at']))
        f.SetOrientationDegrees(part['rot'])
        for d in f.Pads():
            n = part['pads'].get(d.GetNumber())
            if n:
                d.SetNet(nets[n])
        if part['side'] == 'bottom':
            flip(f)
        f.SetLocked(bool(part.get('locked')))
        r = f.Reference()
        if part.get('text'):
            t = part['text']
            r.SetPosition(V(*t['at'])); r.SetTextAngleDegrees(t['rot']); r.SetKeepUpright(True)
            style(r, t['height'], t['line'])
            r.SetHorizJustify(p.GR_TEXT_H_ALIGN_CENTER); r.SetVertJustify(p.GR_TEXT_V_ALIGN_CENTER)
            r.SetLayer(SILK[part['side']]); r.SetVisible(True)
        else:
            r.SetLayer(FAB[part['side']])
            r.SetVisible(bool(part.get('path')))
    pts = j['outline']
    for a, c in zip(pts, pts[1:] + pts[:1]):
        s = p.PCB_SHAPE(b, p.SHAPE_T_SEGMENT)
        s.SetStart(V(*a)); s.SetEnd(V(*c)); s.SetLayer(p.Edge_Cuts); s.SetWidth(p.FromMM(0.1))
        b.Add(s)
    for t in j['tracks']:
        add_track(b, nets[t['net']], t['width'], t['layer'], t['a'], t['b'])
    for v in j['vias']:
        add_via(b, nets[v['net']], v['at'], v['dia'], v['drill'])
    for z in j['zones']:
        add_zone(b, z, nets)
    for t in j['texts']:
        o = p.PCB_TEXT(b)
        o.SetText(t['text']); o.SetPosition(V(*t['at'])); o.SetTextAngleDegrees(t['rot'])
        o.SetLayer(SILK[t['side']]); style(o, t['height'], t['line'])
        o.SetHorizJustify(p.GR_TEXT_H_ALIGN_CENTER); o.SetVertJustify(p.GR_TEXT_V_ALIGN_CENTER)
        o.SetMirrored(t['side'] == 'bottom')
        b.Add(o)
    b.BuildConnectivity()
    p.ZONE_FILLER(b).Fill(b.Zones())
    p.SaveBoard(j['out'], b, True)
    return {'parts': len(j['parts'])}


def job_dsn(j):
    b = p.LoadBoard(j['board'])
    if j.get('tracks'):
        nets = {n.GetNetname(): n for n in b.GetNetInfo().NetsByNetcode().values()}
        for t in j['tracks']:
            add_track(b, nets[t['net']], t['width'], t['layer'], t['a'], t['b'])
        p.SaveBoard(j['board'], b, True)
    return {'ok': bool(p.ExportSpecctraDSN(b, j['dsn']))}


def job_copper(j):
    b = p.LoadBoard(j['board'])
    e = b.GetBoardEdgesBoundingBox()
    o = (p.ToMM(e.GetLeft()) + 0.05, p.ToMM(e.GetTop()) + 0.05)
    stack = [(n, b.GetLayerName(n)) for n in b.GetEnabledLayers().CuStack()]
    want = set(j['nets']) if j.get('nets') else None

    def ours(item):
        return want is None or item.GetNetname() in want

    def at(q):
        return [round(p.ToMM(q.x) - o[0], 4), round(p.ToMM(q.y) - o[1], 4)]

    def rings(poly):
        return [[[at(line.CPoint(k)) for k in range(line.PointCount())]
                 for line in [poly.Outline(n)] + [poly.Hole(n, h) for h in range(poly.HoleCount(n))]] for n in range(poly.OutlineCount())]
    pads, tracks, vias, zones = [], [], [], []
    for f in b.GetFootprints():
        for d in f.Pads():
            if not ours(d):
                continue
            shapes = {}
            for n, name in stack:
                if d.IsOnLayer(n):
                    poly = p.SHAPE_POLY_SET()
                    d.TransformShapeToPolygon(poly, n, 0, p.FromMM(0.01), p.ERROR_INSIDE)
                    shapes[name] = rings(poly)
            pads.append({'ref': f.GetReference(), 'n': d.GetNumber(), 'net': d.GetNetname(), 'at': at(d.GetPosition()), 'box': box(d.GetBoundingBox(), o),
                         'drill': mm(d.GetDrillSize().x), 'shapes': shapes})
    for t in b.GetTracks():
        if not ours(t):
            continue
        if t.GetClass() == 'PCB_VIA':
            wide = t.GetWidth(p.F_Cu) if hasattr(p, 'PADSTACK') else t.GetWidth()
            vias.append({'net': t.GetNetname(), 'at': at(t.GetPosition()), 'dia': mm(wide), 'drill': mm(t.GetDrillValue()), 'layers': [name for n, name in stack if t.IsOnLayer(n)]})
        else:
            tracks.append({'net': t.GetNetname(), 'layer': b.GetLayerName(t.GetLayer()), 'a': at(t.GetStart()), 'b': at(t.GetEnd()), 'width': mm(t.GetWidth())})
    for z in b.Zones():
        if not z.GetIsRuleArea() and ours(z):
            zones += [{'net': z.GetNetname(), 'name': z.GetZoneName(), 'layer': name, 'polygons': rings(z.GetFilledPolysList(n))} for n, name in stack if z.IsOnLayer(n)]
    return {'layers': [name for _, name in stack], 'pads': pads, 'tracks': tracks, 'vias': vias, 'zones': zones}


def seg_distance(q, a, c):
    dx, dy = c[0] - a[0], c[1] - a[1]
    n = dx * dx + dy * dy
    t = 0 if n == 0 else max(0, min(1, ((q[0] - a[0]) * dx + (q[1] - a[1]) * dy) / n))
    return math.hypot(q[0] - a[0] - t * dx, q[1] - a[1] - t * dy)


def copper_of(zone):
    layers = zone.GetLayerSet()
    return set(layers.CuStack() if hasattr(layers, 'CuStack') else layers.Seq())


def stitch(b, s, nets):
    """Vias on a grid between two zones of one net, wherever they clear everything else."""
    net, r, gap = nets[s['net']], s['dia'] / 2, s['gap']
    tracks, spots = [], []
    for t in b.GetTracks():
        a, c = t.GetStart(), t.GetEnd()
        w = p.ToMM(t.GetWidth(p.F_Cu) if t.GetClass() == 'PCB_VIA' and hasattr(p, 'PADSTACK') else t.GetWidth())
        tracks.append(((p.ToMM(a.x), p.ToMM(a.y)), (p.ToMM(c.x), p.ToMM(c.y)), w / 2, t.GetNetname() == s['net'], t.GetClass() == 'PCB_VIA'))
    for d in b.GetPads():
        spots.append(box(d.GetBoundingBox()))
    texts = [box(t.GetBoundingBox()) for t in b.GetDrawings() if is_text(t)] + [box(f.Reference().GetBoundingBox()) for f in b.GetFootprints()]
    zones = [z for z in b.Zones() if not z.GetIsRuleArea() and z.GetNetname() == s['net']]
    foreign = [z for z in b.Zones() if z.GetIsRuleArea() or z.GetNetname() != s['net']]
    made = 0
    x0, y0, x1, y1 = s['box']
    ny, nx = int((y1 - y0) / s['pitch']) + 1, int((x1 - x0) / s['pitch']) + 1
    for iy in range(ny):
        for ix in range(nx):
            at = (x0 + ix * s['pitch'], y0 + iy * s['pitch'])
            q = (at[0] + ORIGIN[0], at[1] + ORIGIN[1])
            pt = V(*at)
            hold = r + s['edge']
            ring = [V(at[0] + hold * math.cos(k * math.pi / 4), at[1] + hold * math.sin(k * math.pi / 4)) for k in range(8)]
            layers = set()
            for z in zones:
                if all(z.Outline().Contains(c) for c in ring):
                    layers |= copper_of(z)
            over = [z for z in foreign if any(z.Outline().Contains(c) for c in ring + [pt])]
            for z in over:          # another net's zone takes this one's place there
                layers -= copper_of(z)
            if len(layers) < 2 or any(z.GetIsRuleArea() for z in over):
                continue
            if any(seg_distance(q, a, c) < w + r + (0.3 if own and not via else gap if not via else 1.0) for a, c, w, own, via in tracks):
                continue
            pad = r + gap + 0.1
            if any(bx[0] - pad < q[0] < bx[2] + pad and bx[1] - pad < q[1] < bx[3] + pad for bx in spots + texts):
                continue
            add_via(b, net, at, s['dia'], s['drill'], locked=False)
            made += 1
    return made


def job_ses(j):
    b = p.LoadBoard(j['board'])
    ok = bool(p.ImportSpecctraSES(b, j['ses'])) if j.get('ses') else True
    nets = {n.GetNetname(): n for n in b.GetNetInfo().NetsByNetcode().values()}
    made = sum(stitch(b, s, nets) for s in j['stitch'])
    p.ZONE_FILLER(b).Fill(b.Zones())
    p.SaveBoard(j['board'], b, True)
    return {'ok': ok, 'stitched': made}


def text_info(t, o):
    try:
        height, line = mm(t.GetTextHeight()), mm(t.GetTextThickness())
    except AttributeError:
        height, line = 0, 0
    return {'text': t.GetShownText(False) if hasattr(t, 'GetShownText') else t.GetText(), 'height': height, 'line': line,
            'box': box(t.GetBoundingBox(), o), 'side': 'top' if t.GetLayer() == p.F_SilkS else 'bottom'}


def job_inspect(j):
    b = p.LoadBoard(j['board'])
    e = b.GetBoardEdgesBoundingBox()
    o = (p.ToMM(e.GetLeft()) + 0.05, p.ToMM(e.GetTop()) + 0.05)      # the outline is drawn 0.1 mm wide
    parts = {}
    for f in b.GetFootprints():
        side = 'bottom' if f.IsFlipped() else 'top'
        r, q = f.Reference(), f.GetPosition()
        d = shape_of(f, o, side)
        for a, src in zip(d['pads'], f.Pads()):
            a['net'] = src.GetNetname()
        d.update(at=[round(p.ToMM(q.x) - o[0], 4), round(p.ToMM(q.y) - o[1], 4)], rot=f.GetOrientationDegrees(), side=side,
                 value=f.GetValue(), footprint=f.GetFPIDAsString(), dnp=f.IsDNP(),
                 board_only=bool(f.GetAttributes() & p.FP_BOARD_ONLY),
                 ref_text=text_info(r, o) if r.IsVisible() and r.GetLayer() in (p.F_SilkS, p.B_SilkS) else None,
                 texts=[text_info(g, o) for g in f.GraphicalItems() if is_text(g) and g.GetLayer() in (p.F_SilkS, p.B_SilkS)])
        parts[f.GetReference()] = d
    tracks, vias = [], []
    for t in b.GetTracks():
        a, c = t.GetStart(), t.GetEnd()
        if t.GetClass() == 'PCB_VIA':
            vias.append({'net': t.GetNetname(), 'at': [round(p.ToMM(a.x) - o[0], 4), round(p.ToMM(a.y) - o[1], 4)], 'drill': mm(t.GetDrillValue())})
        else:
            tracks.append({'net': t.GetNetname(), 'layer': b.GetLayerName(t.GetLayer()), 'width': mm(t.GetWidth()), 'length': mm(t.GetLength()),
                           'a': [round(p.ToMM(a.x) - o[0], 4), round(p.ToMM(a.y) - o[1], 4)],
                           'b': [round(p.ToMM(c.x) - o[0], 4), round(p.ToMM(c.y) - o[1], 4)]})
    return {'size': [round(p.ToMM(e.GetWidth()) - 0.1, 3), round(p.ToMM(e.GetHeight()) - 0.1, 3)], 'layers': b.GetCopperLayerCount(),
            'parts': parts, 'tracks': tracks, 'vias': vias,
            'zones': [{'net': z.GetNetname(), 'area': round(z.GetFilledArea() / 1e12, 1)} for z in b.Zones() if not z.GetIsRuleArea()],
            'texts': [text_info(t, o) for t in b.GetDrawings() if is_text(t) and t.GetLayer() in (p.F_SilkS, p.B_SilkS)]}


def job_spacing(j):
    """Copper distances between nets, for every pair a rule speaks about: the closest place of each pair that is too close."""
    b = p.LoadBoard(j['board'])
    stack = list(b.GetEnabledLayers().CuStack())
    items = {layer: [] for layer in stack}
    for layer in stack:
        for f in b.GetFootprints():
            for d in f.Pads():
                if d.IsOnLayer(layer):
                    items[layer].append((d.GetNetname(), d.GetEffectiveShape(layer), d.GetBoundingBox(), f'{f.GetReference()}.{d.GetNumber()}'))
        for t in b.GetTracks():
            if t.IsOnLayer(layer):
                items[layer].append((t.GetNetname(), t.GetEffectiveShape(layer), t.GetBoundingBox(), 'track' if t.GetClass() != 'PCB_VIA' else 'via'))
        for z in b.Zones():
            if not z.GetIsRuleArea() and z.IsOnLayer(layer):
                items[layer].append((z.GetNetname(), z.GetEffectiveShape(layer), z.GetBoundingBox(), 'zone'))
    worst = {}

    def distance(one, two, most):
        if not one.Collide(two, most):
            return None
        lo, hi = 0, most
        if one.Collide(two, 0):
            return 0.0
        while hi - lo > 10000:
            m = (lo + hi) // 2
            lo, hi = (lo, m) if one.Collide(two, m) else (m, hi)
        return p.ToMM(hi)

    def keep(rule, one, two, need, have, layer, own=False):
        key = (rule, own, *sorted((one[0], two[0])))
        if key not in worst or have - need < worst[key]['have'] - worst[key]['need']:
            worst[key] = {'rule': rule, 'a': f'{one[0]} ({one[3]})', 'b': f'{two[0]} ({two[3]})' if two[3] else two[0], 'need': need, 'have': have, 'layer': layer, 'own': own}
    edge = p.SHAPE_POLY_SET()
    try:
        b.GetBoardPolygonOutlines(edge, True)
    except TypeError:                                   # KiCad 8 and 9
        b.GetBoardPolygonOutlines(edge)
    for r in j['rules']:
        volts, one_side, other = r.get('volts'), set(r.get('a', ())), set(r.get('b', ()))
        for n, layer in enumerate(stack):
            name = b.GetLayerName(layer)
            hot = [i for i in items[layer] if (i[0] in volts if volts is not None else i[0] in one_side)]
            for one in hot:
                for two in items[layer]:
                    if one[0] == two[0] or (volts is None and two[0] not in other):
                        continue
                    if volts is None:
                        need = r['mm']
                    else:
                        dv = abs(volts[one[0]] - volts.get(two[0], 0))
                        if dv < r['from']:
                            continue
                        need = r['base'] + r['per_kv'] * dv / 1000
                    big = p.BOX2I(one[2].GetPosition(), one[2].GetSize())
                    big.Inflate(p.FromMM(need))
                    if not big.Intersects(two[2]):
                        continue
                    have = distance(one[1], two[1], p.FromMM(need))
                    if have is not None and have < need - 0.015:
                        keep(r['name'], one, two, need, have, name, '.' in one[3] and one[3].split('.')[0] == two[3].split('.')[0])
                if r.get('edge'):
                    for k in range(edge.OutlineCount()):
                        line = edge.Outline(k)
                        near = [distance(one[1], line.CSegment(m), p.FromMM(r['edge'])) for m in range(line.SegmentCount())]
                        have = min((x for x in near if x is not None), default=None)
                        if have is not None and have < r['edge'] - 0.015:
                            keep(r['name'], one, ('the board edge', None, None, ''), r['edge'], have, name)
                if r.get('over') and n + 1 < len(stack) or r.get('over') and n:
                    for near in stack[max(0, n - 1):n] + stack[n + 1:n + 2]:
                        for two in items[near]:
                            dv = abs(volts[one[0]] - volts.get(two[0], 0))
                            if dv > r['over'] and one[2].Intersects(two[2]) and one[1].Collide(two[1], 0) and one[3].split('.')[0] != two[3].split('.')[0]:
                                keep(r['name'] + ' (through the board)', one, two, p.ToMM(b.GetDesignSettings().GetBoardThickness()), 0.0, f'{name} and {b.GetLayerName(near)}')
    return {'found': sorted(worst.values(), key=lambda q: q['have'] - q['need'])}


def main():
    with open(sys.argv[1], encoding='utf-8') as fh:
        j = json.load(fh)
    if j['job'] == 'version':
        r = {'version': p.GetBuildVersion()}
    else:
        r = globals()['job_' + j['job']](j)
    with open(sys.argv[2], 'w', encoding='utf-8') as fh:
        json.dump(r, fh)
    sys.stdout.flush()
    os._exit(0)     # pcbnew can crash while Python shuts down, after the work is saved


if __name__ == '__main__':
    main()
