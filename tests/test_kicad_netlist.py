"""Run: python3 -m unittest discover -s tests   (from the repository root)
fixtures/kicad/fan.net is a made-up KiCad 8 netlist: a 4 x 0.1 ohm shunt into a sense amplifier,
an unconnected filter resistor (one-node net), a capacitor with no MPN, a DNP resistor, a test pad,
U4 pin 5 on both +3V3 and +5V (a short), and a REF net joining only U4 pins (floating)."""
import csv, io, json, sys, tempfile, unittest
from contextlib import redirect_stdout, redirect_stderr
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent / 'plugin' / 'scripts'))
import kicad_netlist as kn  # noqa: E402
import ledger_check  # noqa: E402

NET = HERE / 'fixtures' / 'kicad' / 'fan.net'


def run(*args):
    buf = io.StringIO()
    with redirect_stdout(buf), redirect_stderr(buf):
        code = kn.main([*args])
    return code, buf.getvalue()


class KicadNetlistTest(unittest.TestCase):
    def test_parser_handles_quotes_escapes_and_nesting(self):
        t = kn.parse_sexpr('(a (b "x y") (c "q\\"r") d)')
        self.assertEqual(t, ['a', ['b', 'x y'], ['c', 'q"r'], 'd'])
        with self.assertRaises(ValueError):
            kn.parse_sexpr('(a (b)')

    def test_components_fields_and_nets(self):
        comps, nets, dup = kn.load(NET)
        self.assertEqual(len(comps), 9)
        self.assertEqual(comps['R1']['mpn'], 'EXR1206-0R10')
        self.assertEqual(comps['U4']['description'], 'Current-sense amplifier gain 10')
        self.assertTrue(comps['R9']['dnp'])
        self.assertEqual(nets['/SHUNT_P'], ['R1.1', 'R2.1', 'R3.1', 'R4.1', 'U4.3'])
        self.assertEqual(dup, [])

    def test_check_finds_one_node_net_missing_mpn_and_lonely_power_net(self):
        code, out = run(str(NET), 'check', '--json')
        d = json.loads(out)
        self.assertEqual(code, 1)
        msgs = [i['message'] for i in d['items']]
        self.assertIn('net /ISENSE_FLT has one node (R9.2): unconnected pin or label typo', msgs)
        self.assertTrue(any(m.startswith('C6 (1u) has no MPN') for m in msgs))
        self.assertFalse(any(m.startswith('TP1') for m in msgs))          # test pad is not a bought part
        self.assertFalse(any(m.startswith('R9') and 'MPN' in m for m in msgs))  # DNP
        self.assertIn('power net +5V reaches only U4', msgs)
        self.assertNotIn('power net +3V3', ' '.join(msgs))                  # reaches U4, C5, C6
        self.assertIn('pin U4.5 is on 2 nets (+3V3, +5V): those nets are shorted', msgs)
        self.assertIn('net +5V lists the same pin twice: check for a stray label or power symbol', msgs)
        self.assertIn('net Net-(U4-REF) connects only pins of U4: floating unless intended', msgs)
        self.assertEqual((d['errors'], d['warnings']), (2, 4))

    def test_duplicate_reference_is_an_error(self):
        text = NET.read_text().replace('(comp (ref "C6")', '(comp (ref "C5")')
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / 'dup.net'
            p.write_text(text)
            code, out = run(str(p), 'check')
        self.assertEqual(code, 1)
        self.assertIn('duplicate reference C5', out)

    def test_bom_groups_and_feeds_ledger_check(self):
        code, out = run(str(NET), 'bom')
        self.assertEqual(code, 0)
        rows = list(csv.DictReader(io.StringIO(out)))
        shunt = next(r for r in rows if r['Reference'] == 'R1,R2,R3,R4')
        self.assertEqual((shunt['Quantity'], shunt['Value']), ('4', '0.1'))
        self.assertIn('10k DNP', [r['Value'] for r in rows])
        self.assertNotIn('TP1', [r['Reference'] for r in rows])
        with tempfile.TemporaryDirectory() as t:
            bom, led = Path(t) / 'bom.csv', Path(t) / 'ledger.toml'
            bom.write_text(out)
            led.write_text('[params.R_sense]\nvalue = 0.02\nsource = "calc: 10 A limit"\n\n'
                           '[networks.sense]\nrefs = "R1-R4"\ntopology = "parallel"\nparam = "R_sense"\n')
            buf = io.StringIO()
            with redirect_stdout(buf):
                ledger_check.main(['--bom', str(bom), '--ledger', str(led), '--json'])
            items = json.loads(buf.getvalue())['items']
        net_err = [i['message'] for i in items if i['check'] == 'network']
        self.assertEqual(len(net_err), 1)                     # 4 x 0.1 = 0.025 vs 0.02 intended
        self.assertIn('0.025', net_err[0])

    def test_the_rating_stays_in_the_parts_list(self):
        c = {'value': '100nF', 'mpn': '', 'manufacturer': '', 'footprint': 'C', 'dnp': False, 'description': ''}
        rows = list(csv.DictReader(io.StringIO(kn.bom_csv({r: {**c, 'ref': r, 'rating': x} for r, x in (('C1', 'X7R 50 V'), ('C2', 'X7R 50 V'), ('C3', 'X7R 16 V'))}))))
        self.assertEqual([(r['Reference'], r['Rating']) for r in rows], [('C1,C2', 'X7R 50 V'), ('C3', 'X7R 16 V')])

    def test_bad_input(self):
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / 'x.net'
            p.write_text('(foo)')
            self.assertEqual(run(str(p), 'check')[0], 2)


if __name__ == '__main__':
    unittest.main()
