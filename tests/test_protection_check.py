"""Run: python3 -m unittest discover -s tests   (from the repository root)
Expected values are hand calculations written next to each assertion."""
import io, json, sys, tempfile, unittest
from contextlib import redirect_stdout
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent / 'plugin' / 'scripts'))
import protection_check as pc  # noqa: E402

FX = HERE / 'fixtures' / 'protection'
ROOT = HERE.parent / 'plugin'
POLICY = ROOT / 'templates' / 'policy.toml'


def run(path, *extra):
    buf = io.StringIO()
    with redirect_stdout(buf):
        code = pc.main([str(path), '--json', *extra])
    out = json.loads(buf.getvalue())
    return code, {r['row']: r for r in out['rows']}, out['counts']


def run_text(text):
    with tempfile.TemporaryDirectory() as t:
        f = Path(t) / 'p.toml'
        f.write_text(text)
        return run(f, '--policy', str(POLICY))


class I2tWidths(unittest.TestCase):
    def test_widths(self):
        # 8/20: i ~ t^3 exp(-t/tau), tau 3.911 us; integral of (i/Ipk)^2 = e^6 * 720 / (729 * 128) * tau = 3.113 tau
        self.assertAlmostEqual(pc.I2T_WIDTH['8/20'], 3.113 * 3.911e-6, delta=0.02e-6)
        # 10/1000: exp(-t/tau), tau = 1000 us / ln 2; integral = tau / 2
        self.assertAlmostEqual(pc.I2T_WIDTH['10/1000'], 1000e-6 / 0.693147 / 2, delta=0.2e-6)


class Surge(unittest.TestCase):
    def setUp(self):
        self.code, self.rows, self.c = run(FX / 'surge.toml', '--policy', str(POLICY))

    def test_peak_current(self):
        # Rd = (53.3 - 40.6) / 11.3 = 1.1239; I = (1000 - 40.6) / (2 + 1.1239) = 307.1 A > 0.8 x 60
        r = self.rows['surge 1 kV LL -> D1: peak current']
        self.assertAlmostEqual(r['value'], 307.1, places=1)
        self.assertEqual(r['status'], 'FAIL')

    def test_clamp_at_downstream(self):
        # Vc = 40.6 + 1.1239 x 307.12 = 385.8 V > 0.9 x 60
        r = self.rows['surge 1 kV LL -> D1 clamp at buck']
        self.assertAlmostEqual(r['value'], 385.8, places=1)
        self.assertEqual(r['status'], 'FAIL')

    def test_fuse_i2t(self):
        # 307.12^2 x 12.17 us x 5 pulses = 5.739 A2s > 0.3 x 2.0
        r = self.rows['F1: pulse I2t (surge 1 kV LL)']
        self.assertAlmostEqual(r['value'], 5.739, places=2)
        self.assertEqual(r['status'], 'FAIL')

    def test_negative_surge_hits_blocker(self):
        # TVS after the blocker: on the negative pulse the blocker sees Voc = 1000 V and the 30 V still on the input capacitors
        r = self.rows['surge 1 kV LL (negative) at reverse blocker']
        self.assertEqual((r['value'], r['status']), (1030.0, 'FAIL'))
        self.assertEqual(self.code, 1)

    def test_unidirectional_ahead_of_blocker_fails_reverse(self):
        text = (FX / 'surge.toml').read_text().replace('after_reverse_block', 'before_reverse_block')
        _, rows, _ = run_text(text)
        self.assertEqual(rows['D1: reverse connection']['status'], 'FAIL')
        # now the unidirectional clamp conducts forward on the negative pulse: blocker sees about 1 V
        self.assertEqual(rows['surge 1 kV LL (negative) at reverse blocker']['status'], 'PASS')

    def test_missing_waveform_rating(self):
        text = (FX / 'surge.toml').read_text().replace(', "8/20" = 60', '')
        _, rows, _ = run_text(text)
        self.assertEqual(rows['surge 1 kV LL -> D1: peak current']['status'], 'UNVERIFIED')


class RectFuse(unittest.TestCase):
    def test_rect_pulse_through_fuse(self):
        # 250 V, 50 ohm, 70 us rect into D2: Rd 1.769, I = (250 - 147) / 51.769 = 1.990 A
        # I2t = 1.990^2 x 70e-6 x 50 pulses = 0.01386 A2s <= 0.3 x 1.0
        text = (FX / 'long.toml').read_text().replace(
            'v_oc = 250\nz_source = 5\nwaveform = "10/1000"',
            'v_oc = 250\nz_source = 50\nwaveform = "rect"\nduration_s = 70e-6\npulses_per_polarity = 50')
        text += '\n[[fuse]]\nref = "F1"\nthreat = "spike"\ni2t_melt = 1.0\ni2t_melt_source = "EXAMPLE-F rev A"\n'
        _, rows, _ = run_text(text)
        r = rows['F1: pulse I2t (spike)']
        self.assertAlmostEqual(r['value'], 0.014, places=3)
        self.assertEqual(r['status'], 'PASS')


class LongSurgeAndEsd(unittest.TestCase):
    def setUp(self):
        self.code, self.rows, self.c = run(FX / 'long.toml', '--policy', str(POLICY))

    def test_tvs_does_not_conduct_on_long_surge(self):
        self.assertEqual(self.rows['long surge -> D2: does not conduct']['status'], 'INFO')

    def test_linear_clamp_power(self):
        # node = 100 - 5 x 0.5 = 97.5 V; P = (97.5 - 40) x 5 = 287.5 W > 250 W; FAIL stays FAIL with a placeholder level
        r = self.rows['Q2 surge stopper: FET power during long surge']
        self.assertEqual((r['value'], r['status']), (287.5, 'FAIL'))

    def test_spike_bidirectional(self):
        # Rd = 46 / 26 = 1.769; I = 103 / 6.769 = 15.2 A <= 20.8; Vc = 147 + 1.769 x 15.216 = 173.9 V <= 300
        self.assertEqual(self.rows['spike -> D2: peak current']['value'], 15.2)
        self.assertEqual(self.rows['spike -> D2: peak current']['status'], 'PASS')
        r = self.rows['spike (negative) at reverse blocker']
        self.assertEqual((r['value'], r['status']), (206.9, 'PASS'))        # and 33 V held by the capacitors behind it

    def test_held_input_voltage_can_fail_a_blocker_that_the_clamp_alone_would_pass(self):
        base = 'name = "x"\n[line]\nv_max = 32\nblocker_vds = 100\nblocker_vds_source = "EX1 rev A"\n{held}[[threat]]\nname = "spike"\nv_oc = 100\nz_source = 50\n' \
               'waveform = "8/20"\npolarity = "neg"\nlevel_source = "EX-STD 1"\nclamps = ["D1"]\n[[clamp]]\nref = "D1"\nunidirectional = false\nposition = "before_reverse_block"\n' \
               'v_rwm = 51\nv_br_min = 56.7\nv_br_max = 70\nv_c = 82\ni_c = 18\nipp = {{ "8/20" = 100 }}\nrating_source = "EX2 rev A"\n'
        name = 'spike (negative) at reverse blocker'
        self.assertEqual(run_text(base.format(held=''))[1][name]['status'], 'FAIL')
        self.assertEqual(run_text(base.format(held='v_held = 0\n'))[1][name]['status'], 'PASS')

    def test_esd(self):
        # 8 kV x 2 A/kV = 16 A; clamp 12 V at 16 A > 10 V pin max
        self.assertEqual(self.rows['USB D+: clamp at 16 A TLP']['status'], 'FAIL')
        # capacitance passes on the numbers but the rating is "typical": UNVERIFIED
        self.assertEqual(self.rows['USB D+: clamp capacitance']['status'], 'UNVERIFIED')


class Template(unittest.TestCase):
    def test_template_has_no_fail_and_no_pass_on_placeholders(self):
        code, rows, c = run(ROOT / 'templates' / 'protection.toml', '--policy', str(POLICY))
        self.assertEqual(c['FAIL'], 0)
        self.assertEqual(c['PASS'], 0)
        self.assertEqual(code, 3)


if __name__ == '__main__':
    unittest.main()
