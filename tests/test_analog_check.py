"""Run: python3 -m unittest discover -s tests   (from the repository root)
Expected values are hand calculations written next to each assertion."""
import io, json, sys, tempfile, unittest
from contextlib import redirect_stdout
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent / 'plugin' / 'scripts'))
import analog_check as ac  # noqa: E402

FX = HERE / 'fixtures' / 'analog'
ROOT = HERE.parent / 'plugin'
POLICY = ROOT / 'templates' / 'policy.toml'


def run(path, *extra):
    buf = io.StringIO()
    with redirect_stdout(buf):
        code = ac.main([str(path), '--json', *extra])
    out = json.loads(buf.getvalue())
    return code, {r['row']: r for r in out['rows']}, out['counts']


def run_text(text):
    with tempfile.TemporaryDirectory() as t:
        f = Path(t) / 'a.toml'
        f.write_text(text)
        return run(f, '--policy', str(POLICY))


class Budget(unittest.TestCase):
    def setUp(self):
        self.code, self.rows, self.c = run(FX / 'gain.toml', '--policy', str(POLICY))

    def test_calibrated_drift_is_a_fail(self):
        # 10/11 x 200 ppm/C x 45 C = 0.818 %: a 25 C calibration does not remove it
        self.assertEqual(self.rows['channel gain: resistor ratio drift']['status'], 'FAIL')

    def test_static_term_calibrated_out(self):
        self.assertEqual(self.rows['channel gain: resistor tolerance (calibrated out)']['status'], 'INFO')

    def test_worst_case_sum(self):
        # residual 0.02 + drift 0.818 + ADC 0.05 = 0.888 > 0.8 x 0.25 = 0.2
        r = self.rows['channel gain: worst-case sum']
        self.assertAlmostEqual(r['value'], 0.888, places=3)
        self.assertEqual(r['status'], 'FAIL')
        self.assertEqual(self.code, 1)

    def test_passing_budget_on_guesses_is_unverified(self):
        text = (FX / 'gain.toml').read_text().replace('value = 0.818', 'value = 0.08').replace(
            'source = "EXAMPLE-ADC datasheet rev A"', 'source = "typical"')
        _, rows, _ = run_text(text)
        # 0.02 + 0.08 (still a FAIL row: calibrated drift) + 0.05 = 0.15 <= 0.2, but one term is a guess
        r = rows['channel gain: worst-case sum']
        self.assertAlmostEqual(r['value'], 0.15, places=3)
        self.assertEqual(r['status'], 'UNVERIFIED')


class Drive(unittest.TestCase):
    def setUp(self):
        self.code, self.rows, self.c = run(FX / 'drive.toml', '--policy', str(POLICY))

    def test_sar_settling(self):
        # tau = 1 us, t_acq 290 ns -> 0.29 tau; step 5 x 30p / 1030p = 145.6 mV,
        # 1/2 LSB = 5 / 65536 / 2 = 38.15 uV -> need ln(3817) = 8.25 tau
        r = self.rows['ADC1: settling time constants in acquisition']
        self.assertEqual((r['value'], r['status'], r['limit']), (0.29, 'FAIL', '>= 8.25'))

    def test_sar_cap_ratio(self):
        # 1 nF / 30 pF = 33.3 >= 20
        self.assertEqual(self.rows['ADC1: filter C over sampling C']['status'], 'PASS')

    def test_datasheet_recommended_rc_is_unverified_not_fail(self):
        text = (FX / 'drive.toml').read_text().replace('r = 1000\nc = 1e-9', 'r = 20\nc = 2.7e-9\ndatasheet_recommended = true')
        _, rows, _ = run_text(text)
        # tau 54 ns -> 5.37 tau < ln(5 x 30p / 2730p / 38.15 uV) = 7.27, but it is the vendor's circuit
        r = rows['ADC1: settling time constants in acquisition']
        self.assertEqual((r['value'], r['status']), (5.37, 'UNVERIFIED'))

    def test_tia_cf_min(self):
        # Cf_min = sqrt(27.5p / (2 pi x 2320 x 50e6)) = 6.14 pF; 62 pF passes, but GBW is from memory
        r = self.rows['PD monitor: feedback C for stability']
        self.assertIn('6.14 pF', r['limit'])
        self.assertEqual(r['status'], 'UNVERIFIED')

    def test_tia_bandwidth_and_nyquist(self):
        # 1 / (2 pi x 2320 x 62p) = 1106.5 kHz > fs/2 = 500 kHz
        self.assertEqual(self.rows['PD monitor: bandwidth']['value'], 1106.5)
        self.assertEqual(self.rows['PD monitor: bandwidth vs ADC Nyquist']['status'], 'FAIL')

    def test_range_resolution(self):
        # LSB 2.5 / 4096 = 610.4 uV; 2.32 mV = 3.80 codes; 1 LSB = 26.31 % of reading
        r = self.rows['PD monitor: one LSB at signal minimum']
        self.assertAlmostEqual(r['value'], 26.308, places=2)
        self.assertEqual(r['status'], 'FAIL')


class Template(unittest.TestCase):
    def test_template_no_fail_no_pass(self):
        code, rows, c = run(ROOT / 'templates' / 'analog.toml', '--policy', str(POLICY))
        self.assertEqual(c['FAIL'], 0)
        self.assertEqual(code, 3)


if __name__ == '__main__':
    unittest.main()
