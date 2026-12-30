"""Run: python3 -m unittest discover -s tests   (from the repository root)
Expected values are hand calculations written next to each assertion."""
import io, json, sys, tempfile, unittest
from contextlib import redirect_stdout
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent / 'plugin' / 'scripts'))
import interface_check as ic  # noqa: E402

FX = HERE / 'fixtures' / 'interfaces'
ROOT = HERE.parent / 'plugin'
POLICY = ROOT / 'templates' / 'policy.toml'


def run(path, *extra):
    buf = io.StringIO()
    with redirect_stdout(buf):
        code = ic.main([str(path), '--json', *extra])
    out = json.loads(buf.getvalue())
    return code, {r['row']: r for r in out['rows']}, out['counts']


def run_text(text):
    with tempfile.TemporaryDirectory() as t:
        f = Path(t) / 'i.toml'
        f.write_text(text)
        return run(f, '--policy', str(POLICY))


class Links(unittest.TestCase):
    def setUp(self):
        self.code, self.rows, self.c = run(FX / 'links.toml', '--policy', str(POLICY))

    def test_can_terminations(self):
        # 120 / 12 = 10 ohm, outside 50-65
        r = self.rows['CAN1: CANH-CANL resistance (bus off)']
        self.assertEqual((r['value'], r['status']), (10.0, 'FAIL'))

    def test_can_stub(self):
        self.assertEqual(self.rows['CAN1: longest stub']['status'], 'FAIL')

    def test_rs485_load_and_bias(self):
        # 60 || 375 (32 UL) = 51.72; with 2 x 560 bias: 51.72 || 1120 = 49.4 < 54
        self.assertEqual(self.rows['RS485: driver load']['value'], 49.4)
        self.assertEqual(self.rows['RS485: driver load']['status'], 'FAIL')
        # 4.75 x 51.72 / (51.72 + 1120) = 209.7 mV >= 200
        r = self.rows['RS485: idle differential with bias']
        self.assertEqual((r['value'], r['status']), (209.7, 'PASS'))

    def test_rs485_rate_length(self):
        self.assertEqual(self.rows['RS485: rate x length']['status'], 'FAIL')

    def test_spi_read_path(self):
        # half 20 ns; cable 0.3 / (0.7 c) = 1.43 ns each way; 5 + 2.86 + 15 + 5 = 27.86 -> -7.86 ns
        r = self.rows['SPI board link: read path margin at 25 MHz']
        self.assertEqual((r['value'], r['status']), (-7.86, 'FAIL'))

    def test_spi_at_10_mhz(self):
        _, rows, _ = run_text((FX / 'links.toml').read_text().replace('f_clk = 25e6', 'f_clk = 10e6'))
        # half 50 ns - 27.86 = 22.14 ns >= 10 ns
        r = rows['SPI board link: read path margin at 10 MHz']
        self.assertEqual((r['value'], r['status']), (22.14, 'PASS'))

    def test_contacts_do_not_share(self):
        # 8 A over 2 = 4 A <= 0.8 x 7; but one contact may carry 8 A > 5.6
        self.assertEqual(self.rows['24 V power: current per contact']['status'], 'PASS')
        self.assertEqual(self.rows['24 V power: one contact carrying all current']['status'], 'FAIL')

    def test_unsourced_transceiver(self):
        _, rows, _ = run_text((FX / 'links.toml').read_text().replace('transceiver_source = "EXAMPLE-485 datasheet rev B"', ''))
        self.assertEqual(rows['RS485: idle differential with bias']['status'], 'UNVERIFIED')


class Template(unittest.TestCase):
    def test_template(self):
        code, rows, c = run(ROOT / 'templates' / 'interfaces.toml', '--policy', str(POLICY))
        self.assertEqual((c['FAIL'], c['PASS']), (0, 0))


if __name__ == '__main__':
    unittest.main()
