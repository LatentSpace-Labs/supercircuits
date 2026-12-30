"""Run: python3 -m unittest discover -s tests   (from the repository root)
Expected values are hand calculations written next to each assertion."""
import io, json, sys, tempfile, unittest
from contextlib import redirect_stdout
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent / 'plugin' / 'scripts'))
import mcu_check as mc  # noqa: E402

FX = HERE / 'fixtures' / 'mcu'
ROOT = HERE.parent / 'plugin'
POLICY = ROOT / 'templates' / 'policy.toml'


def run(path, *extra):
    buf = io.StringIO()
    with redirect_stdout(buf):
        code = mc.main([str(path), '--json', *extra])
    out = json.loads(buf.getvalue())
    return code, {r['row']: r for r in out['rows']}, out['counts']


def run_text(text):
    with tempfile.TemporaryDirectory() as t:
        f = Path(t) / 'm.toml'
        f.write_text(text)
        return run(f, '--policy', str(POLICY))


class Core(unittest.TestCase):
    def setUp(self):
        self.code, self.rows, self.c = run(FX / 'core.toml', '--policy', str(POLICY))

    def test_load_caps(self):
        # 2 x (7 - 5) = 4 pF; 2 x (10 - 5) = 10 pF
        self.assertEqual(self.rows['LSE: load capacitor each (2 x (CL - Cstray))']['value'], 4.0)
        self.assertEqual(self.rows['HSE: load capacitor each (2 x (CL - Cstray))']['value'], 10.0)

    def test_lse_gm_crit(self):
        # 4 x 70k x (2 pi 32768)^2 x (8.5 pF)^2 = 0.858 uA/V > 0.56 (low drive)
        r = self.rows['LSE: gm_crit vs oscillator limit']
        self.assertAlmostEqual(r['value'], 0.858, places=3)
        self.assertEqual(r['status'], 'FAIL')

    def test_hse_gm_crit_and_drive(self):
        # 4 x 200 x (2 pi 8e6)^2 x (17 pF)^2 = 584.15 uA/V <= 1000
        r = self.rows['HSE: gm_crit vs oscillator limit']
        self.assertAlmostEqual(r['value'], 584.15, places=1)
        self.assertEqual(r['status'], 'PASS')
        # Irms = 2 pi 8e6 x 1 V x 17 pF / (2 sqrt 2) = 302.1 uA; 200 x Irms^2 = 18.25 uW
        self.assertAlmostEqual(self.rows['HSE: drive level']['value'], 18.25, places=1)

    def test_supervisor(self):
        # 2.93 x 1.025 = 3.003 < 3.3 x 0.95 = 3.135
        self.assertEqual(self.rows['3V3 supervisor: highest trip vs lowest rail']['status'], 'PASS')

    def test_supervisor_nuisance_trip(self):
        text = (FX / 'core.toml').read_text().replace('v_th_nom = 2.93', 'v_th_nom = 3.08')
        _, rows, _ = run_text(text)
        # 3.08 x 1.025 = 3.157 >= 3.135
        self.assertEqual(rows['3V3 supervisor: highest trip vs lowest rail']['status'], 'FAIL')

    def test_watchdog(self):
        # 100 ms / 1.4 = 71.43 ms < 1.5 x 50 ms; longest 100 / 0.6 + 10 = 176.67 ms <= 200
        r = self.rows['IWDG: shortest timeout vs longest feed']
        self.assertEqual((r['value'], r['status']), (71.43, 'FAIL'))
        self.assertEqual(self.rows['IWDG: longest time uncontrolled']['value'], 176.67)

    def test_sequence_up_and_down(self):
        # aux starts 0.2 ms, core is up at 1.0 ms: -0.8 ms
        self.assertEqual(self.rows['up: core before aux']['value'], -0.8)
        self.assertEqual(self.rows['up: core before aux']['status'], 'FAIL')
        # all fall together: aux starts falling at 0, io is down at 5 ms: -5 ms
        self.assertEqual(self.rows['down: io before aux']['value'], -5.0)

    def test_unsourced_rule_is_unverified(self):
        text = (FX / 'core.toml').read_text().replace('rule_source = "EXAMPLE-FPGA datasheet rev C"', 'rule_source = "from memory"')
        _, rows, _ = run_text(text)
        self.assertEqual(rows['core: ramp time']['status'], 'UNVERIFIED')


class Template(unittest.TestCase):
    def test_template(self):
        code, rows, c = run(ROOT / 'templates' / 'mcu.toml', '--policy', str(POLICY))
        self.assertEqual((c['FAIL'], c['PASS']), (0, 0))


if __name__ == '__main__':
    unittest.main()
