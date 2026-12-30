"""Run: python3 -m unittest discover -s tests   (from the repository root)
Builds a made-up project (fan controller spec and ledger, one failing report) in a temp git
repo, writes a document against it, and checks each rule."""
import io, json, shutil, subprocess, sys, tempfile, unittest
from contextlib import redirect_stdout, redirect_stderr
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent / 'plugin' / 'scripts'))
import doc_check as dc  # noqa: E402

ROOT = HERE.parent / 'plugin'
DOC = """# Fan controller rev B - Theory of operation
Design revision: B
Baseline: revB

## Current limit
The shunt is 20 mΩ [L:R_sense] and the limit is 10 A [REQ-P3]. The gain is 10 V/V [DS:EXA1110 rev B p.4].
The ADC has 16384 [L:adc_codes] codes. The trip point fails today [A:analysis/reports/T3.md].
"""


class DocCheckTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        r = self.root = Path(self.tmp.name)
        (r / 'design').mkdir()
        (r / 'analysis' / 'reports').mkdir(parents=True)
        (r / 'docs').mkdir()
        shutil.copy(ROOT.parent / 'evals' / 'fixtures' / 'plan-fan' / 'spec.md', r / 'design' / 'spec.md')
        shutil.copy(ROOT.parent / 'examples' / 'fan-controller' / 'ledger.toml', r / 'design' / 'ledger.toml')
        (r / 'analysis' / 'reports' / 'T3.md').write_text('# T3\nVerdict: FAIL, trip 8.0 A\n')
        self.doc = r / 'docs' / 'too.md'
        self.doc.write_text(DOC)
        g = ['git', '-c', 'user.name=t', '-c', 'user.email=t@example.com']
        subprocess.run(['git', 'init', '-q'], cwd=r, check=True)
        subprocess.run(['git', 'add', '.'], cwd=r, check=True)
        subprocess.run(g + ['commit', '-qm', 'rev B'], cwd=r, check=True)
        subprocess.run(['git', 'tag', 'revB'], cwd=r, check=True)

    def tearDown(self):
        self.tmp.cleanup()

    def run_check(self, text=None):
        if text is not None:
            self.doc.write_text(text)
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = dc.main(['check', str(self.doc), '--root', str(self.root), '--json'])
        out = json.loads(buf.getvalue())
        return code, out['rows'], out['counts']

    def test_clean_document_passes(self):
        code, rows, c = self.run_check()
        self.assertEqual(rows, [])
        self.assertEqual(code, 0)
        self.assertEqual(c['PASS'], 6)     # REQ, two ledger values, datasheet, report, baseline

    def test_ledger_value_mismatch_and_unknown_tags_fail(self):
        code, rows, _ = self.run_check(DOC + 'Earlier we used 25 mΩ [L:R_sense]. See [REQ-Z9], [L:nope] and [A:analysis/reports/x.md].\n')
        msgs = [r['message'] for r in rows if r['status'] == 'FAIL']
        self.assertEqual(code, 1)
        self.assertTrue(any(m.startswith('0.025 before [L:R_sense] but the ledger says 0.02') for m in msgs))
        self.assertIn('[REQ-Z9] is not in design/spec.md', msgs)
        self.assertIn('[L:nope] is not a parameter with a value in design/ledger.toml', msgs)
        self.assertIn('[A:analysis/reports/x.md] file not found', msgs)

    def test_untraced_numbers_placeholders_and_weak_datasheet_are_unverified(self):
        code, rows, _ = self.run_check(DOC + 'The fan runs from 24 V at 25 kHz. Shunt power is TBD. Gain [DS:EXA1110].\n')
        msgs = [r['message'] for r in rows]
        self.assertEqual(code, 3)
        self.assertTrue(any('2 number(s) with units and no citation tag' in m and '"24 V"' in m for m in msgs))
        self.assertTrue(any(m.startswith('placeholder "TBD"') for m in msgs))
        self.assertIn('[DS:EXA1110] needs the datasheet revision and page or table', msgs)

    def test_citing_a_failing_report_as_support_is_unverified(self):
        _, rows, _ = self.run_check(DOC.replace('The trip point fails today', 'The trip point is confirmed'))
        self.assertIn('[A:analysis/reports/T3.md] shows FAIL, but the text does not say so', [r['message'] for r in rows])

    def test_requirements_in_the_one_file_design(self):
        (self.root / 'design' / 'spec.md').rename(self.root / 'design' / 'design.md')
        self.assertEqual(dc.requirements_file(self.root), 'design/design.md')
        _, rows, _ = self.run_check(DOC)
        self.assertFalse(any('is not in design/' in r['message'] for r in rows))

    def test_a_saved_revision_is_a_baseline_without_git(self):
        shutil.rmtree(self.root / '.git')
        _, rows, _ = self.run_check(DOC)
        self.assertTrue(any('not a saved revision' in r['message'] for r in rows))
        with redirect_stdout(io.StringIO()):
            self.assertEqual(dc.rev_tool.main(['save', 'revB', '--root', str(self.root)]), 0)
        _, _, c = self.run_check(DOC)
        self.assertEqual(c['PASS'], 6)
        spec = self.root / 'design' / 'spec.md'
        spec.write_text(spec.read_text() + 'changed\n')
        _, rows, _ = self.run_check(DOC)
        self.assertTrue(any('stale' in r['message'] and 'spec.md' in r['message'] for r in rows))

    def test_source_changed_since_baseline_makes_document_stale(self):
        led = self.root / 'design' / 'ledger.toml'
        led.write_text(led.read_text().replace('value = 0.02 ', 'value = 0.025 '))
        code, rows, _ = self.run_check()
        msgs = [r['message'] for r in rows if r['status'] == 'FAIL']
        self.assertEqual(code, 1)
        self.assertIn('stale: changed since revB: design/ledger.toml; re-check and reissue', msgs)
        self.assertTrue(any(m.startswith('0.02 before [L:R_sense] but the ledger says 0.025') for m in msgs))

    def test_missing_front_matter_is_unverified(self):
        _, rows, _ = self.run_check(DOC.replace('Design revision: B\nBaseline: revB\n', ''))
        msgs = [r['message'] for r in rows]
        self.assertTrue(any(m.startswith('no "Baseline:" line') for m in msgs))
        self.assertIn('no "Design revision:" line', msgs)

    def test_register_maps_sources_and_reissue(self):
        (self.root / 'docs' / 'icd.md').write_text('<!-- tags look like [A:analysis/reports/x.md] -->\nInput 24 V [REQ-P1].\n')
        led = self.root / 'design' / 'ledger.toml'
        led.write_text(led.read_text() + '\n')
        buf = io.StringIO()
        with redirect_stdout(buf):
            dc.main(['register', '--root', str(self.root), '--since', 'revB', '--json'])
        r = json.loads(buf.getvalue())
        self.assertEqual(r['sources']['design/spec.md'], ['docs/icd.md', 'docs/too.md'])
        self.assertEqual(r['sources']['datasheet: EXA1110'], ['docs/too.md'])
        self.assertNotIn('analysis/reports/x.md', r['sources'])          # template comment is not a citation
        self.assertEqual((r['changed'], r['reissue']), (['design/ledger.toml'], ['docs/too.md']))

    def test_bad_input(self):
        with redirect_stderr(io.StringIO()):
            self.assertEqual(dc.main(['check', str(self.root / 'nope.md')]), 2)
            self.assertEqual(dc.main(['check']), 2)


if __name__ == '__main__':
    unittest.main()
