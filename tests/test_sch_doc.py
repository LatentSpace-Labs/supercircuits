"""Run: python3 -m unittest discover -s tests   (from the repository root)
The sheets need KiCad; everything else is tested without it."""
import contextlib, io, os, re, shutil, sys, tempfile, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'plugin' / 'scripts'))
import sch_doc as sd  # noqa: E402
import sch_tool as st  # noqa: E402

CONNECTIONS = '''[board]
title = "Made-up"
driven = ["+5V", "GND"]
[parts.J1]
value = "in"
mpn = "EXJ"
footprint = "x:j"
block = "Input"
names = { 1 = "1:passive", 2 = "2:passive", 3 = "3:passive" }
pins = { 1 = "+5V", 2 = "GND", 3 = "EN" }
[parts.U1]
value = "EXR33"
mpn = "EXR33"
footprint = "x:y"
source = "p.2"
block = "Supply"
names = { 1 = "IN:power_in", 2 = "GND:power_in", 3 = "EN:input" }
pins = { 1 = "+5V", 2 = "GND", 3 = "EN" }
[blocks."Input"]
notes = ["EN is 5 V tolerant."]
[blocks."Supply"]
purpose = "Makes the supply."
notes = ["U1 starts when EN is high."]
'''
TIMING = '''```timing
title = "Start"
basis = "calculated"
unit = "ms"
range = [0, 10]
phases = [ { at = 0, text = "off" }, { at = 2, text = "on" } ]
[[signal]]
name = "EN"
edges = [2, 8]
[[signal]]
name = "OUT"
points = [[2, 0], [4, 5]]
levels = [ { at = 4.5, text = "good" } ]
spans = [ { from = 2, to = 4, text = "2 ms" } ]
notes = [ { at = 5, text = "up" } ]
```
'''
FLOW = '''```flow
title = "Faults"
basis = "proposed"
[[node]]
id = "a"
at = [0, 0]
kind = "wait"
text = "Off"
[[node]]
id = "b"
at = [0, 1]
kind = "decision"
text = "EN high?"
[[node]]
id = "c"
at = [1, 1]
kind = "fault"
text = "Fault"
[[edge]]
from = "a"
to = "b"
[[edge]]
from = "b"
to = "c"
text = "trip"
[[edge]]
from = "c"
to = "a"
dashed = true
[[group]]
text = "1 Start"
nodes = ["a", "b"]
```
'''
PLOT = '''```plot
title = "Bode"
basis = "simulated, typical"
x = "Frequency, Hz"
y = "Gain, dB"
log = "x"
limits = [ { at = 0, text = "0 dB" } ]
[[line]]
name = "gain"
csv = "gain.csv"
columns = [1, 2]
```
'''
SOURCE = f'''Title: Made-up board      Design revision: B
Connections: design/connections.toml   Schematic: hw/b.kicad_sch

# Overview
{{{{contents}}}}
A **small** board [REQ-P1].

# Schematic
{{{{sheets}}}}

# Power-up
{TIMING}
# States and controls
| State | Entered when |
|---|---|
| Off | EN low |
{FLOW}
# Faults
None detected by hardware.

# Connectors
{{{{connectors}}}}

# Analysis results
{PLOT}
# Still to confirm on the bench
- Start time

# Changes in this revision
First issue.

# Parts list
{{{{bom}}}}
'''


class DocTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)
        for f in ('design', 'hw', 'docs'):
            (self.d / f).mkdir()
        (self.d / 'design/connections.toml').write_text(CONNECTIONS)
        (self.d / 'hw/b.kicad_sch').write_text('(kicad_sch)')
        (self.d / 'gain.csv').write_text('f,db\n10,20\n100,0\n1000,-20\n')
        self.src = self.d / 'docs/schematic.md'
        self.src.write_text(SOURCE)

    def run_(self, cmd, *extra):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = sd.main([cmd, str(self.src), '--root', str(self.d), *extra])
        return code, out.getvalue()

    def swap(self, old, new):
        self.assertIn(old, SOURCE)
        self.src.write_text(SOURCE.replace(old, new))
        return self.run_('check')

    def test_a_complete_document_passes(self):
        code, out = self.run_('check')
        self.assertEqual(code, 0, out)
        self.assertIn('0 FAIL, 2 sheets with 2 figures, 3 drawings', out)
        self.assertNotIn('LOOK', out.replace('LOOK  parts list', ''))

    def test_the_schematic_comes_first(self):
        self.src.write_text(SOURCE.replace('# Schematic\n', '# Results\nNone yet.\n\n# Schematic\n'))
        code, out = self.run_('check')
        self.assertEqual(code, 0, out)
        self.assertRegex(out, 'LOOK .*before the schematic: Results')

    def test_figures_of_one_sheet_are_sized_to_share_a_page(self):
        fig = '<p>What it does.</p><svg class="sheet" xmlns="x" viewBox="1.00 2.00 200.00 100.00" style="width:100%; max-height:80mm"><g/></svg>' + '<li>note</li>' * 6
        high = [int(re.search(r'max-height:(\d+)mm', f)[1]) for f in sd.fit([fig, fig])]
        self.assertTrue(all(56 <= h < 80 for h in high), high)
        self.assertEqual(sd.fit([fig]), [fig])
        self.assertEqual(sd.fit([fig] * 4), [fig] * 4)            # too much for a page: left alone

    def test_each_gap_is_named(self):
        for old, new, want in (
                ('# Faults\nNone detected by hardware.\n', '', 'no section on "Protection and faults"'),
                ('- Start time\n', '', 'is empty'),
                ('{{sheets}}', '{{sheet: Input}}', "block 'Supply' is not in the document"),
                ('{{sheets}}', '{{sheets}}\n{{sheet: Outputs}}', 'no such block'),
                ('basis = "calculated"\n', '', "'Start' has no basis"),
                ('edges = [2, 8]', 'edges = [8, 2]', 'forward in time'),
                ('to = "c"', 'to = "d"', "'d' is no node"),
                ('gain.csv', 'none.csv', 'none.csv is not there'),
                ('First issue.', 'What changed: <what and why>', 'left from the template'),
                ('First issue.', '![Loop](loop.png)', 'no "| basis: ..."'),
                ('Design revision: B', '', 'no "Design revision:" line')):
            with self.subTest(want):
                code, out = self.swap(old, new)
                self.assertEqual(code, 1, out)
                self.assertIn(want, out)

    def test_a_section_may_say_why_it_is_not_there(self):
        code, out = self.swap('# Faults\nNone detected by hardware.', '# Protection\nNot applicable: passive board.')
        self.assertEqual(code, 0, out)

    def test_a_block_without_notes_fails(self):
        (self.d / 'design/connections.toml').write_text(CONNECTIONS.replace('notes = ["EN is 5 V tolerant."]\n', ''))
        code, out = self.run_('check')
        self.assertEqual(code, 1)
        self.assertIn("block 'Input' has no notes", out)

    def test_what_changed_since_the_last_revision(self):
        old = self.d / 'revisions/A/design'
        old.mkdir(parents=True)
        (old / 'connections.toml').write_text(CONNECTIONS.replace('value = "EXR33"', 'value = "EXR50"'))
        self.src.write_text(SOURCE.replace('Design revision: B', 'Design revision: B      Previous: revisions/A'))
        doc = sd.Doc(self.src, self.d)
        self.assertEqual((doc.changed('Supply'), doc.changed('Input')), (['U1'], []))
        self.assertIn('changed since A: U1', doc.sheet('Supply', {}, 3))
        self.assertIn('unchanged since A', doc.sheet('Input', {}, 2))

    def test_connector_table_says_where_each_pin_goes(self):
        table = sd.Doc(self.src, self.d).connectors()
        self.assertIn('<td>3</td><td>EN</td><td>U1.3</td>', table)
        self.assertIn('supply or return', table)

    def test_a_name_keeps_the_number_that_belongs_to_it(self):
        for name, want in (('5 V and 3.3 V supplies', '5 V and 3.3 V supplies'), ('1. Input', 'Input'), ('12) Outputs', 'Outputs'), ('3.3 V supply', '3.3 V supply')):
            self.assertEqual(sd.plain(name), want)
        self.assertEqual(sd.plain('2 Trip latch', ['1 Input', '2 Trip latch']), 'Trip latch')
        self.assertEqual(sd.plain('5 V supply', ['Input', '5 V supply']), '5 V supply')

    def test_parts_list_takes_specification_and_price_from_the_bom(self):
        self.assertNotIn('Specification', sd.Doc(self.src, self.d).bom())
        (self.d / 'bom.csv').write_text('refs,qty,mpn,spec,unit_usd,price_basis\nU1,1,EXR33,"Regulator 3.3 V, 1 A",0.40,estimate\nJ1,1,EXJ,,,\n')
        table = sd.Doc(self.src, self.d).bom()
        for want in ('Specification', 'Regulator 3.3 V, 1 A', '0.40 USD', 'Price basis', 'estimate'):
            self.assertIn(want, table)
        self.assertNotIn('LOOK  parts list', self.run_('check')[1])
        (self.d / 'bom.csv').write_text('Reference,MPN,Specification\nU1,EXR50,x\n')
        out = self.run_('check')[1]
        self.assertIn('U1 is EXR33 in the table and EXR50 in the BOM', out)
        self.assertIn('not in the BOM: J1', out)

    def test_a_bom_that_is_named_must_be_there(self):
        code, out = self.swap('Design revision: B', 'Design revision: B\nBOM: parts/bom.csv')
        self.assertEqual(code, 1)
        self.assertIn('bom.csv is not there', out)

    def test_drawings_are_svg_and_the_text_is_escaped(self):
        for kind, text, want in (('timing', TIMING, 'polyline'), ('flow', FLOW, 'marker-end'), ('plot', PLOT, 'Gain, dB')):
            art = sd.Doc(self.src, self.d).drawing(kind, text.split('\n', 1)[1].rsplit('```', 1)[0].replace('Start', 'a<b'))[1]
            self.assertTrue(art.startswith('<svg'))
            self.assertIn(want, art)
        self.assertEqual(sd.inline('a < b **c** `x_y`'), 'a &lt; b <b>c</b> <code>x_y</code>')

    def test_without_kicad_it_says_so(self):
        saved = dict(os.environ)
        self.addCleanup(lambda: (os.environ.clear(), os.environ.update(saved)))
        os.environ['PATH'] = str(self.d)
        os.environ.pop('KICAD_CLI', None)
        code, out = self.run_('build', '--no-pdf')
        self.assertEqual(code, 2)
        self.assertIn('kicad-cli is not installed', out)

    def test_figures_beside_each_other_are_cut_apart(self):
        def text(words, x, y):
            return ['text', words, ['at', str(x), str(y), '0']]
        tree = ['kicad_sch', text('Figure A: One', 20, 20), text('Figure B: Two', 21, 100), text('Figure C: Three', 160, 20)]
        for x, y in ((40, 40), (40, 120), (180, 40), (200, 150)):
            tree.append(['wire', ['pts', ['xy', str(x), str(y)], ['xy', str(x + 5), str(y)]]])
        got = dict(sd.figures_on(tree))
        self.assertEqual(list(got), ['One', 'Two', 'Three'])
        self.assertEqual({k: sd.drawn_box(tree, a) for k, a in got.items()}, {'One': (37, 37, 48, 43), 'Two': (37, 117, 48, 123), 'Three': (177, 37, 208, 153)})
        self.assertEqual(sd.figures_on(['kicad_sch']), [(None, sd.EVERYWHERE)])

    @unittest.skipUnless(shutil.which('kicad-cli'), 'kicad-cli not installed')
    def test_the_whole_document_with_drawn_sheets(self):
        (self.d / 'hw/b.kicad_sch').unlink()
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(st.main(['build', str(self.d / 'design/connections.toml'), '-o', str(self.d / 'hw/b.kicad_sch')]), 0, out.getvalue())
        code, out = self.run_('build', '--no-pdf')
        self.assertEqual(code, 0, out)
        page = (self.d / 'docs/schematic.html').read_text()
        self.assertEqual(page.count('class="sheet"'), 2)
        self.assertNotIn('not drawn', page)
        self.assertIn('U1 starts when EN is high.', page)

    @unittest.skipUnless(shutil.which('kicad-cli'), 'kicad-cli not installed')
    def test_two_figures_of_one_sheet_are_cut_apart(self):
        table = self.d / 'design/connections.toml'
        table.write_text(CONNECTIONS.replace('[blocks."Input"]\n', '[blocks."Input"]\nsheet = "All"\n').replace('[blocks."Supply"]\n', '[blocks."Supply"]\nsheet = "All"\n'))
        (self.d / 'hw/b.kicad_sch').unlink()
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(st.main(['build', str(table), '-o', str(self.d / 'hw/b.kicad_sch')]), 0, out.getvalue())
        found = sd.kicad_svgs(self.d / 'hw/b.kicad_sch')
        self.assertLessEqual({'Input', 'Supply'}, set(found))
        a, b = ([float(v) for v in re.search(r'viewBox="([^"]+)"', found[k])[1].split()] for k in ('Input', 'Supply'))
        self.assertLessEqual(a[1] + a[3], b[1] + 1)


if __name__ == '__main__':
    unittest.main()
