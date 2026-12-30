"""Run: python3 -m unittest discover -s tests   (from the repository root)
Expected values are hand calculations written next to each assertion."""
import io, json, math, sys, tempfile, unittest
from contextlib import redirect_stdout, redirect_stderr
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent / 'plugin' / 'scripts'))
import gate_drive_check as gd  # noqa: E402

FX = HERE / 'fixtures' / 'drives'
ROOT = HERE.parent / 'plugin'
POLICY = ROOT / 'templates' / 'policy.toml'


def run(path, *extra):
    buf = io.StringIO()
    with redirect_stdout(buf):
        code = gd.main([str(path), '--json', *extra])
    out = json.loads(buf.getvalue())
    return code, {r['row']: r for r in out['rows']}, out['counts']


class Overshoot(unittest.TestCase):
    def test_series_rlc(self):
        # zeta = (2.5 / 2) * sqrt(600p / 12n) = 0.2795; overshoot = exp(-pi z / sqrt(1 - z^2)) = 0.4007
        os_, z = gd.overshoot(2.5, 12e-9, 600e-12)
        self.assertAlmostEqual(z, 0.2795, places=4)
        self.assertAlmostEqual(os_, 0.4007, places=3)

    def test_damped_has_no_overshoot(self):
        self.assertEqual(gd.overshoot(10, 12e-9, 600e-12)[0], 0.0)


class GaNReview(unittest.TestCase):
    def setUp(self):
        self.code, self.rows, _ = run(FX / 'gan_review.toml', '--policy', str(POLICY))

    def test_gate_overshoot_exceeds_abs_max(self):
        # 5.25 V x 1.4007 = 7.35 V > 6 V
        r = self.rows['Vgs peak at turn-on']
        self.assertAlmostEqual(r['value'], 7.35, places=2)
        self.assertEqual(r['status'], 'FAIL')
        # R for zeta = 1: 2 sqrt(12n / 600p) = 8.94 ohm
        self.assertAlmostEqual(self.rows['gate loop: R for zeta = 1']['value'], 8.94, places=2)

    def test_miller_induced(self):
        # 20 V/ns x 10 pF x (0 + 1 + 0.5) ohm = 0.3 V <= 0.5 x 0.8 V = 0.4 V
        r = self.rows['induced Vgs on the off device']
        self.assertAlmostEqual(r['value'], 0.3, places=3)
        self.assertEqual(r['status'], 'PASS')

    def test_measurement_and_uvlo_are_asked_for(self):
        self.assertEqual(self.rows['measurement bandwidth']['status'], 'UNVERIFIED')
        self.assertEqual(self.rows['driver UVLO vs full enhancement']['status'], 'UNVERIFIED')
        self.assertEqual(self.code, 1)


class PulseStretch(unittest.TestCase):
    def setUp(self):
        self.code, self.rows, _ = run(FX / 'pulse_stretch.toml')

    def test_droop(self):
        # Q = 40 A x 20 us = 800 uC; C = 40u x 0.4 = 16 uF; dV = 50 V
        self.assertAlmostEqual(self.rows['charge per pulse']['value'], 800, places=1)
        self.assertAlmostEqual(self.rows['storage droop']['value'], 50, places=3)
        self.assertEqual(self.rows['bank voltage at end of pulse']['status'], 'FAIL')

    def test_recharge_steady_state(self):
        # tau = 100 x 16u = 1.6 ms; e = exp(-1.98 / 1.6) = 0.2901; Vstart = 48 - 50 e / (1 - e) = 27.57 V
        e = math.exp(-1.98e-3 / 1.6e-3)
        r = self.rows['bank voltage at start of pulse (steady state)']
        self.assertAlmostEqual(r['value'], 48 - 50 * e / (1 - e), places=2)
        self.assertEqual(r['status'], 'FAIL')

    def test_supply_average(self):
        # 48 V x 800 uC x 500 Hz / 48 V / 0.85 = 0.4706 A <= 0.5 A
        self.assertAlmostEqual(self.rows['supply average current']['value'], 0.471, places=3)

    def test_fault_and_load_ratings_are_asked_for(self):
        for row in ('hardware on-time limit', 'load pulse width vs its rating', 'load duty vs its rating'):
            self.assertEqual(self.rows[row]['status'], 'UNVERIFIED', row)

    def test_shorted_load(self):
        # 48 V / 0.1 ohm = 480 A > 160 A
        self.assertEqual(self.rows['shorted-load current']['status'], 'FAIL')


BALLAST = '''[pulse]
control = "ballast"
i_pulse = 20
t_pulse = 200e-9
rep_rate = 1e3
v_bank = 48
c_bank = 10e-6
c_retention = 1.0
r_loop = 2.0
l_loop = 6e-9
t_rise_max = 10e-9
[load]
v_load = 8
'''


def rise_by_steps(l, r, headroom, i, regulated):
    """10-90 % rise of L di/dt = headroom - R i, stepped in time: no formula shared with the tool."""
    cur, t, dt, t10 = 0.0, 0.0, l * i / headroom / 20000, None
    top = i if regulated else headroom / r
    while cur < 0.9 * top:
        cur += (headroom - r * cur) / l * dt
        t += dt
        if t10 is None and cur >= 0.1 * top:
            t10 = t
    return t - t10


class CurrentRise(unittest.TestCase):
    def rows(self, *swaps, text=BALLAST):
        for a, b in swaps:
            self.assertIn(a, text)
            text = text.replace(a, b)
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 's.toml'
            p.write_text(text)
            return run(p)[1]

    def test_formula_against_time_steps(self):
        for l, r, h, i, control in ((6e-9, 2, 40, 20, 'ballast'), (6e-9, 0.5, 40, 20, 'regulated'), (6e-9, 1.9, 40, 20, 'regulated'), (6e-9, 0, 40, 20, 'regulated')):
            want = rise_by_steps(l, r, h, i, control == 'regulated')
            self.assertAlmostEqual(gd.rise_time(l, r, h, i, control) / want, 1, places=2)

    def test_ballast_is_2_2_l_over_r(self):
        # 2.197 x 6 nH / 2 ohm = 6.59 ns; L I / headroom would say 3 ns. Budget 10 ns x 2 / 2.197 = 9.10 nH
        rows = self.rows()
        r = rows['current rise time, 10-90 %']
        self.assertEqual((r['value'], r['status']), (6.59, 'PASS'))
        self.assertAlmostEqual(rows['loop inductance budget']['value'], 9.10, places=2)

    def test_more_bank_voltage_does_not_make_a_ballast_stage_faster(self):
        # the case that used to pass: 10 nH, 2 ohm is 11 ns against 10 ns; L I / headroom = 5 ns
        self.assertEqual(self.rows(('6e-9', '10e-9'))['current rise time, 10-90 %']['status'], 'FAIL')

    def test_control_not_given_is_checked_as_ballast(self):
        r = self.rows(('control = "ballast"\n', ''))['current rise time, 10-90 %']
        self.assertEqual(r['value'], 6.59)
        self.assertIn('control not given', r['note'])
        r = self.rows(('control = "ballast"\n', ''), ('r_loop = 2.0\n', ''))['current rise time']
        self.assertEqual(r['status'], 'UNVERIFIED')
        self.assertIn('pulse.control', r['note'])

    def test_regulated_uses_the_headroom(self):
        # 40 V, 0.5 ohm: end 80 A; 12 ns x ln(78 / 62) = 2.75 ns
        r = self.rows(('"ballast"', '"regulated"'), ('r_loop = 2.0', 'r_loop = 0.5'))['current rise time, 10-90 %']
        self.assertEqual((r['value'], r['status']), (2.75, 'PASS'))
        # 40 V, 2.5 ohm: end 16 A of 20
        r = self.rows(('"ballast"', '"regulated"'), ('r_loop = 2.0', 'r_loop = 2.5'))['current rise time, 10-90 %']
        self.assertEqual(r['status'], 'FAIL')

    def test_close_to_the_limit_needs_the_switch_edge(self):
        # 8 nH: 8.79 ns, over 80 % of 10 ns; with a 5 ns switch edge sqrt(8.79^2 + 5^2) = 10.11 ns
        k = 'current rise time, 10-90 %'
        self.assertEqual(self.rows(('6e-9', '8e-9'))[k]['status'], 'UNVERIFIED')
        rows = self.rows(('6e-9', '8e-9\nt_switch = 5e-9'))
        self.assertEqual((rows[k]['value'], rows[k]['status']), (10.11, 'FAIL'))
        # sqrt(10^2 - 5^2) = 8.66 ns for the loop: 7.88 nH
        self.assertAlmostEqual(rows['loop inductance budget']['value'], 7.88, places=2)

    def test_resistance_that_does_not_give_the_current(self):
        k = 'current that the series resistance sets'
        self.assertNotIn(k, self.rows())
        self.assertEqual(self.rows(('r_loop = 2.0', 'r_loop = 0.5'))[k]['status'], 'FAIL')        # 80 A

    def test_droop_that_the_requirement_allows(self):
        # 4 uC on 10 uF: 0.4 V. 47.6 V against 8 + 20 x 2 = 48 V, or 47.2 V with 2 % allowed
        k = 'bank voltage at end of pulse'
        r = self.rows()[k]
        self.assertEqual(r['status'], 'FAIL')
        self.assertIn('i_droop_max is not given', r['note'])
        self.assertEqual(self.rows(('v_bank = 48', 'v_bank = 48\ni_droop_max = 0.02'))[k]['status'], 'PASS')
        self.assertEqual(self.rows(('v_bank = 48', 'v_bank = 48\ni_droop_max = 0.005'))[k]['status'], 'FAIL')

    def test_unknown_control_is_refused(self):
        with self.assertRaises(json.JSONDecodeError), redirect_stderr(io.StringIO()):
            self.rows(('"ballast"', '"balast"'))


class Supervisor(unittest.TestCase):
    def test_supervisor_raises_cutoff(self):
        p = FX / '_sup.toml'
        p.write_text((FX / 'gan_review.toml').read_text().replace('[driver]\n', '[driver]\nuvlo_falling_min = 3.5\nsupervisor_falling_min = 5.0\n'))
        try:
            _, rows, _ = run(p)
        finally:
            p.unlink()
        r = rows['driver UVLO vs full enhancement']
        self.assertEqual((r['value'], r['status']), (5.0, 'PASS'))


class Template(unittest.TestCase):
    def test_the_pulse_example_in_the_template(self):
        head, _, tail = (ROOT / 'templates' / 'gate-drive.toml').read_text().partition('# Pulsed stages add:\n')
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 's.toml'
            p.write_text(head.replace('# i_pulse_rated', 'i_pulse_rated') + ''.join(ln.removeprefix('# ') for ln in tail.splitlines(True)))
            _, rows, counts = run(p, '--policy', str(POLICY))
        self.assertEqual(counts['FAIL'], 0, [k for k, r in rows.items() if r['status'] == 'FAIL'])
        self.assertIn('current rise time, 10-90 %', rows)

    def test_template_runs_without_fail(self):
        code, rows, counts = run(ROOT / 'templates' / 'gate-drive.toml', '--policy', str(POLICY))
        self.assertEqual(counts['FAIL'], 0, [k for k, r in rows.items() if r['status'] == 'FAIL'])


class BadInput(unittest.TestCase):
    def test_empty_file(self):
        p = FX / '_empty.toml'
        p.write_text('name = "x"\n')
        try:
            with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                self.assertEqual(gd.main([str(p)]), 2)
        finally:
            p.unlink()


if __name__ == '__main__':
    unittest.main()
