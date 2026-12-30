"""Run: python3 -m unittest discover -s tests   (from the repository root)"""
import io, json, sys, unittest
from contextlib import redirect_stdout
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent / 'plugin' / 'scripts'))
import ledger_check as lc  # noqa: E402

FX = HERE / 'fixtures'
POLICY = HERE.parent / 'plugin' / 'templates' / 'policy.toml'


def run(*args):
    lc.R = lc.Report()
    buf = io.StringIO()
    with redirect_stdout(buf):
        code = lc.main(list(args) + ['--json'])
    return code, json.loads(buf.getvalue())


def msgs(out, level=None, check=None):
    return [i['message'] for i in out['items'] if (level is None or i['level'] == level) and (check is None or i['check'] == check)]


class ValueParsing(unittest.TestCase):
    def test_values(self):
        cases = {('4k7', 'ohm'): (4700, 'ohm'), ('0R1', 'ohm'): (0.1, 'ohm'), ('2u2', 'F'): (2.2e-6, 'F'),
                 ('100nF', None): (1e-7, 'F'), ('4.7 Ohm 1%', None): (4.7, 'ohm'), ('330 kOhm', None): (330e3, 'ohm'),
                 ('10k', 'ohm'): (1e4, 'ohm'), ('22 uH 1.5 A', None): (22e-6, 'H')}
        for (text, du), (v, u) in cases.items():
            got = lc.parse_value(text, du)
            self.assertIsNotNone(got, text)
            self.assertAlmostEqual(got[0], v, delta=v * 1e-9, msg=text)
            self.assertEqual(got[1], u, text)

    def test_100V_rating_is_not_a_value(self):
        self.assertEqual(lc.parse_value('2.2 uF 100 V X7R 1210')[0], 2.2e-6)

    def test_safe_number_rejects_code(self):
        self.assertAlmostEqual(lc.safe_number('1.25/4096'), 1.25 / 4096)
        with self.assertRaises(ValueError):
            lc.safe_number('__import__("os")')


class Checks(unittest.TestCase):
    def setUp(self):
        self.code, self.out = run('--bom', str(FX / 'bom_kicad.csv'), '--ledger', str(FX / 'ledger.toml'), '--policy', str(POLICY))

    def test_quantity_mismatch(self):
        self.assertTrue(any('quantity 2 but 1' in m for m in msgs(self.out, 'ERROR', 'bom')))

    def test_dnp_needs_no_mpn(self):
        self.assertFalse(any('C4' in m and 'manufacturer part number' in m for m in msgs(self.out, 'ERROR')))

    def test_risk_word(self):
        self.assertTrue(any('obsolete' in m for m in msgs(self.out, 'WARN', 'bom')))

    def test_gap(self):
        self.assertTrue(any('R7' in m for m in msgs(self.out, 'WARN', 'bom')))

    def test_networks_pass(self):
        self.assertEqual(msgs(self.out, 'ERROR', 'network'), [])

    def test_param_mismatch_found_and_arithmetic_read(self):
        errs = msgs(self.out, 'ERROR', 'param')
        self.assertTrue(any('R_shunt' in m for m in errs))
        self.assertFalse(any('R_pull' in m for m in errs))

    def test_assumption_without_retire_by(self):
        self.assertTrue(any('L_par' in m for m in msgs(self.out, 'WARN', 'param')))

    def test_stress_over_derating(self):
        self.assertTrue(any('90%' in m for m in msgs(self.out, 'ERROR', 'stress')))

    def test_exit_code(self):
        self.assertEqual(self.code, 1)


class ShippedExample(unittest.TestCase):
    """The shipped example must keep reproducing its two planted mismatches."""

    def test_example_reproduces_both_mismatches(self):
        ex = HERE.parent / 'examples' / 'fan-controller'
        code, out = run('--bom', str(ex / 'bom.csv'), '--ledger', str(ex / 'ledger.toml'),
                        '--policy', str(ex / 'policy.toml'))
        errs = msgs(out, 'ERROR')
        self.assertEqual(code, 1)
        self.assertEqual(len(errs), 2, errs)
        self.assertTrue(any('sense' in m and '0.025' in m for m in errs), errs)
        self.assertTrue(any('adc_codes' in m and '4096' in m for m in errs), errs)
        self.assertEqual(out['warnings'], 4, msgs(out, 'WARN'))


if __name__ == '__main__':
    unittest.main()
