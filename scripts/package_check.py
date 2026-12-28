#!/usr/bin/env python3
"""package_check.py - read the files that go to the fab and the assembler, and compare them with the board and the parts list.

    python3 package_check.py fab/rev-B [--board hw/board.kicad_pcb] [--bom bom.csv] [--json]

release_check.py runs the same rows on the folder given with --package. What it looks at:
  files      a Gerber or drill file that is empty, cut off or something else FAILs
  layers     both outer copper layers with something drawn, both masks, the outline; as many copper layers as the board
  outline    the size drawn in the outline file against the board's edge
  drill      the number of holes against the vias and drilled pads of the board
  bom        the parts and part numbers against the project's parts list, and the parts against the board
  placement  every fitted part that the board places by machine is in it, and nothing that is not fitted
Without a board or a parts list to compare with, that row is UNVERIFIED. It does not judge what the copper looks like: open the
files in a viewer or the fab's preview, and count.
Exit codes: 0 all PASS, 1 any FAIL, 2 bad input, 3 only UNVERIFIED rows left. Python 3.11+, standard library only.
"""
import argparse
import csv
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ledger_check  # noqa: E402
import worksheet  # noqa: E402
from kicad_netlist import VIRTUAL_REF, parse_sexpr  # noqa: E402

GERBER = re.compile(r'\.(gbr|gtl|gbl|gto|gbo|gts|gbs|gtp|gbp|gta|gba|gko|gm\d*|g\d+)$', re.I)
DRILL = re.compile(r'\.(drl|xln|exc)$', re.I)
BOM = re.compile(r'bom.*\.(csv|xlsx?)$', re.I)
PLACEMENT = re.compile(r'(pos|pnp|placement|centroid|xy).*\.(csv|txt)$|\.pos$', re.I)
BY_NAME = [('copper top', r'\.gtl$|F[_.]Cu'), ('copper bottom', r'\.gbl$|B[_.]Cu'), ('copper inner', r'\.g\d+$|In\d+[_.]Cu'), ('mask top', r'\.gts$|F[_.]Mask'),
           ('mask bottom', r'\.gbs$|B[_.]Mask'), ('outline', r'\.(gko|gm1?)$|Edge[_.]Cuts')]
SIZE_TOLERANCE_MM = 0.05


def gerber(path):
    """{'layer', 'bad', 'draws', 'box'}: what the file says it is, what is wrong with it, how much it draws, its extent in mm."""
    text = path.read_text(encoding='utf-8', errors='replace')
    form = re.search(r'%FS[LT][AI]X(\d)(\d)Y\d\d\*%', text)
    bad = 'empty' if not text.strip() else 'not a Gerber file' if not form else 'cut off: no M02 at its end' if not re.search(r'M0[02]\*\s*$', text) else ''
    said = re.search(r'TF\.FileFunction,([^*%\n]+)', text)
    f = said[1].split(',') if said else []
    if f and f[0] in ('Plated', 'NonPlated', 'MixedPlating'):
        layer = 'drill'
    elif f and f[0] == 'Copper':
        layer = {'Top': 'copper top', 'Bot': 'copper bottom'}.get(f[2] if len(f) > 2 else '', 'copper inner')
    elif f:
        layer = {('Soldermask', 'Top'): 'mask top', ('Soldermask', 'Bot'): 'mask bottom'}.get(tuple(f[:2]), 'outline' if f[0] == 'Profile' else 'other')
    else:
        layer = next((name for name, rx in BY_NAME if re.search(rx, path.name, re.I)), 'other')
    xs, ys, draws, flashes = [], [], 0, 0
    if form:
        unit = (25.4 if '%MOIN' in text else 1.0) / 10 ** int(form[2])
        x = y = 0
        for m in re.finditer(r'^(?:G0[123])?(?:X([-+]?\d+))?(?:Y([-+]?\d+))?(?:[IJ][-+]?\d+)*D0?([123])\*', text, re.M):
            old = (x, y)
            x, y = int(m[1] or x), int(m[2] or y)
            if m[3] == '1':
                draws += 1
                xs += [old[0] * unit, x * unit]
                ys += [old[1] * unit, y * unit]
            flashes += m[3] == '3'
    return {'layer': layer, 'bad': bad, 'draws': draws + flashes, 'box': (max(xs) - min(xs), max(ys) - min(ys)) if xs else None}


def excellon(path):
    """(holes, what is wrong). A slot counts as one hole; None if the file routes its slots, so that they cannot be counted this way."""
    text = path.read_text(encoding='utf-8', errors='replace')
    if not re.search(r'^[^;\s]', text, re.M):
        return 0, 'empty'
    if next(ln for ln in text.splitlines() if ln.strip() and not ln.startswith(';')).strip() != 'M48':
        return 0, 'not an Excellon drill file'
    if not re.search(r'^M(30|00)\s*$', text, re.M):
        return 0, 'cut off: no M30 at its end'
    return (None if re.search(r'^M15\b', text, re.M) else len(re.findall(r'^X[-+\d.]+Y|^[XY][-+\d.]+\s*$', text, re.M))), ''


def board(path):
    """Layers, outline, holes and parts of a KiCad board, read from the file itself: no KiCad needed."""
    tree = parse_sexpr(path.read_text(encoding='utf-8'))
    if not tree or tree[0] != 'kicad_pcb':
        raise ValueError(f'{path} is not a KiCad board')
    out = {'copper': 0, 'holes': 0, 'parts': {}, 'box': None}
    xs, ys, sure = [], [], True

    def sub(node, name):
        return next((x for x in node if isinstance(x, list) and x and x[0] == name), None)

    for n in tree:
        if not isinstance(n, list) or not n:
            continue
        if n[0] == 'layers':
            out['copper'] = sum(isinstance(x, list) and len(x) > 1 and x[1].endswith('.Cu') for x in n)
        elif n[0] == 'via':
            out['holes'] += 1
        elif n[0].startswith('gr_') and (sub(n, 'layer') or ['', ''])[1] == 'Edge.Cuts':
            if n[0] in ('gr_line', 'gr_arc', 'gr_rect'):
                for key in ('start', 'mid', 'end'):
                    p = sub(n, key)
                    if p:
                        xs.append(float(p[1]))
                        ys.append(float(p[2]))
            elif n[0] != 'gr_text':
                sure = False
        elif n[0] == 'footprint':
            ref = next((x[2] for x in n if isinstance(x, list) and x[:2] == ['property', 'Reference']), '')
            attr = sub(n, 'attr') or []
            out['holes'] += sum(isinstance(x, list) and x[:1] == ['pad'] and x[2] in ('thru_hole', 'np_thru_hole') for x in n)
            sure = sure and not any(isinstance(x, list) and x and str(x[0]).startswith('fp_') and (sub(x, 'layer') or ['', ''])[1] == 'Edge.Cuts' for x in n)
            if ref and not VIRTUAL_REF.match(ref):
                out['parts'][ref] = {'bom': 'exclude_from_bom' not in attr, 'pos': 'exclude_from_pos_files' not in attr, 'dnp': 'dnp' in attr}
    if xs and sure:
        out['box'] = (max(xs) - min(xs), max(ys) - min(ys))
    return out


def parts_list(path):
    """({ref: part}, first error) of a CSV parts list, read as ledger_check.py reads it."""
    kept, ledger_check.R = ledger_check.R, ledger_check.Report()
    try:
        parts = ledger_check.load_bom(path, ignore_gaps=True)
        errors = [i['message'] for i in ledger_check.R.errors if 'no manufacturer part number' not in i['message']]      # the Ledger line reports those
    except (OSError, UnicodeDecodeError, csv.Error) as e:
        parts, errors = {}, [str(e)]
    finally:
        ledger_check.R = kept
    return parts, errors[0] if errors else '' if parts else 'no parts in it'


def placed(path):
    """The references in a placement file, or None if it has no column of them."""
    lines = [ln for ln in path.read_text(encoding='utf-8-sig', errors='replace').splitlines() if ln.strip()]
    head = next((i for i, ln in enumerate(lines) if re.match(r'\W*(ref|designator)', ln, re.I)), None)
    if head is None:
        return None
    if ',' in lines[head] or ';' in lines[head] or '\t' in lines[head]:
        sep = max(',;\t', key=lines[head].count)
        rows = list(csv.reader(lines[head:], delimiter=sep))
        col = next(i for i, c in enumerate(rows[0]) if re.match(r'\W*(ref|designator)', c, re.I))
        return {r[col].strip() for r in rows[1:] if len(r) > col and r[col].strip()}
    return {ln.split()[0] for ln in lines[head + 1:] if not ln.startswith('#')}


def few(names):
    names = sorted(names, key=lambda r: (re.sub(r'\d+', '', r), int(re.sub(r'\D', '', r) or 0)))
    return ', '.join(names[:8]) + (f' and {len(names) - 8} more' if len(names) > 8 else '')


def check(folder, s, board_file=None, bom_file=None):
    files = [f for f in sorted(folder.rglob('*')) if f.is_file()]
    kinds = {'gerber': GERBER, 'drill': DRILL, 'bom': BOM, 'placement': PLACEMENT}
    got = {k: [f for f in files if rx.search(f.name)] for k, rx in kinds.items()}
    art = {f: gerber(f) for f in got['gerber']}
    drill_art = [f for f, g in art.items() if g['layer'] == 'drill']
    lacks = [k for k in kinds if not got[k] and not (k == 'drill' and drill_art)]
    holes = {f: excellon(f) for f in got['drill']}
    bad = [f'{f.name}: {g["bad"]}' for f, g in art.items() if g['bad']] + [f'{f.name}: {why}' for f, (_, why) in holes.items() if why]
    bad += [f'{f.name}: empty' for f in got['bom'] + got['placement'] if not f.read_bytes().strip()]
    s.row('Package files', f'{len(files)} files', '', 'gerber, drill, bom, placement, all readable', not lacks and not bad,
          '; '.join((['missing: ' + ', '.join(lacks)] if lacks else []) + bad)[:300])
    b = board(board_file) if board_file else None
    no_board = 'the board file to compare with: file in design/board.toml, or one .kicad_pcb in hw/'

    if art:
        by = {}
        for g in art.values():
            by.setdefault(g['layer'], []).append(g['draws'])
        wrong = [f'no {k}' for k in ('copper top', 'copper bottom', 'mask top', 'mask bottom', 'outline') if k not in by]
        wrong += [f'nothing drawn on {k}' for k in ('copper top', 'copper bottom', 'outline') if k in by and not any(by[k])]
        n = sum(len(v) for k, v in by.items() if k.startswith('copper'))
        if b and n != b['copper']:
            wrong.append(f'{n} copper layer(s), the board has {b["copper"]}')
        s.row('Package layers', f'{n} copper', '', f'{b["copper"]} copper, 2 masks, outline' if b else 'as many copper layers as the board', False if wrong else True if b else None,
              '; '.join(wrong) if wrong else '' if b else 'needs ' + no_board)
        boxes = [g['box'] for g in art.values() if g['layer'] == 'outline' and g['box']]
        if boxes:
            w, h = (max(x[i] for x in boxes) for i in (0, 1))
            if b and b['box']:
                s.row('Package outline', f'{w:.2f} x {h:.2f}', 'mm', f'{b["box"][0]:.2f} x {b["box"][1]:.2f} mm on the board',
                      abs(w - b['box'][0]) <= SIZE_TOLERANCE_MM and abs(h - b['box'][1]) <= SIZE_TOLERANCE_MM)
            else:
                s.row('Package outline', f'{w:.2f} x {h:.2f}', 'mm', 'the size of the board', None,
                      'the edge has circles or curves, or parts draw some of it: compare the size by hand' if b else 'needs ' + no_board)
    if holes or drill_art:
        counts = [n for n, _ in holes.values()]
        if None in counts or not holes:
            s.row('Package drill', None, '', 'as many holes as the board', None, 'slots are routed, or the holes are drawn as a Gerber: compare the count by hand')
        else:
            ok = False if not sum(counts) else sum(counts) == b['holes'] if b else None
            s.row('Package drill', sum(counts), 'holes', f'{b["holes"]} on the board' if b else 'as many holes as the board', ok, '' if ok else 'needs ' + no_board if ok is None else
                  'exported from another version of the board, or a file is missing')

    fitted = None
    if got['bom']:
        lists = [f for f in got['bom'] if f.suffix.lower() == '.csv']
        if not lists:
            s.row('Package bom', got['bom'][0].name, '', 'equals the project\'s parts list', None, 'a spreadsheet cannot be read here: export it as CSV too')
        else:
            parts, err = parts_list(lists[0])
            fitted = {r for r, p in parts.items() if not p['dnp']} if not err else None
            wrong, open_, unfitted = [err] if err else [], [], set()
            if not err and bom_file and bom_file.exists():
                own, own_err = parts_list(bom_file)
                if own_err:
                    wrong.append(f'{bom_file.name}: {own_err}')
                else:
                    own_fitted = {r for r, p in own.items() if not p['dnp'] and p['mpn']}        # no part number, nothing to buy: the Ledger line asks why
                    unfitted = set(own) - own_fitted
                    for text, refs in ((f'fitted in {bom_file.name} but not here', own_fitted - fitted), (f'here but not fitted in {bom_file.name}', {r for r in fitted - own_fitted if r not in own or own[r]['dnp']}),
                                       ('another part number', {r for r in fitted & own_fitted if parts[r]['mpn'] != own[r]['mpn']})):
                        if refs:
                            wrong.append(f'{text}: {few(refs)}')
            elif not err:
                open_.append('needs the project\'s parts list to compare with')
            if fitted is not None and b:
                real = {r for r in fitted if not VIRTUAL_REF.match(r)}
                for text, refs in (('not on the board', real - set(b['parts'])),
                                   ('on the board but not in it', {r for r, p in b['parts'].items() if p['bom'] and not p['dnp']} - set(parts) - unfitted)):
                    if refs:
                        wrong.append(f'{text}: {few(refs)}')
            elif fitted is not None:
                open_.append('needs ' + no_board)
            s.row('Package bom', f'{len(parts)} parts', '', 'equals the project\'s parts list and the board', False if wrong else None if open_ else True, '; '.join(wrong or open_)[:300])
    if got['placement']:
        refs = set()
        unread = []
        for f in got['placement']:
            here = placed(f)
            refs |= here or set()
            unread += [f.name] if here is None else []
        wrong = [f'no column of references in {", ".join(unread)}'] if unread else [] if refs else ['no parts in it']
        if refs and fitted is not None:
            extra = {r for r in refs - fitted if not VIRTUAL_REF.match(r)}
            wrong += [f'not fitted by the parts list: {few(extra)}'] if extra else []
        if refs and b and fitted is not None:
            lost = {r for r in fitted if b['parts'].get(r, {}).get('pos')} - refs
            wrong += [f'missing: {few(lost)}'] if lost else []
        s.row('Package placement', f'{len(refs)} parts', '', 'every fitted part that the board places by machine', False if wrong else True if b and fitted is not None else None,
              '; '.join(wrong)[:300] if wrong else '' if b and fitted is not None else 'needs a readable parts list and ' + no_board)
    return files


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('folder')
    ap.add_argument('--board')
    ap.add_argument('--bom')
    ap.add_argument('--json', action='store_true')
    a = ap.parse_args(argv)
    s = worksheet.Sheet()
    try:
        if not Path(a.folder).is_dir():
            raise ValueError(f'{a.folder} is not a folder')
        check(Path(a.folder), s, Path(a.board) if a.board else None, Path(a.bom) if a.bom else None)
    except worksheet.BAD_INPUT as e:
        return worksheet.bad_input('package_check', e)
    text, c = worksheet.render('Fabrication package', 'package_check', a.folder, s, 'none')
    print(worksheet.as_json(s, c) if a.json else text)
    return worksheet.exit_code(c)


if __name__ == '__main__':
    sys.exit(main())
