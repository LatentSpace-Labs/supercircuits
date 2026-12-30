"""Run: python3 -m unittest discover -s tests   (from the repository root)
Expected values are hand calculations written next to each assertion."""
import io, json, math, sys, tempfile, tomllib, unittest
from contextlib import redirect_stdout
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent / 'plugin' / 'scripts'))
import pdn_check as pc  # noqa: E402

FX = HERE / 'fixtures' / 'pdn'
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


class Single(unittest.TestCase):
    def test_impedance_at_resonance_is_esr(self):
        d = tomllib.loads((FX / 'single.toml').read_text())
        f0 = 1 / (2 * math.pi * math.sqrt(1e-9 * 10e-6))  # 1.5915 MHz
        self.assertAlmostEqual(abs(pc.z_network(d, f0)), 0.005, places=6)

    def test_target_and_peak(self):
        code, rows, _ = run(FX / 'single.toml', '--policy', str(POLICY))
        # target 1.0 x 0.03 / 3 = 10 mohm
        self.assertEqual(rows['target impedance']['value'], 10.0)
        # at 10 MHz: X = 62.83 m - 1.59 m = 61.24 mohm; |Z| = sqrt(61.24^2 + 5^2) = 61.44 mohm
        r = rows['peak |Z| 1e+06 Hz to 1e+07 Hz']
        self.assertAlmostEqual(r['value'], 61.44, places=1)
        self.assertEqual(r['status'], 'FAIL')
        self.assertEqual(rows['10u: series resonance']['value'], 1.592)

    def test_twenty_in_parallel_passes(self):
        text = (FX / 'single.toml').read_text().replace('count = 1', 'count = 20')
        _, rows, _ = run_text(text)
        # 61.44 / 20 = 3.07 mohm at 10 MHz <= 8
        r = rows['peak |Z| 1e+06 Hz to 1e+07 Hz']
        self.assertAlmostEqual(r['value'], 3.072, places=2)
        self.assertEqual(r['status'], 'PASS')

    def test_nominal_capacitance_is_unverified(self):
        text = (FX / 'single.toml').read_text().replace('count = 1', 'count = 20').replace(
            'source = "EXAMPLE-C DC-bias curve at 1.0 V, rev A"', 'source = "nominal"')
        _, rows, _ = run_text(text)
        self.assertEqual(rows['peak |Z| 1e+06 Hz to 1e+07 Hz']['status'], 'UNVERIFIED')


class AntiResonance(unittest.TestCase):
    def test_peak_between_groups(self):
        _, rows, _ = run(FX / 'two.toml', '--policy', str(POLICY))
        r = rows['peak |Z| 100000 Hz to 1e+08 Hz']
        f = float(r['note'].split(' MHz')[0].replace('at ', ''))
        # bulk ESL 2 nH / 2 = 1 nH against 16 x 90 nF = 1.44 uF: 1 / (2 pi sqrt(1n x 1.44u)) = 4.19 MHz
        self.assertAlmostEqual(f, 4.19, delta=0.13)
        # peak about L / (C x R) = 0.694 m / (2 m + 1.25 m) = 214 mohm; damping from the rest lowers it
        self.assertGreater(r['value'], 150)
        self.assertEqual(r['status'], 'FAIL')
        # the same anti-resonance is listed as the first interior peak
        p = rows['anti-resonance peaks in band']
        self.assertGreaterEqual(p['value'], 1)
        self.assertIn('4.1', p['note'].split(' MHz')[0])


class Template(unittest.TestCase):
    def test_template(self):
        code, rows, c = run(ROOT / 'templates' / 'pdn.toml', '--policy', str(POLICY))
        self.assertEqual((c['FAIL'], c['PASS']), (0, 0))


if __name__ == '__main__':
    unittest.main()
