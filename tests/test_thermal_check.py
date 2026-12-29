"""Run: python3 -m unittest discover -s tests   (from the repository root)
Expected values are hand calculations written next to each assertion."""
import copy, io, sys, tomllib, unittest
from contextlib import redirect_stdout
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent / 'plugin' / 'scripts'))
import thermal_check as tc  # noqa: E402
from worksheet import Sheet  # noqa: E402

ROOT = HERE.parent / 'plugin'
TEMPLATE = ROOT / 'templates' / 'thermal.toml'
BASE = tomllib.loads(TEMPLATE.read_text().replace('PLACEHOLDER: ', ''))


def rows(d):
    s = Sheet()
    tc.rows(d, s)
    return {r['row']: r for r in s.rows}


def changed(fn):
    d = copy.deepcopy(BASE)
    fn(d)
    return rows(d)


OPEN_AIR = {'ambient': {'max_c': 45, 'source': 'x'}, 'heat': {'in_w': 1, 'source': 'x'},
            'part': [{'ref': 'U1', 'power': 1, 'path': 'air', 'tj_max': 125, 'source': 'x', 'rth': [{'what': 'ja', 'k_w': 60, 'source': 'x'}]}]}


class Model(unittest.TestCase):
    def test_box_heat_by_hand(self):
        # one front of 0.1 x 0.1 m at 60 C in 40 C, painted: h = 1.42 x (20 / 0.1)^0.25 = 5.340;
        # radiation 0.9 x 5.67e-8 x (333.15^4 - 313.15^4) = 137.9 W/m2; (5.340 x 20 + 137.9) x 0.01 = 2.447 W
        box = {'outside': [100, 100, 100], 'finish': 'painted', 'covered': ['back', 'left', 'right', 'top', 'bottom']}
        self.assertAlmostEqual(tc.box_heat(60, 40, box, 0), 2.447, places=2)

    def test_against_a_finer_model(self):
        # Tank heater box of evals S65, 17.6 W: an independent 5 mm grid model gave wall 69.7, air 80.2, hottest 86.4, Q1 119.2 C
        d = {'ambient': {'max_c': 45}, 'box': {'outside': [160, 120, 70], 'wall': 2.5, 'material': 'aluminium', 'finish': 'painted', 'covered': ['back']},
             'part': [{'ref': 'Q1', 'power': 12, 'path': 'box', 'spot_mm': 15, 'rth': [{'what': 'jc', 'k_w': 2.1}, {'what': 'pad', 'k_w': 0.7}]},
                      {'ref': 'rest', 'power': 5.6, 'path': 'air'}]}
        r = tc.solve(d)
        for got, want in ((r['wall'], 69.7), (r['air'], 80.2), (r['parts']['Q1']['spot'], 86.4), (r['parts']['Q1']['t'], 119.2)):
            self.assertLess(abs(got - want), 0.1 * (want - 45))
        d['box']['finish'] = 'bare aluminium'                       # there: wall 91.2, air 101.8
        r = tc.solve(d)
        self.assertLess(abs(r['wall'] - 91.2), 5)

    def test_spreading(self):
        # r2 = sqrt(0.16 x 0.12 / pi) = 78.2 mm; ln(78.2 / 7.5) / (2 pi x 130 x 0.0025) = 1.148 K/W
        box = {'outside': [160, 120, 70], 'wall': 2.5, 'material': 'aluminium'}
        self.assertAlmostEqual(tc.spreading(box, 0.015), 1.148, places=3)

    def test_altitude_and_sun_heat_the_box(self):
        base = tc.solve(BASE)['wall']
        for change in (('ambient', {'altitude_m': 3000}), ('box', {'sun_w_m2': 1000, 'sun_area_m2': 0.015}), ('box', {'finish': 0.1})):
            d = copy.deepcopy(BASE)
            d[change[0]].update(change[1])
            self.assertGreater(tc.solve(d)['wall'], base, change)
        self.assertAlmostEqual(tc.pressure_ratio(3000), 0.692, places=3)


class Verdicts(unittest.TestCase):
    def test_open_air(self):
        # 45 + 60 = 105 C, limit 115 (policy): 10 K left is less than 15: not a pass
        r = rows(OPEN_AIR)['U1: junction']
        self.assertEqual((r['value'], r['status']), (105.0, 'UNVERIFIED'))
        d = copy.deepcopy(OPEN_AIR)
        d['part'][0].update(evidence='measured: T7, 2026-12-20', t_found=101)
        self.assertEqual(rows(d)['U1: junction']['status'], 'PASS')
        d['part'][0]['t_found'] = 118
        self.assertEqual(rows(d)['U1: junction']['status'], 'FAIL')
        d = copy.deepcopy(OPEN_AIR)
        d['ambient']['max_c'] = 30                                   # 90 C, 25 K left
        self.assertEqual(rows(d)['U1: junction']['status'], 'PASS')
        d['part'][0]['rth'][0]['source'] = 'typical'
        self.assertEqual(rows(d)['U1: junction']['status'], 'UNVERIFIED')

    def test_plate(self):
        d = {'ambient': {'max_c': 40, 'source': 'x'}, 'plate': {'max_c': 85, 'source': 'x'}, 'heat': {'in_w': 0.5, 'source': 'x'},
             'part': [{'ref': 'D2', 'power': 0.5, 'path': 'plate', 'tj_max': 150, 'source': 'x', 'rth': [{'what': 'j to plate', 'k_w': 70, 'source': 'x'}]}]}
        self.assertEqual(rows(d)['D2: junction']['value'], 120.0)    # 85 + 0.5 x 70
        self.assertEqual(rows(d)['D2: junction']['status'], 'FAIL')

    def test_heat_nobody_listed(self):
        k = 'heat of all parts against the balance'
        self.assertEqual(rows(BASE)[k]['status'], 'PASS')            # 5 + 0.6 + 2 + 0.1 + 0.3 = 8 = 9 - 1
        self.assertEqual(changed(lambda d: d['heat'].update(in_w=12))[k]['status'], 'FAIL')
        self.assertEqual(changed(lambda d: d.pop('heat'))['heat balance']['status'], 'UNVERIFIED')

    def test_module_derating(self):
        # 70 % load: 50 + 30 / 2.5 = 62 C; 40 %: 74 C
        r = changed(lambda d: d['part'][2]['derate'].update(load=0.7))['PS1: air around it']
        self.assertTrue(r['limit'].startswith('<= 62'))
        self.assertEqual(r['status'], 'FAIL')

    def test_life(self):
        air = tc.solve(BASE)['air']
        want = 5000 * 2 ** ((105 - air - 3) / 10)
        self.assertAlmostEqual(rows(BASE)['C1: life']['value'], want, delta=51)

    def test_heatsink_is_only_offered_when_it_helps(self):
        self.assertIn('heatsink that would do', changed(lambda d: d['part'][0].update(power=12)))
        r = changed(lambda d: d['part'][1].update(power=2))      # 45 K/W x 2 W on air at 45 C and up
        self.assertEqual(r['heatsink that would do']['value'], 'none')
        self.assertIn('U1', r['heatsink that would do']['note'])
        self.assertEqual(r['larger box that would do']['value'], 'none')
        r = changed(lambda d: d['part'][2].update(power=4))['larger box that would do']['value']
        d = copy.deepcopy(BASE)
        d['part'][2]['power'] = 4
        d['box']['outside'] = [int(v) for v in r.split(' x ')]
        self.assertGreaterEqual(tc.tightest(d, tc.solve(d))[0], 15)

    def test_limit_without_a_source_does_not_fail(self):
        r = changed(lambda d: d['box'].update(touch_max_c=50, touch_source='from memory'))
        self.assertEqual(r['hottest place outside']['status'], 'UNVERIFIED')
        self.assertNotIn('touch', r['tightest margin']['note'])
        self.assertEqual(changed(lambda d: d['box'].update(touch_max_c=50))['hottest place outside']['status'], 'FAIL')

    # 100 x 50 mm, both sides, 10 W/m2K: 1 / (10 x 0.005 x 2) = 10 K/W. Ten resistors of 0.2 W and U1 with 1 W: 3 W, 30 K
    SHARED = {'ambient': {'max_c': 40, 'source': 'x'}, 'heat': {'in_w': 3, 'source': 'x'},
              'board': [{'ref': 'main', 'size_mm': [100, 50], 'source': 'x'}],
              'part': [{'ref': 'R1-R10', 'count': 10, 'power': 0.2, 'path': 'board', 'tj_max': 155, 'not_silicon': True, 'source': 'x',
                        'rth': [{'what': 'film to board', 'k_w': 50, 'source': 'x'}]},
                       {'ref': 'U1', 'power': 1, 'path': 'board', 'tj_max': 125, 'source': 'x', 'rth': [{'what': 'junction to board', 'k_w': 15, 'source': 'x'}]}]}

    def test_parts_share_the_rise_of_their_board(self):
        r = rows(self.SHARED)
        self.assertEqual(r['heat of all parts against the balance']['value'], 3.0)
        self.assertEqual(r['main: average']['value'], 70.0)
        self.assertEqual(r['R1-R10: junction']['value'], 80.0)                       # 70 + 0.2 x 50, not + 2 W x 50
        self.assertEqual((r['U1: junction']['value'], r['U1: junction']['status']), (85.0, 'PASS'))
        self.assertIn('boards give off 20 % less', r['tightest margin']['note'])

    def test_board_limits_use_the_board_not_the_air(self):
        d = copy.deepcopy(self.SHARED)
        d['part'].append({'ref': 'C1', 'power': 0, 'path': 'board', 'air_max': 65, 'source': 'x'})
        self.assertEqual(rows(d)['C1: board under it']['status'], 'FAIL')

    def test_resistance_to_air_on_a_board_counts_the_board_twice(self):
        d = copy.deepcopy(self.SHARED)
        d['part'][1]['rth'][0]['what'] = 'junction to air'
        r = rows(d)['U1: junction']
        self.assertEqual(r['status'], 'UNVERIFIED')
        self.assertIn('already contains a board', r['note'])

    def test_board_in_a_box_heats_the_air_of_the_box(self):
        d = copy.deepcopy(BASE)
        air = tc.solve(d)['air']
        d['board'] = [{'ref': 'main', 'k_w': 8, 'source': 'x'}]
        d['part'][1].update(path='board', rth=[{'what': 'junction to board', 'k_w': 20, 'source': 'x'}])
        r = tc.solve(d)
        self.assertAlmostEqual(r['air'], air)
        self.assertAlmostEqual(r['parts']['U1']['t'], air + 0.6 * 8 + 0.6 * 20)

    def test_board_that_is_not_there(self):
        d = copy.deepcopy(self.SHARED)
        d['part'][1]['board'] = 'other'
        with self.assertRaises(ValueError):
            rows(d)
        del d['part'][1]['board'], d['board']
        with self.assertRaises(ValueError):
            rows(d)

    def test_what_if(self):
        d = copy.deepcopy(BASE)
        for x in ('box.finish=0.1', 'PS1.derate.load=0.2', 'box.material=steel'):
            tc.change(d, x)
        self.assertEqual((d['box']['finish'], d['part'][2]['derate']['load'], d['box']['material']), (0.1, 0.2, 'steel'))

    def test_template(self):
        with redirect_stdout(io.StringIO()):
            code = tc.main([str(TEMPLATE), '--policy', str(ROOT / 'templates' / 'policy.toml')])
        self.assertEqual(code, 3)
        p = tc.load_policy(ROOT / 'templates' / 'policy.toml')[0]
        self.assertEqual(p, tc.DEFAULTS)


if __name__ == '__main__':
    unittest.main()
