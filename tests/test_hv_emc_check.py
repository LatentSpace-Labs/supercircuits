"""Run: python3 -m unittest discover -s tests   (from the repository root)
Expected values are hand calculations written next to each assertion."""
import io, json, math, sys, unittest
from contextlib import redirect_stdout, redirect_stderr
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent / 'plugin' / 'scripts'))
import hv_emc_check as hv  # noqa: E402

FX = HERE / 'fixtures' / 'hv'
ROOT = HERE.parent / 'plugin'
POLICY = ROOT / 'templates' / 'policy.toml'


def run(path, *extra):
    buf = io.StringIO()
    with redirect_stdout(buf):
        code = hv.main([str(path), '--json', *extra])
    out = json.loads(buf.getvalue())
    return code, {r['row']: r for r in out['rows']}, out['counts']


class Altitude(unittest.TestCase):
    def test_table_points_and_interpolation(self):
        self.assertEqual(hv.altitude_factor(1000), 1.0)
        self.assertAlmostEqual(hv.altitude_factor(4000), 1.29)
        self.assertAlmostEqual(hv.altitude_factor(3500), (1.14 + 1.29) / 2)


class Divider(unittest.TestCase):
    def setUp(self):
        self.code, self.rows, _ = run(FX / 'divider.toml', '--policy', str(POLICY))

    def test_voltage_per_part(self):
        # 1000 / 4 = 250 V > 0.8 x 150 = 120 V
        r = self.rows['HV sense top: voltage per part']
        self.assertEqual((r['value'], r['status']), (250.0, 'FAIL'))

    def test_single_fault(self):
        # one shorted: 1000 / 3 = 333.3 V > 150 V
        r = self.rows['HV sense top: one part shorted']
        self.assertAlmostEqual(r['value'], 333.3, places=1)
        self.assertEqual(r['status'], 'FAIL')

    def test_power(self):
        # 250^2 / 1 Mohm = 62.5 mW <= 0.5 x 125 mW
        self.assertEqual(self.rows['HV sense top: power per part']['status'], 'PASS')

    def test_unsourced_rating_never_passes(self):
        # Same string with ratings typed from memory: power would pass, but stays UNVERIFIED;
        # the voltage FAILs stay FAIL.
        import tempfile
        text = (FX / 'divider.toml').read_text().replace('rating_source = "EXAMPLE-R1 datasheet rev A"\n', '')
        with tempfile.TemporaryDirectory() as t:
            f = Path(t) / 'd.toml'
            f.write_text(text)
            _, rows, _ = run(f, '--policy', str(POLICY))
        self.assertEqual(rows['HV sense top: power per part']['status'], 'UNVERIFIED')
        self.assertEqual(rows['HV sense top: voltage per part']['status'], 'FAIL')


class Barrier(unittest.TestCase):
    def setUp(self):
        self.code, self.rows, _ = run(FX / 'creepage_cut.toml')

    def test_clearance_with_altitude(self):
        # 5.5 mm x 1.29 = 7.095 mm <= 8 mm
        r = self.rows['primary to SELV: clearance (reinforced)']
        self.assertEqual(r['status'], 'PASS')
        self.assertIn('7.10', r['limit'])   # rounded up, never down

    def test_unqualified_coating_gets_no_credit(self):
        self.assertEqual(self.rows['primary to SELV: coating credit']['status'], 'FAIL')
        r = self.rows['primary to SELV: creepage (reinforced)']
        self.assertEqual((r['limit'], r['status']), ('>= 12 mm', 'FAIL'))

    def test_crossing_grade_and_layers(self):
        self.assertEqual(self.rows['gate driver across primary to SELV: insulation grade']['status'], 'FAIL')
        self.assertEqual(self.rows['primary to SELV: every layer and under parts']['status'], 'UNVERIFIED')

    def test_unsourced_requirement_is_unverified(self):
        p = FX / '_nosrc.toml'
        p.write_text((FX / 'creepage_cut.toml').read_text().replace('creepage_req_source = "EXAMPLE-STD test, table T1"', 'creepage_req_source = "PLACEHOLDER"'))
        try:
            _, rows, _ = run(p)
        finally:
            p.unlink()
        self.assertEqual(rows['primary to SELV: creepage']['status'], 'UNVERIFIED')


class Filter(unittest.TestCase):
    def setUp(self):
        self.code, self.rows, _ = run(FX / 'filter.toml')

    def test_middlebrook(self):
        # |Zin| = 20^2 / 165 = 2.424 ohm; 20 log10(2.424 / 0.71) = 10.66 dB
        self.assertAlmostEqual(self.rows['converter |Zin| (negative) at Vin min']['value'], 2.424, places=3)
        r = self.rows['filter |Zout| peak vs converter |Zin|']
        self.assertAlmostEqual(r['value'], 10.7, places=1)
        self.assertEqual(r['status'], 'PASS')

    def test_estimated_emission_margin_is_not_evidence(self):
        # 51 - (109 - 70) = 12 dB, but the source is an estimate
        r = self.rows['CE102 at 250 kHz']
        self.assertEqual((r['value'], r['status']), (12.0, 'UNVERIFIED'))


class Template(unittest.TestCase):
    def test_template_runs_without_fail_and_placeholders_stay_unverified(self):
        code, rows, counts = run(ROOT / 'templates' / 'hv-emc.toml', '--policy', str(POLICY))
        self.assertEqual(counts['FAIL'], 0, [k for k, r in rows.items() if r['status'] == 'FAIL'])
        for row in ('bus to SELV: clearance', 'bus to SELV: creepage', 'filter |Zout| peak vs converter |Zin|', 'CE102 at 250 kHz'):
            self.assertEqual(rows[row]['status'], 'UNVERIFIED', row)


class BadInput(unittest.TestCase):
    def test_empty(self):
        p = FX / '_empty.toml'
        p.write_text('name = "x"\n')
        try:
            with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                self.assertEqual(hv.main([str(p)]), 2)
        finally:
            p.unlink()


if __name__ == '__main__':
    unittest.main()
