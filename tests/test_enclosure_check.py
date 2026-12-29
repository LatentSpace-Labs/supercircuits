"""Run: python3 -m unittest discover -s tests   (from the repository root)
Expected values are hand calculations written next to each assertion."""
import copy, io, sys, tempfile, tomllib, unittest
import xml.etree.ElementTree as ET
from contextlib import redirect_stdout
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent / 'plugin' / 'scripts'))
import enclosure_check as ec  # noqa: E402

ROOT = HERE.parent / 'plugin'
TEMPLATE = ROOT / 'templates' / 'enclosure.toml'
SOURCED = TEMPLATE.read_text().replace('PLACEHOLDER: ', '').replace('open = [', 'open_note = [')
BASE = tomllib.loads(SOURCED)


def rows(d, root=ROOT):
    return {r['row']: r for r in ec.check(d, root)[1].rows}


def changed(fn):
    d = copy.deepcopy(BASE)
    fn(d)
    return rows(d)


class Fit(unittest.TestCase):
    def test_sourced_template_passes(self):
        self.assertEqual({r['status'] for r in rows(BASE).values()}, {'PASS'})

    def test_height(self):
        # 60 - (8 + 1.6 + 30 + 1) = 19.4; in a 41 mm box 0.4, less than 0.5 + 0.3 + 1.0
        self.assertEqual(rows(BASE)['C1 to the lid']['value'], 19.4)
        r = changed(lambda d: d['box'].update(inside=[150, 100, 41]))['C1 to the lid']
        self.assertEqual((r['value'], r['status']), (0.4, 'FAIL'))

    def test_part_over_the_edge(self):
        # J1 at x 6, 12 wide: edge at 0. Moved to x 4 it stands 2 over: 15 - 2 = 13
        self.assertEqual(changed(lambda d: d['part'][1].update(at=[4, 20]))['board to left wall']['value'], 13.0)

    def test_solder_side_voltage(self):
        # 5.5 - 0.5 - 0.3 = 4.7 against 4; against 5 it fails
        self.assertEqual(rows(BASE)['mains solder joints (230 V) to floor']['value'], 4.7)
        self.assertEqual(changed(lambda d: d['live'][0].update(need=5))['mains solder joints (230 V) to floor']['status'], 'FAIL')
        self.assertEqual(changed(lambda d: d['live'][0].pop('need_source'))['mains solder joints (230 V) to floor']['status'], 'UNVERIFIED')

        r = changed(lambda d: d['live'][0].pop('need'))['mains solder joints (230 V) to floor']
        self.assertEqual((r['value'], r['status']), (4.7, 'UNVERIFIED'))

    def test_exactly_enough_is_enough(self):
        # 4.3 - 2.5 is 1.7999999999999998 in binary
        self.assertEqual(changed(lambda d: d['board'].update(standoff=4.3))['underside of the board to the floor']['status'], 'PASS')

    def test_post(self):
        self.assertEqual(changed(lambda d: d['post'][0].update(at=[12, 12]))['post lid screw post']['status'], 'FAIL')

    def test_metal_box_needs_bonds(self):
        self.assertEqual(changed(lambda d: d['box'].pop('bond_lid'))['lid bonded to earth']['status'], 'FAIL')
        self.assertNotIn('lid bonded to earth', changed(lambda d: d['box'].update(material='plastic')))

    def test_layout_table_is_compared(self):
        with tempfile.TemporaryDirectory() as t:
            (Path(t) / 'board.toml').write_text('[board]\noutline = [120, 82]\nholes = [{ at = [5, 5] }]\n')
            d = copy.deepcopy(BASE)
            d['board']['file'] = 'board.toml'
            r = rows(d, Path(t))
        self.assertEqual(r['outline same as the layout table']['status'], 'FAIL')
        self.assertEqual(r['mounting holes same as the layout table']['status'], 'FAIL')


class Openings(unittest.TestCase):
    def test_ip(self):
        for have, need, ok in (('IP66', 'IP65', True), ('IP65', 'IP66', False), ('IP68', 'IP65', False), ('IP66/IP68', 'IP65', True),
                               ('IP67', 'IP54', True), ('IP54', 'IP65', False), ('IP68', 'IP67', True), ('IP65', 'IP67', False)):
            self.assertEqual(ec.ip_ok(have, need), ok, (have, need))

    def test_hole_without_a_rated_part(self):
        self.assertEqual(changed(lambda d: d['opening'][1].pop('ip'))['LED1 light: seal']['status'], 'FAIL')

    def test_play(self):
        # (7 - 5) / 2 = 1.0 = 0.5 + 0.3 + 0.2; with a 6 mm hole 0.5
        self.assertEqual(rows(BASE)['LED1 light: play around LED1']['status'], 'PASS')
        self.assertEqual(changed(lambda d: d['opening'][1].update(d=6))['LED1 light: play around LED1']['status'], 'FAIL')

    def test_button_over_a_tall_part(self):
        def f(d):                                   # lid at 60, button 25 deep reaches 35; C1 is 40.6 high
            d['opening'].append({'name': 'button', 'face': 'lid', 'at': [75, 50], 'd': 16, 'nut_d': 20, 'depth': 25, 'ip': 'IP65', 'source': 'x'})
        self.assertIn('C1', changed(f)['button: room behind']['note'])

    def test_part_on_a_wall_needs_its_screw(self):
        k = 'C1: fixing to the top wall'
        self.assertEqual(changed(lambda d: d['part'][0].update(touches='top'))[k]['status'], 'UNVERIFIED')
        self.assertNotIn(k, changed(lambda d: d['part'][0].update(touches='top', fixing='clip')))

    def test_part_not_chosen_is_one_line(self):
        r = changed(lambda d: d['opening'][0].update(source='PLACEHOLDER: not chosen', ip='IP54'))
        self.assertEqual([k for k in r if k.startswith('mains gland')], ['mains gland: seal', 'mains gland: part not known'])

    def test_cable_and_nuts(self):
        self.assertEqual(changed(lambda d: d['opening'][0].update(cable_d=13))['mains gland: cable']['status'], 'FAIL')
        r = changed(lambda d: d['opening'].append(dict(d['opening'][0], name='second', at=[58, 40])))
        self.assertEqual(r['second to mains gland']['value'], 1.0)      # 28 apart, nuts of 27


class Drawing(unittest.TestCase):
    def test_places_as_seen_from_outside(self):
        d = copy.deepcopy(BASE)
        hole = {'d': 5, 'ip': 'IP66', 'source': 'x', 'depth': 0}
        d['opening'] = [dict(hole, name=f, face=f, at=[20, 15]) for f in ec.FACES]
        x = ec.Box(d, ROOT)
        got = {f: tuple(round(v, 3) for v in ec.face_view(x, f)[2][0][1:]) for f in ec.FACES}
        # box 150 x 100 x 60, wall 2.5: outside 155 x 105 x 65. Mirrored faces count from the other side; walls have the lid at the top
        self.assertEqual(got, {'lid': (22.5, 17.5), 'back': (132.5, 17.5), 'left': (22.5, 47.5), 'right': (82.5, 47.5),
                               'top': (132.5, 47.5), 'bottom': (22.5, 47.5)})

    def draw(self, text):
        with tempfile.TemporaryDirectory() as t, redirect_stdout(io.StringIO()):
            f = Path(t) / 'e.toml'
            f.write_text(text)
            for name in ('board', 'hv-emc'):                     # the files that the template names as sources
                (Path(t) / 'design').mkdir(exist_ok=True)
                (Path(t) / 'design' / f'{name}.toml').write_text('')
            code = ec.main(['draw', str(f), '-o', f'{t}/mech'])
            return code, {p.name: p.read_text() for p in (Path(t) / 'mech').iterdir()}

    def test_mark_stays_until_all_pass(self):
        code, files = self.draw(SOURCED)
        self.assertEqual((code, sorted(files)), (0, ['left.dxf', 'left.svg', 'lid.dxf', 'lid.svg']))
        self.assertFalse(any('NOT FOR MANUFACTURE' in t for t in files.values()))
        code, files = self.draw(TEMPLATE.read_text())
        self.assertEqual(code, 3)
        self.assertTrue(all('NOT FOR MANUFACTURE' in t for t in files.values()))
        for name, text in files.items():
            if name.endswith('.svg'):
                ET.fromstring(text)
            else:
                self.assertEqual(len(text.strip().splitlines()) % 2, 0)       # DXF is pairs of code and value
                self.assertNotIn('HOLES', text.splitlines())
        self.assertIn('42.5', files['left.svg'])                               # height 40 + 2.5 wall, from the back

    def test_file_first_means_check(self):
        with redirect_stdout(io.StringIO()):
            self.assertEqual(ec.main([str(TEMPLATE)]), 3)

    def test_policy_and_defaults_agree(self):
        self.assertEqual(ec.load_policy(ROOT / 'templates' / 'policy.toml')[0], ec.DEFAULTS)


if __name__ == '__main__':
    unittest.main()
