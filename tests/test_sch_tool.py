"""Run: python3 -m unittest discover -s tests   (from the repository root)
Uses box symbols and a tiny made-up library, so KiCad is not needed. If kicad-cli is installed, one
test also has KiCad read the drawing back."""
import io, random, shutil, subprocess, sys, tempfile, unittest
from contextlib import redirect_stdout, redirect_stderr
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent / 'plugin' / 'scripts'))
import sch_draw as sd  # noqa: E402
import sch_tool as st  # noqa: E402

LIB = '''(kicad_symbol_lib (version 20220914) (generator test)
 (symbol "RES" (property "Reference" "R" (at 0 0 0)) (property "Value" "RES" (at 0 0 0))
  (symbol "RES_0_1" (rectangle (start -1 -2.54) (end 1 2.54)))
  (symbol "RES_1_1" (pin passive line (at 0 3.81 270) (length 1.27) (name "~") (number "1"))
                    (pin passive line (at 0 -3.81 90) (length 1.27) (name "~") (number "2"))))
 (symbol "RES_BIG" (extends "RES") (property "Value" "RES_BIG" (at 0 0 0))))'''
TABLE = '''[board]
title = "Made-up"
driven = ["+5V", "GND"]
[parts.U1]
value = "EXR33"
mpn = "EXR33"
footprint = "x:y"
source = "datasheet rev B p.2"
names = { 1 = "IN:power_in", 2 = "GND:power_in", 3 = "OUT:power_out", 4 = "NC:no_connect" }
pins = { 1 = "+5V", 2 = "GND", 3 = "+3V3", 4 = "NC" }
[parts.R1]
symbol = "Tiny:RES_BIG"
value = "10k"
mpn = "EX10K"
footprint = "x:r"
pins = { 1 = "+3V3", 2 = "GND" }
'''


def net(nodes, comps=(('U1', 'EXR33', 'EXR33', 'x:y'), ('R1', '10k', 'EX10K', 'x:r'))):
    c = ''.join(f'(comp (ref "{r}") (value "{v}") (footprint "{f}") (fields (field (name "MPN") "{m}")))' for r, v, m, f in comps)
    n = ''.join(f'(net (code "{i}") (name "{k}") ' + ''.join(f'(node (ref "{x.split(".")[0]}") (pin "{x.split(".")[1]}"))' for x in v) + ')'
                for i, (k, v) in enumerate(nodes.items()))
    return f'(export (version "E") (components {c}) (nets {n}))'


GOOD = {'+5V': ['U1.1'], 'GND': ['U1.2', 'R1.2'], '+3V3': ['U1.3', 'R1.1'], 'unconnected-(U1-NC-Pad4)': ['U1.4']}


class SchToolTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = Path(self.tmp.name)
        (self.d / 'Tiny.kicad_sym').write_text(LIB)
        self.table = self.d / 'connections.toml'
        self.table.write_text(TABLE)
        self.out = self.d / 'hw' / 'b.kicad_sch'

    def tearDown(self):
        self.tmp.cleanup()

    def run_cmd(self, *args):
        buf = io.StringIO()
        with redirect_stdout(buf), redirect_stderr(buf):
            code = st.main([str(a) for a in args])
        return code, buf.getvalue()

    def lint(self, old='', new=''):
        self.table.write_text(TABLE.replace('+5V" }', '+5V" }') if not old else TABLE.replace(old, new))
        self.assertTrue(not old or old in TABLE)
        return self.run_cmd('lint', self.table, '--symbols', self.d)

    def check(self, nodes, **kw):
        n = self.d / 'b.net'
        n.write_text(net(nodes, **kw))
        return self.run_cmd('check', self.table, n)

    def test_single_pin_supply_from_a_connector_is_reported(self):
        code, out = self.lint()                         # +5V reaches only U1: no connector drawn
        self.assertEqual(code, 1)
        self.assertIn('net +5V has one pin', out)

    def test_lint_pins(self):
        for old, new, want in (
                (', 4 = "NC" }\n[', ' }\n[', 'U1 pin 4 (NC) is not in the table'),
                ('2 = "GND" }', '2 = "GND", 3 = "GND" }', 'symbol has no such pin'),
                ('2 = "GND", 3', '2 = "NC", 3', 'supply pin marked NC'),
                ('1 = "+3V3", 2', '1 = "+3v3", 2', 'differ only in case'),
                ('RES_BIG', 'RES_HUGE', "no symbol 'RES_HUGE'"),
                ('"+5V", "GND"]', '"+9V"]', 'driven net +9V is on no pin'),
                ('GND:power_in', 'GND:supply', 'not a KiCad pin type')):
            code, out = self.lint(old, new)
            self.assertEqual(code, 1, new)
            self.assertIn(want, out)

    def good_table(self):
        self.table.write_text(TABLE + '[parts.J1]\nvalue = "in"\nmpn = "EXJ"\nfootprint = "x:j"\n'
                                      'names = { 1 = "1:passive", 2 = "2:passive" }\npins = { 1 = "+5V", 2 = "GND" }\n')

    def build(self, *extra):
        return self.run_cmd('build', self.table, '-o', self.out, '--symbols', self.d, *extra)

    def test_missing_part_data_is_unverified_not_a_failure(self):
        self.good_table()
        self.table.write_text(self.table.read_text().replace('mpn = "EX10K"\n', ''))
        code, out = self.run_cmd('lint', self.table, '--symbols', self.d)
        self.assertEqual(code, 3, out)
        self.assertIn('R1: no mpn', out)

    def sheet(self, name='circuit'):
        return self.out.with_name(f'b-{name}.kicad_sch')

    def test_build_draws_wires_and_supply_symbols_and_is_repeatable(self):
        self.good_table()
        code, out = self.build()
        self.assertEqual(code, 0, out)
        first = self.sheet().read_text()
        tree = st.parse(first)
        self.assertEqual(len(st.kids(tree, 'global_label')), 0)                  # one sheet: nothing leaves it
        self.assertTrue(st.kids(tree, 'wire'))
        used = [st.kids(s, 'lib_id')[0][1] for s in st.kids(tree, 'symbol')]
        self.assertTrue(any('GND' in u for u in used), used)
        self.assertEqual(len(st.kids(tree, 'no_connect')), 1)
        self.assertIn('Tiny:RES_BIG', [s[1] for s in st.kids(st.kids(tree, 'lib_symbols')[0], 'symbol')])
        self.assertIn('"RES_BIG_1_1"', first)            # derived symbol carries its base's pins under its own name
        self.assertEqual(len(st.kids(st.parse(self.out.read_text()), 'sheet')), 1)
        self.build()
        self.assertEqual(first, self.sheet().read_text())

    def two_blocks(self):
        self.good_table()
        t = self.table.read_text().replace('[parts.U1]\n', '[parts.U1]\nblock = "Supply"\n').replace('[parts.J1]\n', '[parts.J1]\nblock = "Supply"\n')
        t = t.replace('[parts.R1]\n', '[parts.R1]\nblock = "Load"\n').replace('2 = "GND" }\n[parts.J1]', '2 = "SENSE" }\n[parts.J1]')
        t += ('[parts.U2]\nblock = "Load"\nvalue = "EXOP"\nmpn = "EXOP"\nfootprint = "x:o"\nsource = "p.1"\n'
              'names = { 1 = "OUT:output", 2 = "IN-:input", 3 = "IN+:input", 4 = "V-:power_in", 5 = "V+:power_in" }\n'
              'amps = [ { plus = 3, minus = 2, out = 1 } ]\npins = { 1 = "FB", 2 = "FB", 3 = "SENSE", 4 = "GND", 5 = "+3V3" }\n'
              '[blocks."Load"]\npurpose = "Reads the load."\nnotes = ["R1 sets the current."]\n')
        self.table.write_text(t)

    def test_each_block_is_a_sheet_with_its_notes(self):
        self.two_blocks()
        code, out = self.build()
        self.assertEqual(code, 0, out)
        self.assertEqual(len(st.kids(st.parse(self.out.read_text()), 'sheet')), 2)
        self.assertIn('R1 sets the current.', self.sheet('load').read_text())

    def parallel(self, n=5, extra=''):
        """n equal resistors from OUT to LOAD beside each other in the table, and a load to ground."""
        self.good_table()
        t = self.table.read_text().replace('pins = { 1 = "+3V3", 2 = "GND" }', 'pins = { 1 = "LOAD", 2 = "GND" }').replace('3 = "+3V3"', '3 = "OUT"')
        for i in range(n):
            t += f'[parts.R{20 + i}]\nsymbol = "Tiny:RES"\nvalue = "22"\nmpn = "EX22"\nfootprint = "x:R_1206_3216Metric"\npins = {{ 1 = "OUT", 2 = "LOAD" }}\n' + (extra if i == 0 else '')
        self.table.write_text(t)

    def spots(self):
        out = {}
        for s in st.kids(st.parse(self.sheet().read_text()), 'symbol'):
            ref = next(p[2] for p in st.kids(s, 'property') if p[1] == 'Reference')
            out[ref] = tuple(float(v) for v in st.kids(s, 'at')[0][1:3])
        return out

    def one_by_one(self, **kw):
        """parallel(), with stack = false in its only block."""
        self.parallel(**kw)
        block = next(iter(st.blocks_of(st.load_table(self.table))))
        self.table.write_text(self.table.read_text() + f'[blocks."{block}"]\nstack = false\n')

    def test_equal_parallel_parts_are_one_symbol_with_their_number(self):
        self.parallel()
        self.assertEqual(self.build()[0], 0)
        at, text = self.spots(), self.sheet().read_text()
        self.assertEqual(len({at[f'R{20 + i}'] for i in range(5)}), 1)
        self.assertIn('"Stack" "R20 to R24"', text)
        self.assertIn('"Stack value" "5 x 22"', text)

    def test_equal_parallel_parts_stand_in_one_row_if_asked(self):
        self.one_by_one()
        code, out = self.build()
        self.assertEqual(code, 0, out)
        at = self.spots()
        row = [at[f'R{20 + i}'] for i in range(5)]
        self.assertEqual(len({y for _, y in row}), 1, row)
        steps = {round(b[0] - a[0], 2) for a, b in zip(row, row[1:])}
        self.assertEqual(len(steps), 1, row)
        self.assertGreater(steps.pop(), 0)

    def test_a_part_placed_by_hand_is_not_in_the_row(self):
        self.one_by_one(extra='at = [60, 60]\n')
        self.assertEqual(self.build()[0], 0)
        at = self.spots()
        self.assertEqual(len({at[f'R{i}'][1] for i in (21, 22, 23, 24)}), 1)
        self.assertEqual(st.draw.parallel_groups(['R20', 'R21', 'R22', 'R23'], st.load_table(self.table)['parts']), [['R21', 'R22', 'R23']])

    def test_what_counts_as_parallel(self):
        def groups(*parts):
            return st.draw.parallel_groups([r for r, _ in parts], dict(parts))
        r = {'symbol': 'D:R', 'value': '1', 'pins': {'1': 'A', '2': 'B'}}
        self.assertEqual(groups(('R1', r), ('R2', r), ('R3', r)), [['R1', 'R2', 'R3']])
        self.assertEqual(groups(('R1', r), ('R2', r)), [])
        self.assertEqual(groups(('R1', r), ('R2', r), ('R3', {**r, 'value': '2'})), [])
        self.assertEqual(groups(('D1', r), ('D2', r), ('D3', {**r, 'pins': {'1': 'B', '2': 'A'}})), [])     # the other way round
        self.assertEqual([len(g) for g in groups(*((f'R{i}', r) for i in range(15)))], [12, 3])

    def test_a_row_counts_once_towards_a_full_sheet(self):
        self.parallel(30)
        self.assertNotIn('parts: a figure reads well', self.run_cmd('lint', self.table, '--symbols', self.d)[1])

    def test_package_names_are_short(self):
        for ref, fp, want in (('TP1', 'TestPoint:TestPoint_Pad_D1.0mm', ''), ('D2', 'Diode_SMD:Nexperia_CFP3_SOD-123W', 'SOD-123W'), ('D1', 'Diode_SMD:D_SMB', 'SMB'),
                              ('U8', 'Package_TO_SOT_SMD:SOT-363_SC-70-6', 'SOT-363'), ('R1', 'Resistor_SMD:R_0603_1608Metric', '0603'),
                              ('J1', 'TerminalBlock_Phoenix:TerminalBlock_Phoenix_MKDS-1,5-2-5.08_1x02_P5.08mm_Horizontal', ''), ('U1', '', '')):
            self.assertEqual(st.draw.brief_package(ref, fp), want)

    @unittest.skipUnless(shutil.which('kicad-cli'), 'kicad-cli not installed')
    def test_kicad_reads_a_row_back(self):
        self.parallel()
        self.build()
        n = self.d / 'k.net'
        subprocess.run(['kicad-cli', 'sch', 'export', 'netlist', '--format', 'kicadsexpr', '-o', str(n), str(self.out)], check=True, capture_output=True)
        code, out = self.run_cmd('check', self.table, n)
        self.assertEqual(code, 0, out)

    CAPS = '''[parts.R5]
symbol = "Tiny:RES"
value = "1k"
block = "Rail"
pins = { 1 = "+5V", 2 = "GND" }
[parts.R6]
symbol = "Tiny:RES"
value = "1k"
block = "Rail"
pins = { 1 = "+5V", 2 = "GND" }
'''

    def test_a_block_with_only_supply_nets_is_drawn(self):
        self.table.write_text(TABLE + self.CAPS)
        code, out = self.build()
        self.assertEqual(code, 0, out)
        self.assertIn('Rail: 2 parts', out)

    def test_the_flag_of_a_driven_signal_stands_on_its_sheet(self):
        self.table.write_text(TABLE.replace('"+5V", "GND"]', '"+5V", "GND", "SENSE"]\nsignal = ["SENSE"]') + self.CAPS.replace('1 = "+5V"', '1 = "SENSE"').replace('2 = "GND"', '2 = "+5V"', 1))
        code, out = self.build()
        self.assertEqual(code, 0, out)
        text = self.sheet('rail').read_text()
        self.assertNotIn('(global_label "SENSE"', text)
        self.assertIn('PWR_FLAG', text)

    # input connector, resistor in series, regulator, output: the supply runs through all of them
    LINE = '''[board]
title = "Made-up"
driven = ["VIN", "GND"]
[parts.J1]
value = "in"
mpn = "EXJ"
footprint = "x:j"
source = "p.1"
block = "Input"
names = { 1 = "1:passive", 2 = "2:passive" }
pins = { 1 = "VIN", 2 = "GND" }
[parts.F1]
symbol = "Tiny:RES"
value = "1 A"
mpn = "EXF"
footprint = "x:f"
block = "Input"
pins = { 1 = "VIN", 2 = "VIN_F" }
[parts.C1]
symbol = "Tiny:RES"
value = "1 uF"
rating = "X7R 25 V"
mpn = "EXC"
footprint = "x:c"
block = "Input"
pins = { 1 = "VIN_F", 2 = "GND" }
[parts.U1]
value = "EXR33"
mpn = "EXR33"
footprint = "x:y"
source = "p.2"
block = "Input"
names = { 1 = "IN:power_in", 2 = "GND:power_in", 3 = "OUT:power_out" }
pins = { 1 = "VIN_F", 2 = "GND", 3 = "+3V3" }
[parts.U2]
value = "EXCPU"
mpn = "EXCPU"
footprint = "x:z"
source = "p.3"
block = "Processor"
names = { %s }
pins = { %s }
[blocks."Input"]
path = [%s]
notes = ["F1 is the fuse."]
[blocks."Processor"]
notes = ["U2 runs from 3.3 V."]
'''

    def line(self, path='"J1", "F1", "U1", "+3V3"', extra=''):
        names = ', '.join(['1 = "VDD:power_in"', '2 = "VSS:power_in"'] + [f'{i} = "P{i}:bidirectional"' for i in range(3, 33)])
        pins = ', '.join(['1 = "+3V3"', '2 = "GND"'] + [f'{i} = "NC"' for i in range(3, 33)])
        self.table.write_text(self.LINE % (names, pins, path) + extra)

    def test_the_main_path_is_one_line_of_wires(self):
        self.line()
        code, out = self.build()
        self.assertEqual(code, 0, out)
        tree = st.parse(self.sheet('input').read_text())
        at = {next(p[2] for p in st.kids(s, 'property') if p[1] == 'Reference'): [float(v) for v in st.kids(s, 'at')[0][1:3]] for s in st.kids(tree, 'symbol')}
        self.assertLess(at['J1'][0], at['F1'][0])
        self.assertLess(at['F1'][0], at['U1'][0])
        self.assertGreater(at['C1'][1], at['F1'][1])              # what goes to ground hangs under the line
        used = [st.kids(s, 'lib_id')[0][1] for s in st.kids(tree, 'symbol')]
        self.assertFalse([u for u in used if 'VIN' in u], used)   # the supply is a wire here, not a symbol per pin
        ys = [{float(p[2]) for p in st.kids(st.kids(w, 'pts')[0], 'xy')} for w in st.kids(tree, 'wire')]
        self.assertIn({at['F1'][1]}, ys)

    def test_a_path_that_is_not_connected_fails(self):
        for path, want in (('"J1", "U1"', 'J1'), ('"J1", "R99"', 'R99')):
            with self.subTest(path):
                self.line(path)
                code, out = self.run_cmd('lint', self.table, '--symbols', self.d)
                self.assertEqual(code, 1, out)
                self.assertRegex(out, "FAIL +path of block 'Input'.*" + want)

    def test_blocks_with_the_same_sheet_share_a_page(self):
        self.line()
        t = self.table.read_text()
        for b in ('Input', 'Processor'):
            t = t.replace(f'[blocks."{b}"]\n', f'[blocks."{b}"]\nsheet = "All"\n')
        self.table.write_text(t)
        code, out = self.build()
        self.assertEqual(code, 0, out)
        self.assertEqual(len(st.kids(st.parse(self.out.read_text()), 'sheet')), 1)
        text = self.sheet('all').read_text()
        self.assertIn('"Figure A: Input"', text)
        self.assertIn('"Figure B: Processor"', text)
        self.assertIn('fig. B', text)

    def test_a_supply_comes_from_a_connector_only_if_the_board_says_so(self):
        parts = {'J1': {'block': 'In', 'pins': {'1': 'VIN'}}, 'Q1': {'block': 'In', 'pins': {'1': 'VIN', '2': '+24V'}},
                 'J2': {'block': 'Out', 'pins': {'1': '+24V'}}, 'C1': {'block': 'Far', 'pins': {'1': '+24V'}}}
        blocks = {'In': ['J1', 'Q1'], 'Out': ['J2'], 'Far': ['C1']}
        old = st.units_of
        self.addCleanup(setattr, st, 'units_of', old)
        st.units_of = lambda pins: {1: [(p, '', 'passive') for p in pins]}
        for driven, want in ((['VIN'], 'to fig. A, B'), (['+24V'], 'from J2, fig. B')):
            t = {'board': {'driven': driven}, 'parts': parts, 'blocks': {}}
            self.assertEqual(st.goes_to(t, blocks, {r: x['pins'] for r, x in parts.items()})('Far', '+24V'), want)

    def test_of_several_connectors_none_is_named_as_the_source(self):
        t = {'board': {'driven': ['+24V']}, 'parts': {r: {'pins': {'1': '+24V'}} for r in ('J1', 'J2', 'C1')}}
        old = st.units_of
        self.addCleanup(setattr, st, 'units_of', old)
        st.units_of = lambda pins: {1: [(p, '', 'passive') for p in pins]}
        syms = {r: x['pins'] for r, x in t['parts'].items()}
        self.assertIsNone(st.sources(t, t['parts'], syms)[0]('+24V'))
        del t['parts']['J2']
        self.assertEqual(st.sources(t, t['parts'], syms)[0]('+24V'), 'J1')

    def test_figures_never_touch_each_other_or_the_title_block(self):
        rnd = random.Random(1)
        for _ in range(300):
            sizes = [(rnd.uniform(30, 200), rnd.uniform(20, 120)) for _ in range(rnd.randint(1, 7))]
            (_, w, h, *_), _, spots = st.page_for({110: sizes})
            rects = [(x, y, x + a, y + b) for (x, y), (a, b) in zip(spots, sizes)]
            title = (w - st.TITLE_BLOCK[0], h - st.TITLE_BLOCK[1], w, h)
            for i, a in enumerate(rects):
                self.assertTrue(a[0] >= st.MARGIN - .01 and a[1] >= st.MARGIN - .01 and a[2] <= w - st.MARGIN + .01 and a[3] <= h - st.MARGIN + .01)
                for b in [*rects[i + 1:], title]:
                    self.assertFalse(a[0] < b[2] - .01 and b[0] < a[2] - .01 and a[1] < b[3] - .01 and b[1] < a[3] - .01, (sizes, spots))
            self.assertEqual(spots, sorted(spots))            # read down, then across

    def test_two_small_figures_stand_side_by_side_on_a4(self):
        paper, _, spots = st.page_for({110: [(110, 90), (110, 90)]})
        self.assertEqual(paper[0], 'A4')
        self.assertEqual(len(paper), 3)                       # landscape
        self.assertEqual(spots[0][1], spots[1][1])
        self.assertEqual(st.page_for({110: [(250, 150)]})[0][0], 'A3')

    def test_a_loose_part_goes_into_free_space_first(self):
        run = {**sd.small_drawing(), 'box': (0, 0, 10, 10), 'power': [(0, 0, 'supply', '+5V')]}
        fig, boxes, solid = sd.small_drawing(), [(0, 0, 60, 20), (0, 20, 30, 40)], [(0, 0, 60, 20), (0, 20, 30, 40)]
        sd.put(fig, boxes, solid, run)
        self.assertEqual(sd.union(boxes), (0, 0, 60, 40))     # the free corner is large enough
        x, y = fig['power'][0][:2]
        self.assertTrue(x >= 32 and y >= 22)
        for _ in range(4):
            sd.put(fig, boxes, solid, run)
        for i, a in enumerate(boxes):
            for b in boxes[i + 1:]:
                self.assertFalse(a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3])

    def test_the_first_page_shows_what_runs_between_the_sheets(self):
        self.line()
        code, out = self.build()
        self.assertEqual(code, 0, out)
        t = st.load_table(self.table)
        tree = st.parse(self.out.read_text())
        self.assertTrue(st.kids(tree, 'polyline'))
        words = ' '.join(x[1] for x in st.kids(tree, 'text'))
        nets = {n for n, v in st.table_nets(t).items() if len({t['parts'][x.split('.')[0]]['block'] for x in v}) > 1 and n not in ('GND', 'NC')}
        self.assertTrue(nets)
        for n in nets:
            self.assertIn(n, words)

    def test_the_boxes_of_the_first_page_stay_apart(self):
        rnd = random.Random(2)
        for n in range(1, 13):
            pages = {f'Sheet {i}': [f'Block {i}'] for i in range(n)}
            links = {}
            for _ in range(2 * n if n > 1 else 0):
                a, b = rnd.sample(list(pages), 2)
                links.setdefault((a, b), {}).setdefault(rnd.choice(['signal', 'supply', 'open']), []).append(f'NET_{rnd.randint(1, 99)}')
            items, boxes, paper, _ = st.front_page({'parts': {}}, 'x', pages, {f'Block {i}': 'A' for i in range(n)}, links, {})
            self.assertEqual(set(boxes), set(pages))
            rects = [(x, y, x + w, y + h) for x, y, w, h in boxes.values()]
            for i, a in enumerate(rects):
                self.assertTrue(a[2] < paper[1] - 10 and a[3] < paper[2] - 10, (n, a, paper))
                for b in [*rects[i + 1:], (paper[1] - 118, paper[2] - 46, paper[1], paper[2])]:
                    self.assertFalse(a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3], (n, a, b))
            words = ' '.join(x[1] for x in items if x[0] == 'text')
            for kinds in links.values():
                for net in (x for k, v in kinds.items() if k != 'supply' for x in v):
                    self.assertIn(net, words)

    def test_a_big_part_shows_the_pins_in_use(self):
        self.line()
        self.assertEqual(self.build()[0], 0)
        text = self.sheet('processor').read_text()
        self.assertIn('30 open pins not drawn', text)
        self.assertEqual(len(st.kids(st.parse(text), 'no_connect')), 0)
        self.line(extra='')
        self.table.write_text(self.table.read_text().replace('value = "EXCPU"', 'value = "EXCPU"\ncompact = false'))
        self.build('--force')
        text = self.sheet('processor').read_text()
        self.assertNotIn('open pins not drawn', text)
        self.assertEqual(len(st.kids(st.parse(text), 'no_connect')), 30)

    def test_a_rating_is_kept_but_not_printed(self):
        self.line()
        self.build()
        tree = st.parse(self.sheet('input').read_text())
        found = [p for s in st.kids(tree, 'symbol') for p in st.kids(s, 'property') if p[1] == 'Rating' and p[2] == 'X7R 25 V']
        self.assertEqual(len(found), 1)
        self.assertIn('hide', st.dump(found[0]))
        self.table.write_text(self.table.read_text().replace('value = "1 uF"', 'value = "1 uF X7R"'))
        self.assertRegex(self.run_cmd('lint', self.table, '--symbols', self.d)[1], 'DRAWING +C1: dielectric or tolerance')

    @unittest.skipUnless(shutil.which('kicad-cli'), 'kicad-cli not installed')
    def test_kicad_reads_a_path_and_a_big_part_back(self):
        self.line()
        self.build()
        n = self.d / 'k.net'
        subprocess.run(['kicad-cli', 'sch', 'export', 'netlist', '--format', 'kicadsexpr', '-o', str(n), str(self.out)], check=True, capture_output=True)
        code, out = self.run_cmd('check', self.table, n)
        self.assertEqual(code, 0, out)

    def test_an_edited_sheet_is_not_overwritten(self):
        self.two_blocks()
        self.build()
        self.sheet('load').write_text(self.sheet('load').read_text() + '\n')
        code, out = self.build()
        self.assertEqual(code, 2)
        self.assertIn('edited since', out)

    def test_lint_says_what_makes_a_sheet_hard_to_read(self):
        self.two_blocks()
        code, out = self.run_cmd('lint', self.table, '--symbols', self.d)
        self.assertEqual(code, 0, out)
        self.assertRegex(out, "DRAWING .*'Supply'.*notes")
        self.assertNotRegex(out, "DRAWING .*'Load'.*notes")

    def test_build_never_overwrites_a_persons_edits(self):
        self.good_table()
        self.build()
        self.out.write_text(self.out.read_text() + '\n')
        code, out = self.build()
        self.assertEqual(code, 2)
        self.assertIn('edited since', out)
        self.assertEqual(self.build('--force')[0], 0)
        (self.out.parent / 'theirs.kicad_sch').write_text('(kicad_sch)')
        code, _ = self.run_cmd('build', self.table, '-o', self.out.parent / 'theirs.kicad_sch', '--symbols', self.d)
        self.assertEqual(code, 2)

    def test_build_refuses_a_bad_table(self):
        code, out = self.build()
        self.assertEqual(code, 1)
        self.assertFalse(self.out.exists())

    def test_check_accepts_a_match_under_other_net_names(self):
        self.assertEqual(self.check(GOOD)[0], 0)
        renamed = {('Net-(U1-OUT)' if k == '+3V3' else k): v for k, v in GOOD.items()}
        self.assertEqual(self.check(renamed)[0], 0)

    def test_check_finds_each_kind_of_difference(self):
        for nodes, want in (
                ({**GOOD, '+3V3': ['U1.3'], 'X': ['R1.1']}, 'net +3V3 is not one connection'),
                ({**GOOD, 'GND': ['U1.2', 'R1.2', 'U1.3'], '+3V3': ['R1.1']}, 'also reaches U1.3'),
                ({'+5V': ['U1.1'], 'GND': ['U1.2', 'R1.2'], '+3V3': ['U1.3', 'R1.1', 'U1.4']}, 'U1.4 is NC in the table'),
                ({**GOOD, '+3V3': ['U1.3']}, 'nothing: R1.1')):
            code, out = self.check(nodes)
            self.assertEqual(code, 1, want)
            self.assertIn(want, out)

    def test_check_finds_wrong_values_and_parts(self):
        code, out = self.check(GOOD, comps=(('U1', 'EXR33', 'EXR33-B', 'x:y'), ('R1', '1k', 'EX10K', 'x:r'), ('C9', '1u', '', '')))
        self.assertEqual(code, 1)
        for want in ('U1 mpn', "R1 value: table '10k', schematic '1k'", 'C9 is in the schematic but not in the table'):
            self.assertIn(want, out)

    @unittest.skipUnless(shutil.which('kicad-cli'), 'kicad-cli not installed')
    def test_kicad_reads_the_drawing_back(self):
        self.good_table()
        self.build()
        n = self.d / 'k.net'
        subprocess.run(['kicad-cli', 'sch', 'export', 'netlist', '--format', 'kicadsexpr', '-o', str(n), str(self.out)],
                       check=True, capture_output=True)
        code, out = self.run_cmd('check', self.table, n)
        self.assertEqual(code, 0, out)

    @unittest.skipUnless(shutil.which('kicad-cli'), 'kicad-cli not installed')
    def test_kicad_reads_two_sheets_and_an_amplifier_back(self):
        self.two_blocks()
        self.build()
        n = self.d / 'k.net'
        subprocess.run(['kicad-cli', 'sch', 'export', 'netlist', '--format', 'kicadsexpr', '-o', str(n), str(self.out)], check=True, capture_output=True)
        code, out = self.run_cmd('check', self.table, n)
        self.assertEqual(code, 0, out)


if __name__ == '__main__':
    unittest.main()
