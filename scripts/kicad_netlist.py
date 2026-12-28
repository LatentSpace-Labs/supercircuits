"""kicad_netlist.py - read a KiCad netlist so reviews and the ledger start from the design data,
not from a retyped BOM.

Get the netlist from the schematic (KiCad 6 or later):
    kicad-cli sch export netlist --format kicadsexpr -o board.net board.kicad_sch
(KiCad 5 "Generate Netlist" .net files also parse.) Other EDA tools: export a BOM CSV with
Reference, Value, Manufacturer Part Number columns and use ledger_check.py on it directly.

    python3 kicad_netlist.py board.net bom  [-o bom.csv]   # grouped BOM in the ledger_check format
                                                           # (test pads, holes, fiducials without an MPN left out)
    python3 kicad_netlist.py board.net nets [-o nets.json] # net -> ["R1.1", "U3.12", ...]
    python3 kicad_netlist.py board.net check [--json]      # netlist lint for reviews

check reports: ERROR duplicate references; ERROR a pin on more than one net (a short); ERROR a
net with one node (unconnected pin or a label typo) unless the net name says NC; WARN a pin
listed twice in a net; WARN a net that joins only pins of one part (floating); WARN fitted parts with no MPN field; WARN power-named
nets (VCC, VDD, +3V3, VBUS...) with fewer than 2 parts; INFO DNP parts and unnamed-net count.
MPN is read from a field named MPN, Manufacturer Part Number, MFR PN, PartNumber or P/N.
Exit codes: 0 clean, 1 errors, 2 bad input. Python 3.11+, standard library only.
"""
import argparse
import csv
import io
import json
import re
import sys
from collections import OrderedDict
from pathlib import Path

MPN_FIELDS = ('mpn', 'manufacturer part number', 'mfr pn', 'mfr. pn', 'partnumber', 'part number', 'p/n', 'mfr_pn')
MFR_FIELDS = ('manufacturer', 'mfr', 'mfr.', 'manufacturer name')
POWER_NET = re.compile(r'(^|/)(\+?\d+V\d*|\+?\d+V|VCC\w*|VDD\w*|VBUS\w*|VIN\w*|VBAT\w*|\+\w+)$', re.I)
NC_NET = re.compile(r'(^|/)(nc|n/c|unconnected)', re.I)
VIRTUAL_REF = re.compile(r'^(#|TP|MH|H|FID|LOGO|G)\d*', re.I)


def tokenize(text):
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        if c in '()':
            yield c
            i += 1
        elif c.isspace():
            i += 1
        elif c == '"':
            j, buf = i + 1, []
            while j < n and text[j] != '"':
                if text[j] == '\\' and j + 1 < n:
                    j += 1
                buf.append(text[j])
                j += 1
            if j >= n:
                raise ValueError('unterminated string')
            yield ('str', ''.join(buf))
            i = j + 1
        else:
            j = i
            while j < n and not text[j].isspace() and text[j] not in '()"':
                j += 1
            yield ('atom', text[i:j])
            i = j


def parse_sexpr(text):
    stack, cur = [], []
    for tok in tokenize(text):
        if tok == '(':
            stack.append(cur)
            cur = []
        elif tok == ')':
            if not stack:
                raise ValueError('unbalanced )')
            done, cur = cur, stack.pop()
            cur.append(done)
        else:
            cur.append(tok[1])
    if stack:
        raise ValueError('unbalanced (')
    if len(cur) != 1:
        raise ValueError('expected one top-level expression')
    return cur[0]


def children(node, name):
    return [c for c in node[1:] if isinstance(c, list) and c and c[0] == name]


def child(node, name):
    c = children(node, name)
    return c[0] if c else None


def scalar(node, name, default=''):
    c = child(node, name)
    return c[1] if c and len(c) > 1 and isinstance(c[1], str) else default


def load(path):
    tree = parse_sexpr(Path(path).read_text(encoding='utf-8'))
    if not tree or tree[0] != 'export':
        raise ValueError('not a KiCad netlist (no (export ...) root)')
    comps, dup = OrderedDict(), []
    for comp in children(child(tree, 'components') or ['components'], 'comp'):
        ref = scalar(comp, 'ref')
        fields = {}
        for f in children(child(comp, 'fields') or ['fields'], 'field'):
            name = scalar(f, 'name')
            val = next((x for x in f[1:] if isinstance(x, str)), '')
            fields[name.lower()] = val
        props = {scalar(p, 'name').lower(): scalar(p, 'value') for p in children(comp, 'property')}
        lib = child(comp, 'libsource')
        desc = (scalar(lib, 'description') if lib else '') or fields.get('description', '') or props.get('description', '')
        dnp = 'dnp' in props or fields.get('dnp', '').lower() in ('1', 'yes', 'true', 'dnp') \
            or bool(re.search(r'\b(dnp|dni)\b', scalar(comp, 'value'), re.I))
        rec = {'ref': ref, 'value': scalar(comp, 'value'), 'footprint': scalar(comp, 'footprint'),
               'mpn': next((fields[k] for k in MPN_FIELDS if fields.get(k)), '') or next((props[k] for k in MPN_FIELDS if props.get(k)), ''),
               'manufacturer': next((fields[k] for k in MFR_FIELDS if fields.get(k)), '') or next((props[k] for k in MFR_FIELDS if props.get(k)), ''),
               'rating': fields.get('rating', '') or props.get('rating', ''), 'description': desc, 'dnp': dnp}
        if ref in comps:
            dup.append(ref)
        comps[ref] = rec
    nets = OrderedDict()
    for net in children(child(tree, 'nets') or ['nets'], 'net'):
        name = scalar(net, 'name') or f"Net-{scalar(net, 'code')}"
        nets[name] = [f"{scalar(nd, 'ref')}.{scalar(nd, 'pin')}" for nd in children(net, 'node')]
    return comps, nets, dup


def ref_key(r):
    m = re.match(r'([A-Za-z#_]+)(\d+)', r)
    return (m.group(1), int(m.group(2))) if m else (r, 0)


def bom_csv(comps):
    groups = OrderedDict()
    for c in sorted(comps.values(), key=lambda c: ref_key(c['ref'])):
        if c['ref'].startswith('#') or (VIRTUAL_REF.match(c['ref']) and not c['mpn']):
            continue                      # power symbols; test pads, holes, fiducials that are board features
        k = (c['value'], c['rating'], c['mpn'], c['manufacturer'], c['footprint'], c['dnp'], c['description'])
        groups.setdefault(k, []).append(c['ref'])
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator='\n')
    w.writerow(['Reference', 'Quantity', 'Value', 'Rating', 'Manufacturer', 'Manufacturer Part Number', 'Footprint', 'Description'])
    for (value, rating, mpn, mfr, fp, dnp, desc), refs in groups.items():
        w.writerow([','.join(refs), len(refs), value + (' DNP' if dnp else ''), rating, mfr, mpn, fp, desc])
    return buf.getvalue()


def check(comps, nets, dup):
    items = []
    for r in sorted(set(dup), key=ref_key):
        items.append(('ERROR', f'duplicate reference {r}'))
    where = {}
    for name, nodes in nets.items():
        for nd in set(nodes):
            where.setdefault(nd, []).append(name)
    for nd, names in sorted(where.items(), key=lambda kv: (ref_key(kv[0].split('.')[0]), kv[0])):
        if len(names) > 1:
            items.append(('ERROR', f'pin {nd} is on {len(names)} nets ({", ".join(names)}): those nets are shorted'))
    for name, nodes in nets.items():
        if len(nodes) != len(set(nodes)):
            items.append(('WARN', f'net {name} lists the same pin twice: check for a stray label or power symbol'))
        parts = {n.split('.')[0] for n in nodes}
        if len(set(nodes)) > 1 and len(parts) == 1 and not POWER_NET.search(name):
            items.append(('WARN', f'net {name} connects only pins of {next(iter(parts))}: floating unless intended'))
    for name, nodes in nets.items():
        if len(nodes) == 1 and not NC_NET.search(name) and not name.startswith('unconnected-'):
            items.append(('ERROR', f'net {name} has one node ({nodes[0]}): unconnected pin or label typo'))
    for c in sorted(comps.values(), key=lambda c: ref_key(c['ref'])):
        if not c['dnp'] and not c['mpn'] and not VIRTUAL_REF.match(c['ref']):
            items.append(('WARN', f"{c['ref']} ({c['value']}) has no MPN field: the BOM cannot be checked or bought"))
    for name, nodes in nets.items():
        parts = {n.split('.')[0] for n in nodes}
        if POWER_NET.search(name) and 1 < len(nodes) and len(parts) < 2:
            items.append(('WARN', f'power net {name} reaches only {", ".join(sorted(parts))}'))
    dnp = [c['ref'] for c in comps.values() if c['dnp']]
    if dnp:
        items.append(('INFO', f'DNP: {", ".join(sorted(dnp, key=ref_key))}'))
    unnamed = sum(1 for n in nets if re.match(r'^(Net-|/?N\$|Net-\()', n))
    items.append(('INFO', f'{len(comps)} parts, {len(nets)} nets ({unnamed} unnamed)'))
    return items


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('netlist')
    ap.add_argument('cmd', choices=['bom', 'nets', 'check'])
    ap.add_argument('-o', '--out')
    ap.add_argument('--json', action='store_true')
    a = ap.parse_args(argv)
    try:
        comps, nets, dup = load(a.netlist)
    except (OSError, ValueError, IndexError) as e:
        print(f'kicad_netlist: bad input: {e}', file=sys.stderr)
        return 2
    if a.cmd == 'check':
        items = check(comps, nets, dup)
        n_err = sum(1 for lv, _ in items if lv == 'ERROR')
        n_warn = sum(1 for lv, _ in items if lv == 'WARN')
        if a.json:
            out = json.dumps({'errors': n_err, 'warnings': n_warn,
                              'items': [{'level': lv, 'message': m} for lv, m in items]}, indent=2)
        else:
            out = '\n'.join(f'{lv:<6} {m}' for lv, m in items) + f'\n{n_err} error(s), {n_warn} warning(s)'
        code = 1 if n_err else 0
    elif a.cmd == 'bom':
        out, code = bom_csv(comps), 0
    else:
        out, code = json.dumps(nets, indent=2), 0
    if a.out:
        Path(a.out).write_text(out if out.endswith('\n') else out + '\n')
        print(f'wrote {a.out}')
    else:
        print(out.rstrip('\n'))
    return code


if __name__ == '__main__':
    sys.exit(main())
