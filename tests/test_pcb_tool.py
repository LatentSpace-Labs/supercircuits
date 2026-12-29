"""Run: python3 -m unittest discover -s tests   (from the repository root)
KiCad is replaced by a stand-in that answers with fixed footprints and plays the built board back, so a fault can be
planted in it. The last class runs the real thing when KiCad 8 or newer is on the machine."""
import contextlib, io, json, math, os, stat, sys, tempfile, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'plugin' / 'scripts'))
import pcb_tool as pt

STAND_IN = r'''#!%s
import json, os, sys
job = json.load(open(sys.argv[2])); answer = {}
def pad(n, x, y, w=1.0, h=1.0, drill=0):
    return {'n': n, 'at': [x, y], 'box': [x - w / 2, y - h / 2, x + w / 2, y + h / 2], 'drill': drill, 'top': True, 'bottom': drill > 0}
R = {'pads': [pad('1', -1, 0), pad('2', 1, 0)], 'silk': [[-.3, -.7, .3, -.6], [-.3, .6, .3, .7]], 'body': [-1, -.6, 1, .6], 'yard': [-1.7, -1, 1.7, 1]}
IC = {'pads': [pad(str(i + 1), -2, i - 1) for i in range(3)] + [pad(str(6 - i), 2, i - 1) for i in range(3)],
      'silk': [[-1, -1.8, 1, -1.7], [-1, 1.7, 1, 1.8], [-3, -1.6, -2.7, -1.3]], 'body': [-1.3, -1.7, 1.3, 1.7], 'yard': [-3.2, -2, 3.2, 2]}
J = {'pads': [pad('1', 0, 0, 2, 2, 1), pad('2', 5, 0, 2, 2, 1)], 'silk': [[-3, -4, 8, -3.9], [-3, 4, 8, 4.1], [-.5, -4.6, .5, -4.2]],
     'body': [-3, -4, 8, 4], 'yard': [-3.5, -4.7, 8.5, 4.6]}
NO_MARK = dict(IC, silk=IC['silk'][:2])
HOLE = {'pads': [pad('', 0, 0, 3.2, 3.2, 3.2)], 'silk': [], 'body': None, 'yard': [-3, -3, 3, 3]}
LIB = {'L:R': R, 'L:IC': IC, 'L:J': J, 'L:NOMARK': NO_MARK, 'L:HOLE': HOLE}
sys.path.insert(0, os.environ['PCB_TOOL_DIR'])
import pcb_tool as pt
if job['job'] == 'version':
    answer = {'version': os.environ.get('FAKE_VERSION', '10.0.9')}
elif job['job'] == 'footprints':
    answer = {k: LIB.get(k) for k in job['footprints']}
elif job['job'] == 'build':
    json.dump(job, open(job['out'], 'w')); answer = {'parts': len(job['parts'])}
elif job['job'] == 'copper':
    answer = json.load(open('copper.json'))
elif job['job'] == 'dsn':
    open(job['dsn'], 'w').write('(pcb)'); answer = {'ok': True}
elif job['job'] == 'ses':
    answer = {'ok': True, 'stitched': 0}
elif job['job'] == 'spacing':
    json.dump(job, open('spacing.json', 'w')); answer = {'found': json.loads(os.environ.get('FAKE_SPACING', '[]'))}
elif job['job'] == 'inspect':
    b = json.load(open(job['board'])); parts = {}
    def text(t, s):
        return {'text': s, 'height': t['height'], 'line': t['line'], 'side': t.get('side', 'top'), 'box': pt.text_box(s, t['at'], t['height'], t['line'], t['rot'])}
    for q in b['parts']:
        s = pt.put(LIB[q['footprint']], q)
        for d in s['pads']:
            d['net'] = q['pads'].get(d['n'], '')
        parts[q['ref']] = {**s, 'at': q['at'], 'rot': q['rot'], 'value': q['value'], 'board_only': not q.get('path'), 'dnp': False, 'texts': [],
                           'ref_text': text(q['text'], q['ref']) if q.get('text') else None}
    x = pt.outline_box(b['outline'])
    answer = {'size': [x[2] - x[0], x[3] - x[1]], 'layers': b['layers'], 'parts': parts, 'vias': [], 'texts': [text(t, t['text']) for t in b['texts']],
              'tracks': [dict(t, length=((t['a'][0] - t['b'][0]) ** 2 + (t['a'][1] - t['b'][1]) ** 2) ** .5) for t in b['tracks']],
              'zones': [{'net': z.get('net'), 'area': 100} for z in b['zones'] if z.get('net')]}
json.dump(answer, open(sys.argv[3], 'w'))
''' % sys.executable
CLI = r'''#!%s
import json, os, sys
if sys.argv[1] == 'version':
    print(os.environ.get('FAKE_VERSION', '10.0.9'))
else:
    json.dump(json.loads(os.environ.get('FAKE_DRC', '{}')), open(sys.argv[sys.argv.index('-o') + 1], 'w'))
''' % sys.executable

PARTS = {'J1': 'L:J', 'U1': 'L:IC', 'R1': 'L:R', 'R2': 'L:R', 'R3': 'L:R'}
NETS = {'+12V': ['J1.1', 'U1.1', 'R1.1'], 'GND': ['J1.2', 'U1.2', 'R2.2'], 'A': ['U1.3', 'R1.2', 'R3.1'], 'B': ['U1.4', 'R2.1', 'R3.2']}
TABLE = '''
[board]
file = "hw/b.kicad_pcb"
netlist = "hw/b.net"
title = "Demo"
rev = "A"
date = "2026-12"
outline = [50, 40]
layers = 2
holes = [ { at = [4, 4], footprint = "L:HOLE", clear = 7 } ]
[fab]
source = "https://fab.example read 2026-12-24"
track = 0.15
gap = 0.15
via = 0.6
drill = 0.3
ring = 0.13
edge = 0.3
hole_to_hole = 0.5
silk_line = 0.15
silk_height = 1.0
silk_gap = 0.15
[classes.Default]
track = 0.25
gap = 0.2
via = 0.8
drill = 0.4
[classes.Power]
nets = ["+12V"]
track = 0.8
gap = 0.2
amps = 1.0
[place]
J1 = { edge = "left", along = 22, rot = 270 }
[[region]]
name = "Main"
box = [15, 8, 45, 32]
parts = ["U1", "R1", "R2", "R3"]
[[near]]
part = "R1"
pin = "U1.3"
max_mm = 6
why = "LC-1"
[[zone]]
net = "GND"
layers = ["F.Cu", "B.Cu"]
[labels]
J1 = { 1 = "+12V", 2 = "GND" }
'''


def netlist(nets=NETS, parts=PARTS):
    comps = ''.join(f'(comp (ref "{r}") (value "v") (footprint "{f}") (sheetpath (names "/") (tstamps "/")) (tstamps "id-{r}"))' for r, f in parts.items())
    body = ''.join('(net (code "1") (name "%s") %s)' % (n, ''.join('(node (ref "%s") (pin "%s"))' % tuple(q.split('.')) for q in v)) for n, v in nets.items())
    return f'(export (version "E") (components {comps}) (nets {body}))'


class Case(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        old = os.getcwd()
        self.addCleanup(os.chdir, old)
        os.chdir(self.tmp.name)
        for d in ('hw', 'design'):
            Path(d).mkdir()
        for name, text in (('py', STAND_IN), ('cli', CLI)):
            Path(name).write_text(text)
            Path(name).chmod(0o755)
        env = {'KICAD_PYTHON': str(Path('py').resolve()), 'KICAD_CLI': str(Path('cli').resolve()), 'PCB_TOOL_DIR': str(pt.HERE)}
        saved = dict(os.environ)
        os.environ.update(env)
        self.addCleanup(lambda: (os.environ.clear(), os.environ.update(saved)))
        Path('hw/b.net').write_text(netlist())
        self.table(TABLE)

    def table(self, text):
        Path('design/board.toml').write_text(text)

    def run_(self, *a):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = pt.main([a[0], 'design/board.toml', *a[1:]])
        return code, out.getvalue()

    def swap(self, old, new):
        self.assertIn(old, TABLE)
        self.table(TABLE.replace(old, new))

    def board(self, change=None):
        p = Path('hw/b.kicad_pcb')
        b = json.loads(p.read_text())
        if change:
            change(b)
            p.write_text(json.dumps(b))
        return b


class Lint(Case):
    def test_good_table(self):
        self.assertEqual(self.run_('lint')[0], 0, self.run_('lint')[1])

    def test_each_fault_is_named(self):
        for old, new, words in (
                ('track = 0.25', 'track = 0.1', 'below the fab limit'),
                ('via = 0.8\ndrill = 0.4', 'via = 0.6\ndrill = 0.4', 'annular ring'),
                ('track = 0.8', 'track = 0.2', 'IPC-2221 asks'),
                ('"R2", "R3"]', '"R2"]', 'R3 is in the netlist but has no place'),
                ('"R3"]', '"R3", "R9"]', 'R9 is placed but is not in the netlist'),
                ('"R3"]', '"R3", "J1"]', 'J1 is placed twice'),
                ('box = [15, 8, 45, 32]', 'box = [15, 8, 55, 32]', 'inside the outline'),
                ('box = [15, 8, 45, 32]', 'box = [15, 8, 27, 15]', 'nothing can be routed'),
                ('along = 22', 'along = 7', 'courtyards overlap'),
                ('J1 = { edge = "left", along = 22, rot = 270 }', 'J1 = { at = [0, 22] }', 'outside the board'),
                ('J1 = { 1 = "+12V", 2 = "GND" }', '', 'no [labels]'),
                ('nets = ["+12V"]', 'nets = ["+13V"]', '+13V is not in the netlist')):
            with self.subTest(words):
                self.swap(old, new)
                code, out = self.run_('lint')
                self.assertEqual(code, 1, out)
                self.assertIn(words, out)

    def test_assumed_limits_stay_unverified(self):
        self.swap('ring = 0.13', 'ring = 0.13\nassumed = ["ring"]')
        for cmd in ('lint', 'build', 'check'):
            out = self.run_(cmd)[1]
            if cmd != 'build':
                self.assertIn('fab limit ring = 0.13 mm is assumed', out)
        self.swap('ring = 0.13', 'ring = 0.13\nassumed = ["rings"]')
        self.assertEqual(self.run_('lint')[0], 2)

    def test_pins_are_given_on_the_board_once_placed(self):
        out = self.run_('sizes', '--pins')[1]
        self.assertRegex(out, r'J1 .*\n\s+on the board: 1@4\.\d+,19\.5=\+12V')
        self.assertRegex(out, r'U1 .*\n\s+from its origin: 1@-2,-1=\+12V')

    def test_unknown_section_missing_key_and_bad_pin(self):
        for old, new, words in (('[labels]', '[label]', 'unknown section'), ('ring = 0.13\n', '', 'ring is missing'),
                                ('pin = "U1.3"', 'pin = "U1.9"', 'no such pin')):
            self.swap(old, new)
            code, out = self.run_('lint')
            self.assertEqual(code, 2, out)
            self.assertIn(words, out)

    def test_pin_the_footprint_does_not_have(self):
        Path('hw/b.net').write_text(netlist({**NETS, 'C': ['R1.3', 'R2.3']}))
        self.assertIn("pins ['3'] that L:R does not have", self.run_('lint')[1])

    def test_route_must_be_on_its_net(self):
        self.table(TABLE + '[[route]]\nnet = "A"\npath = ["U1.3", "R2.2"]\n')
        self.assertIn('pin R2.2 is not on that net', self.run_('lint')[1])

    def test_without_kicad_it_says_what_is_unchecked(self):
        os.environ['FAKE_VERSION'] = '7.0.11'
        code, out = self.run_('lint')
        self.assertEqual(code, 3)
        self.assertIn('needs 8 or newer', out)
        self.assertEqual(self.run_('build')[0], 2)


class Place(Case):
    def test_inside_the_region_apart_and_near(self):
        code, out = self.run_('place')
        self.assertEqual(code, 0, out)
        self.assertIn('held: R1 to U1.3', out)
        first = Path('design/placement.toml').read_text()
        Path('design/placement.toml').unlink()
        self.run_('place')
        self.assertEqual(first, Path('design/placement.toml').read_text())

    def test_a_moved_part_stays_and_redo_places_again(self):
        self.run_('place')
        p = Path('design/placement.toml')
        rows = ['R3 = { at = [40, 28], rot = 90 }' if r.startswith('R3 ') else r for r in p.read_text().splitlines()]
        p.write_text('\n'.join(rows) + '\n')
        self.run_('place')
        self.assertIn('R3 = { at = [40, 28], rot = 90 }', p.read_text())
        self.run_('place', '--redo', 'Main')
        self.assertNotIn('[40, 28]', p.read_text())
        self.assertEqual(self.run_('place', '--redo', 'Nowhere')[0], 2)

    def test_overlap_by_hand_is_not_drawn(self):
        self.run_('place')
        p = Path('design/placement.toml')
        at = [r for r in p.read_text().splitlines() if r.startswith('R1 ')][0].split('=', 1)[1]
        p.write_text('\n'.join(f'R2 ={at}' if r.startswith('R2 ') else r for r in p.read_text().splitlines()))
        code, out = self.run_('build')
        self.assertEqual(code, 1)
        self.assertIn('nothing drawn', out)


class Build(Case):
    def test_silkscreen_clears_pads_bodies_and_other_text(self):
        self.assertEqual(self.run_('build')[0], 0, self.run_('build')[1])
        b = self.board()
        texts = b['texts'] + [{**p['text'], 'text': p['ref']} for p in b['parts'] if p.get('text')]
        self.assertEqual({p['ref'] for p in b['parts'] if p.get('text')}, set(PARTS))
        self.assertEqual({'+12V', 'GND', 'DEMO', 'REV A  2026-12', 'S/N ________'}, {x['text'] for x in b['texts']})
        boxes = [pt.text_box(x['text'], x['at'], x['height'], x['line'], x['rot']) for x in texts]
        for i, x in enumerate(boxes):
            self.assertFalse(any(pt.hits(x, y) for y in boxes[i + 1:]))
            self.assertTrue(all(0.24 < c[0] < 49.76 and 0.24 < c[1] < 39.76 for c in pt.corners(x)))

    def test_rules_reach_the_project_and_keep_what_was_there(self):
        Path('hw/b.kicad_pro').write_text('{"schematic": {"mine": 1}, "meta": {"filename": "b.kicad_pro", "version": 1}}')
        self.run_('build')
        pro = json.loads(Path('hw/b.kicad_pro').read_text())
        self.assertEqual(pro['schematic'], {'mine': 1})
        rules = pro['board']['design_settings']
        self.assertEqual(rules['rules']['min_copper_edge_clearance'], 0.3)
        self.assertEqual(rules['rule_severities']['silk_over_copper'], 'error')
        self.assertEqual([c['name'] for c in pro['net_settings']['classes']], ['Default', 'Power'])
        self.assertEqual(pro['net_settings']['netclass_patterns'], [{'netclass': 'Power', 'pattern': '+12V'}])

    def test_an_edited_board_is_never_overwritten(self):
        self.run_('build')
        self.assertEqual(self.run_('build')[0], 0)
        self.board(lambda b: b.update(title='mine'))
        for cmd in ('build', 'route'):
            code, out = self.run_(cmd)
            self.assertEqual(code, 2)
            self.assertIn('was edited since', out)
        self.assertEqual(self.run_('build', '--force')[0], 0)

    def test_own_copper_too_close_to_a_pad(self):
        self.table(TABLE + '[[route]]\nnet = "GND"\npath = ["J1.2", [4, 10]]\n')
        code, out = self.run_('build')
        self.assertEqual(code, 1)
        self.assertRegex(out, r'your GND copper .* from J1\.1 \(\+12V\), needs 0\.2')

    def test_routes_and_vias(self):
        self.table(TABLE + '[[route]]\nnet = "+12V"\npath = ["J1.1", [14, 10], "via", "U1.1"]\n')
        self.run_('build')
        b = self.board()
        self.assertEqual([(t['layer'], t['width']) for t in b['tracks']], [('F.Cu', 0.8), ('B.Cu', 0.8)])
        self.assertEqual(b['vias'][0]['at'], [14, 10])


class Check(Case):
    def setUp(self):
        super().setUp()
        self.assertEqual(self.run_('build')[0], 0)

    def fault(self, change, words, code=1):
        self.board(change)
        got, out = self.run_('check')
        self.assertEqual(got, code, out)
        self.assertIn(words, out)

    def part(self, b, ref):
        return next(p for p in b['parts'] if p['ref'] == ref)

    def test_clean_apart_from_the_missing_schematic(self):
        code, out = self.run_('check')
        self.assertEqual(code, 3, out)
        self.assertIn('0 FAIL, 1 UNVERIFIED', out)
        Path('hw/b.kicad_sch').write_text('')
        self.assertEqual(self.run_('check')[0], 0)

    def test_missing_designator(self):
        self.fault(lambda b: self.part(b, 'R2').update(text=None), 'R2: its designator is not on the silkscreen')

    def test_designator_too_far_or_too_small(self):
        self.fault(lambda b: self.part(b, 'R2')['text'].update(at=[25, 38], height=0.6), 'R2: its designator is')
        self.assertIn('0.6 mm high', self.run_('check')[1])

    def test_designator_beside_the_wrong_part(self):
        def move(b):
            r3 = self.part(b, 'R3')
            self.part(b, 'R2')['text'].update(at=[r3['at'][0], r3['at'][1]])
        self.board(move)
        self.assertIn('R2: its designator is nearer to R3 than to its own part', self.run_('check')[1])

    def test_swapped_labels(self):
        def swap(b):
            a, c = [t for t in b['texts'] if t['text'] in ('+12V', 'GND')]
            a['at'], c['at'] = c['at'], a['at']
        self.fault(swap, "J1: label '+12V' is nearest to pin 2, not pin 1")

    def test_missing_label_and_revision(self):
        self.fault(lambda b: b.update(texts=[t for t in b['texts'] if t['text'] != 'GND' and 'REV' not in t['text']]), "label 'GND' is not on the silkscreen")
        self.assertIn("revision 'rev A'", self.run_('check')[1])

    def test_no_orientation_mark(self):
        self.fault(lambda b: self.part(b, 'U1').update(footprint='L:NOMARK'), 'U1: neither its pads nor its silkscreen')

    def test_wrong_net_missing_part_outline_and_hole(self):
        self.fault(lambda b: self.part(b, 'R1')['pads'].update({'1': 'B'}), "another net than the netlist says: ['R1.1']")
        self.fault(lambda b: b.update(parts=[p for p in b['parts'] if p['ref'] not in ('R3', 'H1')], outline=[[0, 0], [50, 0], [50, 45], [0, 45]]), "not on the board: ['R3']")
        out = self.run_('check')[1]
        self.assertIn('outline is 50 x 45', out)
        self.assertIn('hole H1', out)

    def test_constraint_is_measured_on_the_board(self):
        self.fault(lambda b: self.part(b, 'R1').update(at=[40, 30]), 'R1 to U1.3:')

    def test_thin_track_on_a_current_net(self):
        def thin(length):
            return lambda b: b.update(tracks=[{'net': '+12V', 'width': 0.2, 'layer': 'F.Cu', 'a': [10, 10], 'b': [10 + length, 10]}])
        self.fault(thin(10), '10.0 mm of 0.2 mm track')
        self.board(thin(1.5))
        self.assertNotIn('0.2 mm track', self.run_('check')[1])

    def test_current_left_to_a_zone_is_named(self):
        self.table(TABLE.replace('track = 0.8', 'track = 0.2') + '[[zone]]\nnet = "+12V"\nlayers = ["F.Cu"]\nbox = [1, 9, 30, 30]\n')
        self.assertIn('is left to the zone', self.run_('check')[1])

    def test_rule_check_results(self):
        v = {'type': 'clearance', 'severity': 'error', 'description': 'too close', 'items': [{'description': 'a'}, {'description': 'b'}]}
        os.environ['FAKE_DRC'] = json.dumps({'violations': [v, {**v, 'severity': 'warning', 'type': 'w'}, {**v, 'type': 'lib_footprint_issues'}],
                                             'unconnected_items': [{**v, 'type': 'unconnected_items'}], 'schematic_parity': [{**v, 'severity': 'warning', 'type': 'p'}]})
        code, out = self.run_('check')
        self.assertEqual(code, 1)
        self.assertIn('FAIL        DRC clearance: too close: a / b', out)
        self.assertIn('FAIL        DRC unconnected', out)
        self.assertIn('FAIL        DRC schematic', out)
        self.assertIn('UNVERIFIED  DRC w', out)
        self.assertIn('1 footprints not compared with their library', out)

    def test_old_kicad_is_not_a_pass(self):
        os.environ['KICAD_CLI'] = str(Path('old').resolve())
        Path('old').write_text(CLI.replace("'10.0.9'", "'7.0.1'"))
        Path('old').chmod(0o755)
        code, out = self.run_('check')
        self.assertEqual(code, 3)
        self.assertIn('design rule check NOT RUN', out)


class Names(Case):
    def test_the_sheet_in_a_net_name_can_be_left_out(self):
        nets = {('/Main sheet/' + k if k in ('A', 'B') else k): v for k, v in NETS.items()}
        Path('hw/b.net').write_text(netlist(nets))
        self.table(TABLE.replace('nets = ["+12V"]', 'nets = ["+12V", "A"]') + '[[route]]\nnet = "B"\npath = ["U1.4", "R2.1"]\n')
        code, out = self.run_('lint')
        self.assertEqual(code, 0, out)

    def test_the_same_name_on_two_sheets_is_a_question(self):
        Path('hw/b.net').write_text(netlist({'+12V': NETS['+12V'], 'GND': NETS['GND'], '/X/A': NETS['A'], '/Y/A': NETS['B']}))
        self.table(TABLE + '[[route]]\nnet = "A"\npath = ["U1.3", "R3.1"]\n')
        code, out = self.run_('lint')
        self.assertEqual(code, 2)
        self.assertIn('more than one sheet', out)


class BothSides(unittest.TestCase):
    def test_pins_through_the_board_block_the_other_side(self):
        pad = {'n': '1', 'at': [0, 0], 'box': [-1, -1, 1, 1], 'top': True, 'bottom': True}
        flat = {**pad, 'bottom': False}
        def part(p, side, x):
            return pt.put({'pads': [p], 'silk': [], 'body': [-2, -2, 2, 2], 'yard': [-2, -2, 2, 2]}, {'at': [x, 0], 'rot': 0, 'side': side})
        self.assertEqual(len(pt.overlaps({'J1': part(pad, 'top', 0), 'R1': part(flat, 'bottom', 1)})), 1)
        self.assertEqual(pt.overlaps({'J1': part(pad, 'top', 0), 'R1': part(flat, 'bottom', 4)}), [])
        self.assertEqual(pt.overlaps({'J1': part(flat, 'top', 0), 'R1': part(flat, 'bottom', 1)}), [])


class Spacing(Case):
    RULE = '[[spacing]]\nname = "HV"\nvolts = { "+12V" = 1000 }\nbase = 0.5\nper_kv = 3\nsource = "assumed: no standard read"\n'

    def check_with(self, found, rule=RULE):
        self.table(TABLE + rule)
        self.run_('build')
        os.environ['FAKE_SPACING'] = json.dumps(found)
        return self.run_('check')

    def test_too_close_fails_and_the_parts_own_pads_are_a_question(self):
        row = {'rule': 'HV', 'a': '/Main/+12V (R1.1)', 'b': 'GND (track)', 'need': 3.5, 'have': 1.2, 'layer': 'F.Cu', 'own': False}
        code, out = self.check_with([row, {**row, 'own': True}])
        self.assertEqual(code, 1)
        self.assertIn('FAIL        spacing HV: +12V (R1.1) to GND (track) 1.20 mm, needs 3.50 mm', out)
        self.assertIn('UNVERIFIED  spacing HV: +12V', out)
        self.assertIn('its numbers are assumed', out)

    def test_the_rest_is_every_other_net(self):
        self.check_with([], '[[spacing]]\nname = "Barrier"\nbetween = [["+12V"], "rest"]\nmm = 8\nsource = "x"\n')
        self.assertEqual(sorted(json.loads(Path('spacing.json').read_text())['rules'][0]['b']), ['A', 'B', 'GND'])

    def test_an_unknown_net_fails(self):
        code, out = self.check_with([], self.RULE.replace('+12V', 'HVX*'))
        self.assertEqual(code, 1)
        self.assertIn('no net HVX*', out)


class Router(Case):
    def test_what_is_left_and_the_time_limit(self):
        self.assertEqual(pt.still_open('final score: 9 (12 unrouted and 0 violations)\npass (3 unrouted and 0 violations)'), 3)
        self.assertIsNone(pt.still_open('nothing'))
        self.assertEqual(pt.clock(3725), '01:02:05')

    def test_needs_the_router(self):
        self.run_('build')
        os.environ['FREEROUTING_JAR'] = str(Path('missing.jar').resolve())     # the default place may hold one
        code, out = self.run_('route')
        self.assertEqual(code, 2)
        self.assertIn('FREEROUTING_JAR', out)

    def test_boundary_and_planes_in_the_export(self):
        t = pt.load_table('design/board.toml')
        t['zone'].append({'net': '+12V', 'layers': ['B.Cu'], 'box': [10, 10, 20, 20], 'priority': 1})
        f = Path('x.dsn')
        f.write_text('(pcb x (resolution um 10) (structure (boundary\n (path pcb 0  150000 -100000  100000 -100000  100000 -60000  150000 -60000\n 150000 -100000)\n )'
                     '(plane GND (polygon F.Cu 0  100500 -60500  149500 -60500  149500 -99500))'
                     '(plane GND (polygon B.Cu 0  100500 -60500  149500 -60500  149500 -99500))(keepout "" (polygon F.Cu 0  1 2  3 4))))')
        pt.pull_in(f, 0.1)
        pt.keep_real_planes(f, t)
        s = f.read_text()
        self.assertIn('149900 -99900', s)
        self.assertNotIn('(plane GND (polygon F.Cu', s)
        self.assertIn('149500 -99500) (window (polygon B.Cu 0 110000 -70000', s)
        self.assertEqual(s.count('('), s.count(')'))

    def test_inner_planes_are_closed_unless_opened(self):
        self.swap('layers = 2\n', 'layers = 4\n')
        t = pt.load_table('design/board.toml')
        self.assertEqual(pt.closed_layers(t), [])
        t['zone'].append({'net': 'GND', 'layers': ['In1.Cu', 'In2.Cu']})
        self.assertEqual(pt.closed_layers(t), ['In1.Cu', 'In2.Cu'])
        t['board']['open'] = ['In2.Cu']
        self.assertEqual(pt.closed_layers(t), ['In1.Cu'])
        f = Path('x.dsn')
        f.write_text('(structure (layer F.Cu\n (type signal)\n) (layer In1.Cu\n (type signal)\n) (layer In2.Cu (type signal)))')
        pt.close_layers(f, pt.closed_layers(t))
        self.assertEqual(f.read_text(), '(structure (layer F.Cu\n (type signal)\n) (layer In1.Cu\n (type power)\n) (layer In2.Cu (type signal)))')

    def test_only_an_inner_layer_can_be_opened(self):
        self.swap('layers = 2\n', 'layers = 2\nopen = ["B.Cu"]\n')
        code, out = self.run_('lint')
        self.assertEqual(code, 1)
        self.assertIn('[board] open', out)

    def test_a_zone_of_its_own_shape_gets_links_and_a_whole_plane_none(self):
        sq = [[10, 10], [30, 10], [30, 20], [10, 20]]
        def pad(ref, x):
            return {'ref': ref, 'n': '1', 'net': '+12V', 'at': [x, 15], 'box': [x - .5, 14.5, x + .5, 15.5], 'drill': 0, 'shapes': {'F.Cu': [[[[x - .5, 14.5], [x + .5, 14.5], [x + .5, 15.5], [x - .5, 15.5]]]]}}
        Path('copper.json').write_text(json.dumps({'layers': ['F.Cu', 'B.Cu'], 'pads': [pad('U1', 12), pad('R1', 28)], 'tracks': [], 'vias': [],
                                                   'zones': [{'net': '+12V', 'name': '+12V 2', 'layer': 'F.Cu', 'polygons': [[sq]]}]}))
        extra = '[[zone]]\nnet = "+12V"\nlayers = ["F.Cu"]\nbox = [10, 10, 30, 20]\n'
        for more, want in ((extra, [{'net': '+12V', 'layer': 'F.Cu', 'width': 0.8, 'a': [12, 15], 'b': [28, 15]}]), (extra + 'links = false\n', []), ('', [])):
            self.table(TABLE + more)
            self.assertEqual([{**x, 'a': sorted([x['a'], x['b']])[0], 'b': sorted([x['a'], x['b']])[1]} for x in pt.zone_links(pt.load_table('design/board.toml'), Path('hw/b.kicad_pcb'))], want)

    def test_a_net_with_an_inner_plane_gets_links_only_on_request(self):
        own = '[[zone]]\nnet = "+12V"\nlayers = ["F.Cu"]\nbox = [10, 10, 30, 20]\n'
        plane = '[[zone]]\nnet = "+12V"\nlayers = ["In1.Cu"]\n'
        asked = []
        old = pt.run_kicad
        self.addCleanup(setattr, pt, 'run_kicad', old)
        pt.run_kicad = lambda job, folder: asked.append(job['nets']) or {'layers': [], 'pads': [], 'tracks': [], 'vias': [], 'zones': []}
        for more, want in ((own, []), (own + 'links = true\n', [['+12V']])):
            asked.clear()
            self.table(TABLE.replace('layers = 2\n', 'layers = 4\n') + more + plane)
            pt.zone_links(pt.load_table('design/board.toml'), Path('hw/b.kicad_pcb'))
            self.assertEqual(asked, want)

    def test_a_keepout_can_leave_vias_alone(self):
        for text, want in (('', True), ('tracks = false\n', False), ('vias = false\n', False), ('tracks = false\nvias = true\n', True)):
            self.table(TABLE + '[[keepout]]\nbox = [1, 1, 5, 5]\n' + text)
            z = next(z for z in pt.zones_of(pt.load_table('design/board.toml')) if z['name'] == 'keepout 1')
            self.assertEqual(z['vias'], want, text)


class Loops(Case):
    LOOP = '[[loop]]\nname = "Pulse"\nparts = ["R1"]\ngap = { ref = "U1", nets = ["+12V", "A"] }\nmax_nh = 5\n'

    def test_faults_in_the_table(self):
        self.table(TABLE + self.LOOP)
        self.assertNotIn('loop', self.run_('lint')[1])
        for old, new, want in (('"R1"', '"R9"', 'R9 is not in the netlist'), ('"A"', '"B9"', 'say which two'), ('{ ref = "U1", nets = ["+12V", "A"] }', '"U1"', 'say which two')):
            self.table(TABLE + self.LOOP.replace(old, new))
            code, out = self.run_('lint')
            self.assertEqual(code, 1)
            self.assertIn(want, out)
        self.table(TABLE.replace('layers = 2\n', 'layers = 4\n') + self.LOOP)
        self.assertIn('needs [board] stack', self.run_('lint')[1])

    def test_verdicts(self):
        Path('copper.json').write_text('{}')
        old = pt.pcb_copper.inductance
        self.addCleanup(setattr, pt.pcb_copper, 'inductance', old)
        self.run_('build')
        for got, extra, code, want in (((2.0, .5, 1.9, 2.1), '', 0, 'held: loop Pulse: 2.00 nH'), ((4.2, .5, 4.1, 4.3), '', 3, 'closer than the 30 %'),
                                       ((3.5, .5, 3, 5.5), '', 3, 'the grid changes the result'), ((5.2, .5, 5, 5.4), '', 1, 'limit 5'), ((3, .5, 3, 3), 'extra_nh = 2.5\n', 1, '5.50 nH (3.00 copper')):
            pt.pcb_copper.inductance = lambda *a, **k: got
            self.table(TABLE + self.LOOP + extra)
            c, out = self.run_('loop')
            self.assertEqual(c, code, out)
            self.assertIn(want, out)
        def fail(*a, **k):
            raise pt.pcb_copper.Bad('needs numpy')
        pt.pcb_copper.inductance = fail
        c, out = self.run_('loop')
        self.assertEqual(c, 3)
        self.assertIn('not calculated: needs numpy', out)


class Example(unittest.TestCase):
    def test_the_example_table_fits_its_netlist(self):
        root, old = Path(__file__).resolve().parents[1], os.getcwd()
        os.chdir(root / 'evals' / 'fixtures' / 'relay-node')
        try:
            t = pt.load_table(root / 'examples' / 'relay-node' / 'board.toml')
            fails, unv = pt.lint(t, *pt.load_netlist(t['board']['netlist']), None)
        finally:
            os.chdir(old)
        self.assertEqual(fails, [])
        self.assertEqual(sum('is assumed' in u for u in unv), 5)


class Geometry(unittest.TestCase):
    def test_inset_both_ways_round(self):
        sq = [[0, 0], [10, 0], [10, 10], [0, 10]]
        for pts in (sq, sq[::-1]):
            self.assertEqual(pt.outline_box(pt.inset(pts, 1)), (1, 1, 9, 9))

    def test_turn_is_counter_clockwise_on_screen(self):
        x, y = pt.turn(1, 0, 90)
        self.assertTrue(math.isclose(x, 0, abs_tol=1e-9) and math.isclose(y, -1))


@unittest.skipUnless(os.environ.get('PCB_TOOL_TEST_KICAD'), 'set PCB_TOOL_TEST_KICAD=1 to run against the real KiCad')
class RealKiCad(unittest.TestCase):
    def test_board_from_netlist_to_rule_check(self):
        parts = {'J1': 'TerminalBlock_Phoenix:TerminalBlock_Phoenix_MKDS-1,5-2-5.08_1x02_P5.08mm_Horizontal', 'U1': 'Package_TO_SOT_SMD:SOT-23-6',
                 'R1': 'Resistor_SMD:R_0805_2012Metric', 'R2': 'Resistor_SMD:R_0805_2012Metric', 'R3': 'Resistor_SMD:R_0805_2012Metric'}
        old = os.getcwd()
        with tempfile.TemporaryDirectory() as tmp:
            os.chdir(tmp)
            try:
                Path('hw').mkdir(); Path('design').mkdir()
                Path('hw/b.net').write_text(netlist(parts=parts))
                Path('design/board.toml').write_text(TABLE.replace('L:HOLE', 'MountingHole:MountingHole_3.2mm_M3')
                                                     + '[[spacing]]\nname = "HV"\nvolts = { "+12V" = 1000 }\nbase = 0.5\nper_kv = 5\nedge = 9\nsource = "x"\n')
                out = io.StringIO()
                with contextlib.redirect_stdout(out):
                    self.assertEqual(pt.main(['build', 'design/board.toml']), 0, out.getvalue())
                    pt.main(['check', 'design/board.toml'])
                fails = [x for x in out.getvalue().splitlines() if x.startswith('FAIL')]
                far = [x for x in fails if 'spacing HV' in x]
                self.assertTrue(any('board edge' in x for x in far) and any('GND' in x for x in far), out.getvalue())
                fails = [x for x in fails if x not in far]
                got = pt.run_kicad({'job': 'copper', 'board': 'hw/b.kicad_pcb', 'nets': ['GND']}, Path('hw'))
                self.assertEqual({d['net'] for d in got['pads']}, {'GND'})
                self.assertTrue(got['layers'] == ['F.Cu', 'B.Cu'] and all(z['polygons'] for z in got['zones']) and len(got['zones']) == 2)
                self.assertTrue(fails and all('unconnected' in x for x in fails), out.getvalue())     # placed, not routed yet
            finally:
                os.chdir(old)


if __name__ == '__main__':
    unittest.main()
