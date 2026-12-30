"""Run: python3 -m unittest discover -s tests   (from the repository root)
Expected values are hand calculations written next to each assertion."""
import io, json, math, sys, unittest
from contextlib import redirect_stdout, redirect_stderr
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent / 'plugin' / 'scripts'))
import converter_check as cc  # noqa: E402
import worksheet  # noqa: E402

FX = HERE / 'fixtures' / 'converters'
ROOT = HERE.parent / 'plugin'
POLICY = ROOT / 'templates' / 'policy.toml'


def run(path, *extra):
    buf = io.StringIO()
    with redirect_stdout(buf):
        code = cc.main([str(path), '--json', *extra])
    out = json.loads(buf.getvalue())
    return code, {r['row']: r for r in out['rows']}, out['counts']


class Buck(unittest.TestCase):
    def setUp(self):
        self.code, self.rows, self.counts = run(FX / 'buck_review.toml', '--policy', str(POLICY))

    def test_ripple_at_vin_max(self):
        # dI = (28 - 5) * (5/28) / (10u * 470k) = 0.8739 A
        self.assertAlmostEqual(self.rows['ripple dI at Vin max, L min']['value'], 0.874, places=3)

    def test_normal_peak_fails_isat_margin(self):
        # Ipk = 2 + 0.874/2 = 2.437 A; needs 2.437 * 1.2 = 2.92 A > 2.5 A
        r = self.rows['L peak current, normal']
        self.assertAlmostEqual(r['value'], 2.437, places=3)
        self.assertEqual(r['status'], 'FAIL')

    def test_valley_limit_plus_ripple_saturates(self):
        # 3.5 + 0.874 = 4.374 A > 2.5 A
        r = self.rows['L peak current in current limit']
        self.assertAlmostEqual(r['value'], 4.374, places=3)
        self.assertEqual(r['status'], 'FAIL')

    def test_cin_rms_worst_duty(self):
        # D range 0.179..0.278 (eff 0.9 at 20 V); worst = 0.278: 2 * sqrt(0.278 * 0.722) = 0.896 A
        dmax = 5 / (20 * 0.9)
        self.assertAlmostEqual(self.rows['Cin RMS current']['value'], 2 * math.sqrt(dmax * (1 - dmax)), places=3)

    def test_missing_inputs_are_unverified_not_defaulted(self):
        self.assertEqual(self.rows['Cin 4u7 50V X7R 0805 effective C']['status'], 'UNVERIFIED')
        self.assertEqual(self.rows['phase margin at all corners']['status'], 'UNVERIFIED')
        self.assertEqual(self.rows['output ripple']['status'], 'UNVERIFIED')   # no spec.ripple_pp
        self.assertEqual(self.rows['input hot-plug ringing']['status'], 'UNVERIFIED')

    def test_defaults_are_shown_not_silent(self):
        self.assertIn('efficiency (assumed)', self.rows)   # fixture gives no efficiency
        self.assertNotIn('inductor tolerance (assumed)', self.rows)   # fixture gives tol = 0

    def test_exit_code_fail(self):
        self.assertEqual(self.code, 1)


class Boost(unittest.TestCase):
    def setUp(self):
        self.code, self.rows, _ = run(FX / 'boost_usb.toml')

    def test_input_current_exceeds_usb(self):
        # Iin = 2 A * 12 / (4.5 * 0.88) = 6.06 A > 3 A
        r = self.rows['source current']
        self.assertAlmostEqual(r['value'], 6.061, places=3)
        self.assertEqual(r['status'], 'FAIL')

    def test_rhp_zero(self):
        # D = 1 - 4.5*0.88/12 = 0.67; fRHPZ = 12 * 0.33^2 / (2 pi * 2.2u * 2) = 47.3 kHz
        self.assertAlmostEqual(self.rows['RHP zero at Vin min, Iout max']['value'], 47.27, delta=0.05)

    def test_peak_current(self):
        # dI at Vin min = 4.5 * 0.67 / (1.76u * 500k) = 3.426 A; Ipk = 6.061 + 1.713 = 7.774 A
        self.assertAlmostEqual(self.rows['L peak current, normal']['value'], 7.774, places=2)

    def test_boost_checks_cin(self):
        # no [[cin]] in the fixture: reported, not skipped
        self.assertEqual(self.rows['Cin']['status'], 'UNVERIFIED')

    def test_estimated_margin_is_not_evidence(self):
        self.assertEqual(self.rows['phase margin at all corners']['status'], 'UNVERIFIED')


class Template(unittest.TestCase):
    def test_template_runs_and_only_loop_and_sources_are_unverified(self):
        code, rows, counts = run(ROOT / 'templates' / 'converter.toml', '--policy', str(POLICY))
        self.assertEqual(counts['FAIL'], 0)
        self.assertEqual([k for k, r in rows.items() if r['status'] == 'UNVERIFIED'], ['phase margin at all corners', 'sources'])
        self.assertEqual(code, 3)


class Corners(unittest.TestCase):
    def test_partial_retention_gives_no_effective_c(self):
        s = worksheet.Sheet()
        caps = [{'name': 'a', 'c': 10e-6, 'retention': 0.5}, {'name': 'b', 'c': 100e-9}]
        self.assertEqual(cc.caps_effective(caps, 12, s, 'Cin'), 0.0)

    def test_fsw_range_uses_min_for_ripple_and_max_for_on_time(self):
        p = FX / '_fsw.toml'
        p.write_text((FX / 'buck_review.toml').read_text().replace('fsw = 470e3', 'fsw = [400e3, 540e3]'))
        try:
            _, rows, _ = run(p)
        finally:
            p.unlink()
        # ripple at 400 kHz: 23 * (5/28) / (10u * 400k) = 1.027 A; on-time at 540 kHz: (5/28) / 540k = 330.7 ns
        self.assertAlmostEqual(rows['ripple dI at Vin max, L min']['value'], 1.027, places=3)
        self.assertAlmostEqual(rows['on-time at Vin max']['value'], 330.7, places=1)


class CanItWork(unittest.TestCase):
    """The template, changed one line at a time. Its losses: 76 and 32 mohm in the switches, 20 mohm in the inductor, 3 A."""
    TEXT = (ROOT / 'templates' / 'converter.toml').read_text()

    def sheet(self, *changes):
        text = self.TEXT
        for old, new in changes:
            self.assertIn(old, text)
            text = text.replace(old, new, 1)
        p = FX / '_can.toml'
        p.write_text(text)
        try:
            return run(p)
        finally:
            p.unlink()

    DUTY = 'duty needed at Vin min, full load'

    def test_a_buck_below_its_output_fails_and_gets_no_sizing(self):
        for vin in ('[2.8, 13.2]', '[2.0, 3.0]', '[3.3, 13.2]'):
            code, rows, _ = self.sheet(('[10.8, 13.2]', vin))
            self.assertEqual((code, rows['input above output']['status']), (1, 'FAIL'), vin)
            self.assertNotIn('L RMS current', rows)

    def test_dropout_from_the_resistances(self):
        # D = (3.3 + 3 x 0.052) / (3.6 - 3 x 0.044) = 3.456 / 3.468 = 0.997: over 0.9, under 1.0
        code, rows, _ = self.sheet(('[10.8, 13.2]', '[3.6, 13.2]'))
        self.assertEqual((rows[self.DUTY]['value'], rows[self.DUTY]['status']), (0.997, 'FAIL'))
        code, rows, _ = self.sheet(('[10.8, 13.2]', '[3.6, 13.2]'), ('dmax = 0.9 ', 'dmax = 1.0 '))
        self.assertEqual(rows[self.DUTY]['status'], 'PASS')
        # at 3.5 V, 3.456 / 3.368 is above 1: not even a switch that stays on is enough
        code, rows, _ = self.sheet(('[10.8, 13.2]', '[3.5, 13.2]'), ('dmax = 0.9 ', 'dmax = 1.0 '))
        self.assertEqual((rows[self.DUTY]['value'], rows[self.DUTY]['status']), (None, 'FAIL'))

    def test_minimum_off_time(self):
        # 1 - 400 ns x 550 kHz = 0.78; at 4.5 V the stage needs 3.456 / 4.368 = 0.791
        rows = self.sheet(('[10.8, 13.2]', '[4.5, 13.2]'), ('dmax = 0.9 ', 'toff_min = 400e-9 '))[1]
        self.assertEqual((rows[self.DUTY]['value'], rows[self.DUTY]['status']), (0.791, 'FAIL'))

    def test_an_unknown_duty_limit_or_loss_is_not_a_pass(self):
        self.assertEqual(self.sheet(('dmax = 0.9 ', '# '))[1][self.DUTY]['status'], 'UNVERIFIED')
        self.assertEqual(self.sheet(('dcr_hot = 0.02', ''))[1][self.DUTY]['status'], 'UNVERIFIED')

    BOOST = (('"buck" ', '"boost" '), ('vout = 3.3', 'vout = 12'), ('iout_max = 3.0', 'iout_max = 1.0'), ('[10.8, 13.2]', '[4.5, 5.5]'))

    def test_boost(self):
        # x = 1 - D from 12 x^2 - (4.5 + 0.044) x + 0.096 = 0: x = 0.3563, D = 0.644
        rows = self.sheet(*self.BOOST)[1]
        self.assertEqual((rows[self.DUTY]['value'], rows[self.DUTY]['status']), (0.644, 'PASS'))
        rows = self.sheet(*self.BOOST[:3], ('[10.8, 13.2]', '[4.5, 13.2]'))[1]
        self.assertEqual(rows['input below output']['status'], 'FAIL')
        # 0.6 ohm in the inductor: 4.544^2 = 20.6 is less than 4 x 12 x 0.676 = 32.4, so no duty cycle reaches 12 V
        rows = self.sheet(*self.BOOST, ('dcr_hot = 0.02', 'dcr_hot = 0.6'))[1]
        self.assertEqual((rows[self.DUTY]['value'], rows[self.DUTY]['status']), (None, 'FAIL'))

    def test_boost_on_time_near_the_output(self):
        # (1 - 11.5 / 12) / 550 kHz = 75.8 ns, needs 125 ns
        change = (*self.BOOST[:3], ('[10.8, 13.2]', '[4.5, 11.5]'))
        r = self.sheet(*change)[1]['on-time at Vin max']
        self.assertEqual((r['value'], r['status']), (75.8, 'FAIL'))
        self.assertEqual(self.sheet(*change, ('dmax = 0.9 ', 'dmax = 0.9\nskips_cycles = "below 0.4 V at COMP" # '))[1]['on-time at Vin max']['status'], 'INFO')

    def test_a_limit_that_no_row_uses_is_named(self):
        r = self.sheet(('dmax = 0.9 ', 'dmax = 0.9\nskips_cycles = "yes" # '))[1]['values that no row uses']
        self.assertEqual(r['status'], 'UNVERIFIED')
        self.assertIn('controller.skips_cycles', r['note'])

    def test_full_load_must_fit_under_the_lowest_current_limit(self):
        # 3 A and half of 1.463 A ripple: 3.73 A
        name = 'current limit above the peak it must allow'
        self.assertEqual(self.sheet(('# ilim_peak_min = 4.2', 'ilim_peak_min = 3.5'))[1][name]['status'], 'FAIL')
        self.assertEqual(self.sheet(('# ilim_peak_min = 4.2', 'ilim_peak_min = 4.2'))[1][name]['status'], 'PASS')


class Flyback(unittest.TestCase):
    FLY = ('topology = "flyback"\nvin = [16, 32]\nvin_transient = 50\nvout = 12\niout_max = 0.5\nfsw = 100e3\nefficiency = 0.8\n{top}'
           '[transformer]\nlp = 10e-6\ntol = 0\nns_np = 0.5\nisat_hot = 6\nirms_rated = 3\n[controller]\nton_min = 300e-9\nilim_peak_max = 5\n'
           '[switch]\nvds = 150\n{corner}v_spike = 30\n[rectifier]\nvrrm_corner = 100\nvf = 0.5\nring = 1.0\n')

    def sheet(self, top='', corner='vds_corner = 135\n'):
        p = FX / '_fly.toml'
        p.write_text(self.FLY.format(top=top, corner=corner))
        try:
            return run(p)[1]
        finally:
            p.unlink()

    def test_discontinuous_by_hand(self):
        # P = 7.5 W, 75 uJ per cycle: Ipk = sqrt(2 x 75u / 10u) = 3.873 A; reflected 12.5 / 0.5 = 25 V
        # on 10u x 3.873 / 16 = 2.42 us, demagnetising 1.549 us: 0.397 of the 10 us period
        r = self.sheet()
        self.assertAlmostEqual(r['peak primary current']['value'], 3.873, places=2)
        self.assertAlmostEqual(r['conduction, on + demagnetising, Vin min']['value'], 0.397, places=3)
        self.assertEqual((r['switch voltage']['value'], r['switch voltage']['status']), (105.0, 'PASS'))     # 50 + 25 + 30, limit 0.8 x 135 = 108
        self.assertEqual(r['rectifier reverse voltage']['value'], 37.0)                                       # 12 + 50 x 0.5

    def test_a_room_temperature_rating_alone_is_unverified(self):
        self.assertEqual(self.sheet(corner='')['switch voltage']['status'], 'UNVERIFIED')

    def test_shortest_pulses_against_the_least_load(self):
        # (32 V x 300 ns)^2 / (2 x 10u) x 100k = 0.461 W
        r = self.sheet(top='iout_min = 0.01\n')['power of the shortest pulses, Vin max']
        self.assertEqual((r['value'], r['status']), (0.461, 'FAIL'))
        self.assertEqual(self.sheet()['light load and output short']['status'], 'UNVERIFIED')

    def test_continuous_has_a_right_half_plane_zero(self):
        # D = 25 / 41 = 0.6098, mean 7.5 / (16 x 0.6098) = 0.769 A, ripple 16 x 0.6098 / (10u x 100k) = 9.76 A: not continuous at all
        r = self.sheet(top='mode = "ccm"\n')
        self.assertEqual(r['lowest primary current, Vin min']['status'], 'FAIL')
        self.assertIn('RHP zero at Vin min, Iout max', r)

    def test_template(self):
        code, rows, c = run(ROOT / 'templates' / 'converter-flyback.toml', '--policy', str(POLICY))
        self.assertEqual((code, c['FAIL']), (3, 0))


class BadInput(unittest.TestCase):
    def test_unknown_topology(self):
        p = HERE / 'fixtures' / 'converters' / '_bad.toml'
        p.write_text('topology = "cuk"\nvin = 5\nvout = 3\niout_max = 1\nfsw = 1e6\n[inductor]\nl = 1e-6\n')
        try:
            with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                self.assertEqual(cc.main([str(p)]), 2)
        finally:
            p.unlink()


if __name__ == '__main__':
    unittest.main()
