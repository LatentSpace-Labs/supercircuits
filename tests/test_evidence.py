"""Run: python3 -m unittest discover -s tests   (from the repository root)
Sources that name a file: it has to be there, hold the value and be current. And worksheets that take their values from the ledger."""
import io, json, re, sys, tempfile, unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent / 'plugin' / 'scripts'))
import converter_check  # noqa: E402
import evidence as ev  # noqa: E402
import ledger_check  # noqa: E402
import pcb_ledger  # noqa: E402

TEMPLATE = (HERE.parent / 'plugin' / 'templates' / 'converter.toml').read_text().replace('PLACEHOLDER: ', 'EXU3301, ')
LEDGER = '''[params.Vout]
value = 3.3
source = "calc: analysis/reports/T4.md"
[params.Vin_max]
value = 13.2
source = "assumption"
retire_by = "spec"
'''


class Reading(unittest.TestCase):
    def test_kind(self):
        for text, want in (('datasheet: EXM3214 rev C p.4', 'datasheet'), ('measurement: T-07', 'measured'), ('simulation: analysis/reports/loop.md', 'simulated'),
                           ('ngspice, loop.cir', 'simulated'), ('analysis: analysis/reports/T4.md', 'calculated'), ('assumption', 'assumed'), ('IPC-2221B table 6-1', 'datasheet'),
                           ('the usual value', 'not said')):
            self.assertEqual(ev.kind(text), want, text)

    def test_cited(self):
        self.assertEqual(ev.cited('calc: analysis/reports/T4.md, and analysis/loop.py'), ['analysis/reports/T4.md', 'analysis/loop.py'])
        self.assertEqual(ev.cited('EXM3214 rev 1.2 p.4, exm3214.pdf, https://example.com/a/b.csv, 1N4148W.'), [])

    def test_holds(self):
        for text, value, want in (('Rsh is 50 mOhm', 0.05, True), ('0.0500', 0.05, True), ('L = 4.68 uH', 4.7e-6, None), ('4.7 uH', 4.68e-6, True), ('5 uH', 4.68e-6, None),
                                  ('gives 9.5 / 7.8 mA', 9.5e-3, True), ('6.42', 6.4213, True), ('nothing', 1.0, None), ('T7', 7, None), ('efficiency 73 %', 0.73, True)):
            self.assertIs(ev.holds(text, value), want, (text, value))
        self.assertIs(ev.holds('L_loop = 3e-9\nand 2e-9 elsewhere', 2e-9, 'L_loop'), False)
        self.assertIs(ev.holds('| L_loop | 2 nH |', 2e-9, 'L_loop'), True)


class Project(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        (self.root / 'design' / 'converters').mkdir(parents=True)
        (self.root / 'analysis' / 'reports').mkdir(parents=True)
        self.ledger = self.root / 'design' / 'ledger.toml'
        self.ledger.write_text(LEDGER)
        self.script = self.root / 'analysis' / 'loop.py'
        self.script.write_text('# model')
        self.report = self.root / 'analysis' / 'reports' / 'T4.md'
        self.report.write_text('Vout = 3.30 V\nphase margin 58 deg, gain margin 12 dB\n')

    def stamp(self):
        ev.stamp(self.report, ['analysis/loop.py', 'L:Vin_max'], self.root, '2026-12-28')

    def items(self):
        out = io.StringIO()
        (self.root / 'bom.csv').write_text('Reference,Quantity,Manufacturer Part Number\nR1,1,X\n')
        ledger_check.R.items.clear()
        with redirect_stdout(out):
            code = ledger_check.main(['--bom', str(self.root / 'bom.csv'), '--ledger', str(self.ledger), '--json'])
        return code, json.loads(out.getvalue())

    def sheet(self, extra='', isat='6.5', **swap):
        """The converter template as a sourced worksheet of the project"""
        text = TEMPLATE.replace('# phase_margin_deg', 'phase_margin_deg').replace('# margin_source = "simulation: analysis/reports/3v3-loop.md"',
                                                                                 'margin_source = "simulation: analysis/reports/T4.md"')
        text = text.replace('isat_hot = 6.5', f'isat_hot = {isat}') + extra
        for old, new in swap.items():
            old = {'vout': 'vout = 3.3', 'vin': 'vin = [10.8, 13.2]', 'inductor': '[inductor]\nsource = "EXU3301, MPN, datasheet revision and page"'}[old]
            self.assertIn(old, text)
            text = text.replace(old, new)
        f = self.root / 'design' / 'converters' / '3v3.toml'
        f.write_text(text)
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = converter_check.main([str(f), '--json'])
        return code, {r['row']: r for r in json.loads(out.getvalue())['rows']} if code != 2 else err.getvalue()

    def margins(self):
        text = TEMPLATE[TEMPLATE.index('phase_margin_deg'):]
        pm = re.search(r'phase_margin_deg = ([\d.]+)', text)[1]
        gm = re.search(r'gain_margin_db = ([\d.]+)', text)
        self.report.write_text(f'Vout = 3.30 V\nphase margin {pm} deg' + (f', gain margin {gm[1]} dB' if gm else '') + '\n')

    # the ledger
    def test_a_report_with_the_value_and_current_inputs(self):
        self.stamp()
        code, d = self.items()
        self.assertEqual((code, d['errors'], d['warnings'], d['stale']), (0, 0, 0, 0), d)
        self.assertEqual(d['evidence'], 'calculated 1, assumed 1')

    def test_a_report_that_is_not_there(self):
        self.report.unlink()
        code, d = self.items()
        self.assertEqual(code, 1)
        self.assertIn('T4.md does not exist', d['items'][0]['message'])

    def test_a_report_that_says_something_else(self):
        self.report.write_text('Vout = 5.0 V')
        self.stamp()
        self.assertIn('another value', self.items()[1]['items'][0]['message'])
        self.report.write_text('all fine')
        self.stamp()
        code, d = self.items()
        self.assertEqual((code, d['warnings']), (0, 1))
        self.assertIn('does not show', d['items'][0]['message'])

    def test_a_report_without_recorded_inputs(self):
        self.assertIn('does not record its inputs', self.items()[1]['items'][0]['message'])

    def test_a_changed_input_makes_it_stale(self):
        self.stamp()
        self.script.write_text('# another model')
        code, d = self.items()
        self.assertEqual((code, d['stale']), (0, 1))
        self.assertIn('analysis/loop.py changed', d['items'][0]['message'])
        self.stamp()
        self.assertEqual(self.items()[1]['stale'], 0)
        self.assertEqual(self.report.read_text().count('Inputs recorded'), 1)
        self.ledger.write_text(LEDGER.replace('13.2', '14.4'))
        self.assertIn('Vin_max was 13.2, is 14.4', self.items()[1]['items'][0]['message'])

    def test_a_script_is_not_a_result(self):
        self.ledger.write_text(LEDGER.replace('analysis/reports/T4.md', 'analysis/loop.py'))
        self.assertIn('name the report', self.items()[1]['items'][0]['message'])

    def test_a_file_outside_the_project_does_not_count(self):
        self.assertIsNone(ev.locate('../../../../../../etc/hosts.txt', self.root))
        with self.assertRaises(ValueError):
            ev.stamp(self.report, ['/etc/hostname'], self.root)

    def test_the_model_records_what_it_read(self):
        p = pcb_ledger.load(self.ledger)
        p['Vin_max'], p.get('Vout')
        line = p.stamp(self.report, self.script)
        self.assertIn('analysis/loop.py sha256', line)
        self.assertIn('L:Vin_max = 13.2; L:Vout = 3.3', line)

    def test_command_line(self):
        def run(*args):
            out = io.StringIO()
            with redirect_stdout(out), redirect_stderr(out):
                return ev.main([*args, '--root', str(self.root)]), out.getvalue()
        self.assertEqual(run('check', str(self.report))[0], 3)
        self.assertEqual(run('stamp', str(self.report))[0], 2)
        self.assertEqual(run('stamp', str(self.report), 'L:Nope')[0], 2)
        self.assertEqual(run('stamp', str(self.report), 'analysis/loop.py')[0], 0)
        self.assertEqual(run('check', str(self.report))[0], 0)
        self.script.unlink()
        code, out = run('check', str(self.report))
        self.assertEqual(code, 1)
        self.assertIn('is gone', out)

    # worksheets
    def test_a_worksheet_with_current_evidence_passes(self):
        self.margins()
        self.stamp()
        code, rows = self.sheet()
        self.assertEqual(code, 0, [r for r in rows.values() if r['status'] not in ('PASS', 'INFO')])
        self.assertIn('simulated 1', rows['evidence']['value'])

    def test_a_phase_margin_from_nowhere_fails(self):
        self.report.unlink()
        code, rows = self.sheet()
        self.assertEqual((code, rows['evidence: analysis/reports/T4.md']['status']), (1, 'FAIL'))

    def test_a_worksheet_on_an_old_report_is_stale(self):
        self.margins()
        self.stamp()
        self.script.write_text('# changed')
        code, rows = self.sheet()
        self.assertEqual((code, rows['evidence: analysis/reports/T4.md']['status']), (3, 'STALE'))

    def test_a_phase_margin_that_the_report_does_not_show(self):
        self.report.write_text('phase margin 12.3 deg')
        self.stamp()
        code, rows = self.sheet()
        self.assertEqual((code, rows['evidence: analysis/reports/T4.md']['status']), (3, 'UNVERIFIED'))

    def test_a_value_from_the_ledger(self):
        self.margins()
        self.stamp()
        code, rows = self.sheet(vout='vout = "L:Vout"')
        self.assertEqual((code, rows['ledger values']['status']), (0, 'PASS'))
        plain = {k: r['value'] for k, r in self.sheet()[1].items()}
        self.assertEqual({k: r['value'] for k, r in rows.items() if k != 'ledger values'}, plain)
        self.ledger.write_text(LEDGER.replace('3.3', '5.0'))                 # the worksheet follows
        self.assertNotEqual(self.sheet(vout='vout = "L:Vout"')[1]['ripple dI at Vin max, L min']['value'], plain['ripple dI at Vin max, L min'])

    def test_an_assumption_in_the_ledger_does_not_pass(self):
        self.margins()
        self.stamp()
        code, rows = self.sheet(vin='vin = [10.8, "L:Vin_max"]')
        self.assertEqual((code, rows['ledger values']['status'], rows['ledger values']['note']), (3, 'UNVERIFIED', 'no source yet: Vin_max'))

    def test_a_name_that_is_not_in_the_ledger(self):
        code, err = self.sheet(vout='vout = "L:Vuot"')
        self.assertEqual(code, 2)
        self.assertIn('did you mean Vout?', err)
        self.ledger.unlink()
        self.assertIn('no design/ledger.toml', self.sheet(vout='vout = "L:Vout"')[1])

    def test_a_source_from_the_ledger(self):
        self.margins()
        self.stamp()
        self.assertEqual(self.sheet(inductor='[inductor]\nsource = "L:Vin_max"')[1]['sources']['status'], 'UNVERIFIED')      # an assumption there is one here

    def test_waivers(self):
        self.margins()
        self.stamp()
        row = 'L peak current in current limit'
        bad = self.sheet(isat='5.0')[1][row]
        self.assertEqual(bad['status'], 'FAIL')
        waive = f'\n[[waive]]\nrow = "{row}"\nvalue = "{bad["value"]}"\nlimit = "{bad["limit"]}"\nby = "Jo"\ndate = 2026-12-28\nreason = "bench supply limits it"\n'
        code, rows = self.sheet(waive, '5.0')
        self.assertEqual((code, rows[row]['status']), (0, 'WAIVED'))
        self.assertIn('FAIL, accepted by Jo on 2026-12-28: bench supply limits it', rows[row]['note'])
        code, rows = self.sheet(waive, '4.9')                                       # same current, weaker inductor: the yes was not for this
        self.assertEqual((code, rows[row]['status'], rows[f'waiver: {row}']['status']), (1, 'FAIL', 'UNVERIFIED'))
        self.assertEqual(self.sheet(waive.replace('"Jo"', '"Claude"'), '5.0')[1][row]['status'], 'FAIL')
        self.assertEqual(self.sheet(waive)[1][f'waiver: {row}']['status'], 'UNVERIFIED')        # nothing to waive any more
        self.assertEqual(self.sheet(waive.replace('reason', 'raeson'), '5.0')[0], 2)


if __name__ == '__main__':
    unittest.main()
