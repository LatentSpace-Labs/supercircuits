"""Run: python3 -m unittest discover -s tests   (from the repository root)
Builds a small made-up project in a temp folder, complete enough to pass every gate line,
then breaks one line at a time."""
import io, json, shutil, subprocess, sys, tempfile, unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent / 'plugin' / 'scripts'))
import evidence  # noqa: E402
import release_check as rc  # noqa: E402
from test_package_check import write_board, write_package  # noqa: E402

ROOT = HERE.parent / 'plugin'
FX = ROOT.parent / 'evals' / 'fixtures' / 'plan-fan'

PLAN = ('### T1 - Size it\nSpec: R1\nInputs: x\nOutput: y\nVerification: margin >= 20 %\nBlocks: T2\n\n'
        '### T2 - Release gate\nSpec: all\nInputs: all\nOutput: release\nVerification: all gate lines evidenced\nGate: release\nBlocks: none\n')
DESIGN = ('# Board\n\nStatus: approved by Jo on 2026-12-20\n\n## Requirements\n| ID | Requirement | Limit |\n|---|---|---|\n'
          '| REQ-P1 | input | 28 V |\n| REQ-E2 | ambient | 85 C |\n')
REVIEW = ('# Schematic review\n\n## Findings\n| ID | Severity | Ref / net | Evidence | Proposed fix | Owner | Status |\n'
          '|---|---|---|---|---|---|---|\n| F1 | Major | R5 | 0.3 W in 0402 | 0603 | Jo | closed |\n\n'
          '## Sign-off\n| Role | Name | Date | Decision |\n|---|---|---|---|\n| Lead | Jo | 2026-12-20 | approved |\n')


class ReleaseCheckTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        r = self.root = Path(self.tmp.name)
        (r / 'design' / 'reviews').mkdir(parents=True)
        (r / 'test').mkdir()
        (r / 'fab').mkdir()
        (r / 'bom.csv').write_text('Reference,Quantity,Manufacturer,Manufacturer Part Number,Description\n'
                                   'Q1,1,Example Semi,EXQ6015-T,N-MOSFET 60 V 15 mOhm\n')
        (r / 'design' / 'ledger.toml').write_text('[params.x]\nvalue = 1.0\nsource = "datasheet: EXQ6015 rev B p.1"\n')
        shutil.copy(ROOT / 'templates' / 'policy.toml', r / 'design' / 'policy.toml')
        (r / 'design' / 'design.md').write_text(DESIGN)
        rc.dc.approve(r / 'design' / 'design.md', 'Jo', '2026-12-20')
        (r / 'design' / 'plan.md').write_text(PLAN)
        (r / 'design' / 'progress.md').write_text('# Progress\n\n## T1 - done - 2026-12-20\nEvidence: margin 31 %\n')
        (r / 'design' / 'reviews' / 'R1-schematic.md').write_text(REVIEW)
        (r / 'design' / 'CHANGELOG.md').write_text('# Changelog\n\n## Board rev B - 2026-12-20 (released)\n')
        (r / 'design' / 'parts.md').write_text('| Ref | MPN | Datasheet | Lifecycle |\n|---|---|---|---|\n'
                                               '| Q1 | EXQ6015-T | rev B | Active, 2026-12-20 |\n')
        (r / 'test' / 'test-plan.md').write_text('# Test plan\n| REQ-P1 | bench |\n| REQ-E2 | chamber |\n')
        (r / 'hw').mkdir()
        write_board(r / 'hw' / 'board.kicad_pcb')
        write_package(r / 'fab')

    def tearDown(self):
        self.tmp.cleanup()

    def run_gate(self, *extra):
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = rc.main(['--root', str(self.root), '--rev', 'B', '--package', 'fab', '--json', *extra])
        out = json.loads(buf.getvalue())
        return code, {r['row']: r for r in out['rows']}, out['counts']

    def git_commit(self):
        g = ['git', '-c', 'user.name=t', '-c', 'user.email=t@example.com']
        subprocess.run(['git', 'init', '-q'], cwd=self.root, check=True)
        subprocess.run(['git', 'add', '.'], cwd=self.root, check=True)
        subprocess.run(g + ['commit', '-qm', 'rev B'], cwd=self.root, check=True)
        subprocess.run(['git', 'tag', 'revB'], cwd=self.root, check=True)

    def test_a_design_that_nobody_approved_is_not_released(self):
        for line, want in (('Status: approved by Jo on 2026-12-20', 'UNVERIFIED'), ('**Status:** approved by Jo on 2026-12-20', 'UNVERIFIED'),    # by whom, not what
                           ('Status: draft, revision A, not yet approved', 'FAIL'), ('Status: draft, not yet approved; approach B picked by the agent on 2026-12-20', 'FAIL'),
                           ('Status: draft, revision A, not yet approved | approved by <name> on <date>', 'FAIL'), ('No line', 'FAIL')):
            (self.root / 'design' / 'design.md').write_text(f'# Board\n\n{line}\n')
            self.assertEqual(self.run_gate()[1]['Approval']['status'], want, line)
        (self.root / 'design' / 'design.md').unlink()
        self.assertEqual(self.run_gate()[1]['Approval']['status'], 'UNVERIFIED')

    def test_a_limit_changed_after_the_approval_fails(self):
        f = self.root / 'design' / 'design.md'
        self.assertEqual(self.run_gate()[1]['Approval']['status'], 'PASS')
        f.write_text(f.read_text().replace('28 V', '36 V'))
        r = self.run_gate()[1]['Approval']
        self.assertEqual(r['status'], 'FAIL')
        self.assertIn('REQ-P1 was "input | 28 V", now "input | 36 V"', r['note'])

    def test_areas(self):
        f, d = self.root / 'design' / 'design.md', self.root / 'design'
        self.assertEqual(self.run_gate()[1]['Areas']['status'], 'UNVERIFIED')
        (d / 'protection.toml').write_text('')
        f.write_text(DESIGN + '\n### Engineering areas\n| Area | Applies | Worksheet, or why not |\n|---|---|---|\n| Converters | yes | design/converters/3v3.toml |\n'
                     '| Heat | no | 0.2 W in open air |\n| Input protection | no | battery inside |\n| Enclosure | no | |\n')
        rows = self.run_gate()[1]
        self.assertEqual({k: rows[f'Area {k}']['status'] for k in ('Converters', 'Heat', 'Input protection', 'Enclosure', 'Interfaces')},
                         {'Converters': 'FAIL', 'Heat': 'NOT APPLICABLE', 'Input protection': 'UNVERIFIED', 'Enclosure': 'UNVERIFIED', 'Interfaces': 'UNVERIFIED'})
        self.assertNotIn('Areas', rows)
        (d / 'converters').mkdir()
        (d / 'converters' / '3v3.toml').write_text('')
        self.assertNotIn('Area Converters', self.run_gate()[1])

    def test_a_requirement_without_a_task(self):
        r = self.run_gate()[1]['Requirements']
        self.assertEqual((r['status'], r['note']), ('UNVERIFIED', 'in none: REQ-P1, REQ-E2'))
        plan = self.root / 'design' / 'plan.md'
        plan.write_text(plan.read_text().replace('Spec: R1', 'Spec: REQ-P1, REQ-E2'))
        self.assertEqual(self.run_gate()[1]['Requirements']['status'], 'PASS')

    def test_who_has_reviewed(self):
        self.assertIn('person, kind not said (Jo)', self.run_gate()[1]['Review level']['value'])
        f = self.root / 'design' / 'reviews' / 'R1-schematic.md'
        f.write_text(REVIEW.split('## Sign-off')[0] + '## Sign-off\n| Role | Name | Kind | Date | Decision |\n|---|---|---|---|---|\n| Reviewer | Claude | engineer | 2026-12-20 | approved |\n')
        r = self.run_gate()[1]['Review level']
        self.assertIn('AI (Claude)', r['value'])                       # whatever the agent wrote under Kind
        self.assertIn('no engineer', r['note'])
        f.write_text(f.read_text() + '| Lead | Jo | engineer | 2026-12-21 | approved |\n')
        (self.root / 'test' / 'test-plan.md').write_text('| Test ID | Spec ID | Result |\n|---|---|---|\n| T1 | REQ-P1 | 28.1 V |\n| T2 | REQ-E2 | |\n')
        r = self.run_gate()[1]['Review level']
        self.assertIn('AI (Claude), engineer (Jo)', r['value'])
        self.assertIn('1 of 2 tests', r['value'])
        self.assertEqual(r['note'], '')

    def test_exceptions_accepted_by_name(self):
        head = '# Release\n## Exceptions\n| Item | Code | Risk | Approved by | Date |\n|---|---|---|---|---|\n'
        note = self.root / 'design' / 'release-B.md'
        value = self.run_gate()[1]['Worksheets']['code']
        note.write_text(head + f'| Worksheets | {value} | made-up board | Jo | 2026-12-28 |\n')
        r = self.run_gate()[1]['Worksheets']
        self.assertEqual(r['status'], 'WAIVED')
        self.assertIn('accepted by Jo', r['note'])
        for row in ('| Worksheets | something else | made-up board | Jo | 2026-12-28 |', f'| Worksheets | {value} | made-up board | Claude | 2026-12-28 |',
                    f'| Worksheets | {value} | made-up board | Jo | soon |'):
            note.write_text(head + row + '\n')
            rows = self.run_gate()[1]
            self.assertEqual((rows['Worksheets']['status'], rows['Exception Worksheets']['status']), ('UNVERIFIED', 'UNVERIFIED'), row)

    def test_an_exception_covers_only_what_was_behind_the_line(self):
        ledger = self.root / 'design' / 'ledger.toml'
        ledger.write_text('[params.x]\nvalue = 1.0\nsource = "assumption"\n')
        r = self.run_gate()[1]['Ledger']
        (self.root / 'design' / 'release-B.md').write_text(f'| Item | Code | Risk | Approved by | Date |\n|---|---|---|---|---|\n| Ledger | {r["code"]} | known | Jo | 2026-12-28 |\n')
        self.assertEqual(self.run_gate()[1]['Ledger']['status'], 'WAIVED')
        ledger.write_text('[params.y]\nvalue = 9.0\nsource = "assumption"\n')                 # the line reads the same: 0 errors, 1 warnings
        now = self.run_gate()[1]
        self.assertEqual((now['Ledger']['status'], now['Ledger']['value']), ('UNVERIFIED', r['value']))
        self.assertIn('ask again', now['Exception Ledger']['note'])

    def test_a_ledger_on_an_old_report_is_stale(self):
        d = self.root
        (d / 'analysis').mkdir()
        (d / 'analysis' / 'm.py').write_text('1')
        (d / 'analysis' / 'r.md').write_text('x = 1.0\n')
        evidence.stamp(d / 'analysis' / 'r.md', ['analysis/m.py'], d)
        (d / 'design' / 'ledger.toml').write_text('[params.x]\nvalue = 1.0\nsource = "calc: analysis/r.md"\n')
        self.assertEqual(self.run_gate()[1]['Ledger']['status'], 'PASS')
        (d / 'analysis' / 'm.py').write_text('2')
        code, rows, c = self.run_gate()
        self.assertEqual((rows['Ledger']['status'], c['STALE']), ('STALE', 1))

    def test_checks_only_runs_just_the_calculations(self):
        def run():
            buf = io.StringIO()
            with redirect_stdout(buf):
                return rc.main(['--root', str(self.root), '--checks-only']), buf.getvalue()
        code, out = run()
        self.assertEqual(code, 0, out)
        self.assertIn('checks: 0 failing', out)
        self.assertNotIn('Package', out)
        (self.root / 'bom.csv').unlink()
        (self.root / 'design' / 'ledger.toml').unlink()
        code, out = run()
        self.assertEqual(code, 0)
        self.assertIn('nothing to check yet', out)

    def test_complete_project_without_worksheets_needs_only_named_exceptions(self):
        self.git_commit()
        code, rows, c = self.run_gate()
        self.assertEqual(rows['Revision']['value'], 'revB')
        for k in ('Revision', 'Approval', 'Ledger', 'Plan', 'Review design/reviews/R1-schematic.md', 'Changes', 'Parts', 'Package files', 'Package layers', 'Package outline',
                  'Package drill', 'Package bom', 'Package placement', 'Test'):
            self.assertEqual(rows[k]['status'], 'PASS', (k, rows[k]))
        for k in ('Worksheets', 'Schematic', 'Electrical rules', 'Board'):                  # none found: a person confirms that none apply
            self.assertEqual(rows[k]['status'], 'UNVERIFIED', k)
        self.assertEqual((code, c['FAIL']), (3, 0))

    def test_git_no_tag_is_unverified_and_dirty_tree_fails(self):
        self.git_commit()
        subprocess.run(['git', 'tag', '-d', 'revB'], cwd=self.root, check=True, capture_output=True)
        self.assertEqual(self.run_gate()[1]['Revision']['status'], 'UNVERIFIED')
        shutil.rmtree(self.root / '.git')
        self.git_commit()
        (self.root / 'bom.csv').write_text((self.root / 'bom.csv').read_text() + 'R1,1,X,Y,res\n')
        code, rows, _ = self.run_gate()
        self.assertEqual((code, rows['Revision']['status']), (1, 'FAIL'))

    def test_without_git_the_saved_revision_counts(self):
        def revision():
            return self.run_gate()[1]['Revision']

        def save(*args):
            with redirect_stdout(io.StringIO()):
                self.assertEqual(rc.rev_tool.main(['save', *args, '--root', str(self.root)]), 0)
        self.assertEqual(revision()['status'], 'UNVERIFIED')
        save('A')
        save('T1', '--step')
        self.assertEqual(revision()['status'], 'UNVERIFIED')      # B is what is being released
        save('B')
        self.assertEqual((revision()['status'], revision()['value']), ('PASS', 'B'))
        (self.root / 'fab' / 'board.gbl').write_text('exported afterwards')
        (self.root / 'design' / 'release-B.md').write_text('# Release note')
        self.assertEqual(revision()['status'], 'PASS')
        (self.root / 'bom.csv').write_text((self.root / 'bom.csv').read_text() + 'R1,1,X,Y,res\n')
        self.assertEqual(revision()['status'], 'FAIL')
        self.assertIn('bom.csv', revision()['note'])

    def test_ledger_errors_fail(self):
        for f in ('bom.csv', 'model.py'):
            shutil.copy(ROOT.parent / 'examples' / 'fan-controller' / f, self.root / f)
        shutil.copy(ROOT.parent / 'examples' / 'fan-controller' / 'ledger.toml', self.root / 'design' / 'ledger.toml')
        code, rows, _ = self.run_gate()
        self.assertEqual(rows['Ledger']['status'], 'FAIL')
        self.assertIn('2 errors', rows['Ledger']['value'])

    def test_worksheet_rerun_uses_its_checker(self):
        (self.root / 'design' / 'pdn').mkdir()
        shutil.copy(ROOT / 'templates' / 'pdn.toml', self.root / 'design' / 'pdn' / 'core.toml')
        _, rows, _ = self.run_gate()
        r = rows['Worksheet design/pdn/core.toml']
        self.assertEqual(r['status'], 'UNVERIFIED')          # the template gives 0 FAIL, 1 UNVERIFIED
        self.assertIn('0 FAIL, 1 UNVERIFIED', r['value'])

    def test_unfinished_task_and_open_ruling_fail_plan(self):
        (self.root / 'design' / 'progress.md').write_text('# Progress\n')
        self.assertEqual(self.run_gate()[1]['Plan']['status'], 'FAIL')
        (self.root / 'design' / 'progress.md').write_text(
            '# Progress\n\n## T1 - ruled - 2026-12-20\nBy: Jo\nDecision: accept\nOpen: re-run after CR-2\n')
        r = self.run_gate()[1]['Plan']
        self.assertEqual(r['status'], 'FAIL')
        self.assertIn('re-run after CR-2', r['note'])

    def test_a_stopped_release_task_is_not_a_done_plan(self):
        prog = self.root / 'design' / 'progress.md'
        prog.write_text(prog.read_text() + '\n## T2 - stopped - 2026-12-20\nKind: input\nReason: schematic fault\n')
        r = self.run_gate()[1]['Plan']
        self.assertEqual(r['status'], 'FAIL')
        self.assertIn('T2', r['note'])

    def test_agent_decisions_need_a_named_review(self):
        self.assertNotIn('Decisions', self.run_gate()[1])
        p = self.root / 'design' / 'progress.md'
        p.write_text(p.read_text() + '\n## D1 - decided - 2026-12-20 (T1)\nDecision: Q1 = EXQ6015\nWhy: cooler\nIf wrong: swap\n')
        r = self.run_gate()[1]['Decisions']
        self.assertEqual(r['status'], 'UNVERIFIED')
        self.assertIn('Q1 = EXQ6015', r['note'])
        p.write_text(p.read_text() + '\n## D1 - accepted - 2026-12-21\nBy: Jo\n')
        _, rows, _ = self.run_gate()
        self.assertEqual((rows['Decisions']['status'], rows['Plan']['status']), ('PASS', 'PASS'))

    def test_open_major_finding_fails_and_unsigned_review_unverified(self):
        p = self.root / 'design' / 'reviews' / 'R1-schematic.md'
        p.write_text(REVIEW.replace('| closed |', '| open |'))
        self.assertEqual(self.run_gate()[1]['Review design/reviews/R1-schematic.md']['status'], 'FAIL')
        p.write_text(REVIEW.split('## Sign-off')[0])
        self.assertEqual(self.run_gate()[1]['Review design/reviews/R1-schematic.md']['status'], 'UNVERIFIED')

    def review(self, status, severity='Major'):
        p = self.root / 'design' / 'reviews' / 'R1-schematic.md'
        p.write_text(REVIEW.replace('| closed |', f'| {status} |').replace('| Major |', f'| {severity} |'))
        return self.run_gate()[1]['Review design/reviews/R1-schematic.md']

    def test_only_an_exact_status_closes_a_finding(self):
        """ "not fixed" used to count as closed, because it holds the word."""
        for status in ('not fixed', 'to be fixed', 'fixed in the next revision', 'closed when R5 arrives', 'unresolved', 'done?', ''):
            r = self.review(status)
            self.assertEqual(r['status'], 'FAIL', status)
            self.assertIn('F1 Major', r['note'])
        for status in ('closed', 'Fixed', '**closed**', 'closed 2026-12-20', 'waived by Jo', 'accepted by Jo Doe on 2026-12-20'):
            self.assertEqual(self.review(status)['status'], 'PASS', status)

    def test_a_severity_that_is_not_minor_holds_the_release(self):
        self.assertEqual(self.review('open', 'Important')['status'], 'FAIL')
        self.assertEqual(self.review('open', 'Minor')['status'], 'PASS')

    def test_a_review_without_the_tables_is_not_a_pass(self):
        p = self.root / 'design' / 'reviews' / 'R1-schematic.md'
        name = 'Review design/reviews/R1-schematic.md'
        p.write_text('# Review\n\nLooks good.\n\n' + REVIEW[REVIEW.index('## Sign-off'):])
        self.assertEqual(self.run_gate()[1][name]['status'], 'UNVERIFIED')
        p.write_text(REVIEW.replace(' Status |', ' State |'))
        self.assertEqual(self.run_gate()[1][name]['status'], 'FAIL')
        for said in ('not approved', 'rejected'):
            p.write_text(REVIEW.replace('| approved |', f'| {said} |'))
            self.assertEqual(self.run_gate()[1][name]['status'], 'FAIL', said)
        for said in ('', 'waiting for the layout', 'approved?', 'no objection so far'):
            p.write_text(REVIEW.replace('| approved |', f'| {said} |'))
            self.assertEqual(self.run_gate()[1][name]['status'], 'UNVERIFIED', said)

    def test_a_rejection_stands_until_the_same_person_signs_again(self):
        p = self.root / 'design' / 'reviews' / 'R1-schematic.md'
        name = 'Review design/reviews/R1-schematic.md'
        no = REVIEW.replace('| approved |', '| rejected: no fuse |')
        p.write_text(no + '| Test | Ann | 2026-12-21 | approved |\n')
        self.assertEqual(self.run_gate()[1][name]['status'], 'FAIL')
        p.write_text(no + '| Lead | Jo | 2026-12-22 | approved |\n')
        self.assertEqual(self.run_gate()[1][name]['status'], 'PASS')

    def erc(self, violations):
        """The gate line with KiCad's answer replaced by this list."""
        (self.root / 'hw' / 'board.kicad_sch').write_text('(kicad_sch)')

        def kicad(*args):
            Path(args[args.index('-o') + 1]).write_text(json.dumps({'sheets': [{'violations': violations}]}))
        with mock.patch.object(rc.pcb_tool, 'kicad_cli', side_effect=kicad):
            return self.run_gate()[1]['Electrical rules']

    def test_electrical_rules(self):
        self.assertEqual(self.erc([])['status'], 'PASS')
        self.assertEqual(self.erc([{'severity': 'warning', 'description': 'off grid'}])['status'], 'PASS')
        pin = {'severity': 'error', 'description': 'Pin not connected', 'items': [{'description': 'U1 Pin 3'}]}
        r = self.erc([pin])
        self.assertEqual(r['status'], 'FAIL')
        self.assertIn('U1 Pin 3', r['note'])
        self.assertEqual(self.erc([{**pin, 'excluded': True}])['status'], 'PASS')              # a person excluded it in KiCad
        with mock.patch.object(rc.pcb_tool, 'kicad_cli', side_effect=rc.pcb_tool.Bad('kicad-cli not found')):
            self.assertEqual(self.run_gate()[1]['Electrical rules']['status'], 'UNVERIFIED')

    @unittest.skipUnless(shutil.which('kicad-cli'), 'kicad-cli not installed')
    def test_electrical_rules_with_the_real_kicad(self):
        (self.root / 'hw' / 'board.kicad_sch').write_text('(kicad_sch (version 20230121) (generator eeschema) (uuid 5b1c2f7e-0000-4000-8000-000000000001) (paper "A4") (lib_symbols))')
        self.assertEqual(self.run_gate()[1]['Electrical rules']['status'], 'PASS')
        (self.root / 'hw' / 'board.kicad_sch').write_text('not a schematic')
        self.assertEqual(self.run_gate()[1]['Electrical rules']['status'], 'FAIL')

    def test_only_the_marked_task_may_be_open(self):
        """A task was once taken for the release because its title held the word."""
        plan = self.root / 'design' / 'plan.md'
        coil = '### T3 - Size the brake-release coil driver\nSpec: R1\nInputs: x\nOutput: y\nVerification: margin >= 20 %\nBlocks: T2\n'
        plan.write_text(PLAN + '\n' + coil)
        r = self.run_gate()[1]['Plan']
        self.assertEqual(r['status'], 'FAIL')
        self.assertIn('T3 Size the brake-release coil driver', r['note'])
        plan.write_text(PLAN.replace('Gate: release\n', ''))
        r = self.run_gate()[1]['Plan']
        self.assertEqual(r['status'], 'FAIL')
        self.assertIn('Gate: release', r['note'])
        plan.write_text('# Plan\n')
        self.assertEqual(self.run_gate()[1]['Plan']['status'], 'UNVERIFIED')

    def test_the_test_plan_names_every_requirement(self):
        (self.root / 'test' / 'test-plan.md').write_text('x REQ-P1\n')
        r = self.run_gate()[1]['Test']
        self.assertEqual((r['status'], r['value']), ('UNVERIFIED', '1 of 2 IDs'))
        self.assertIn('REQ-E2', r['note'])

    def test_a_worksheet_that_no_checker_reads_is_shown(self):
        (self.root / 'design' / 'convertors').mkdir()
        shutil.copy(ROOT / 'templates' / 'converter.toml', self.root / 'design' / 'convertors' / '3v3.toml')
        self.assertEqual(self.run_gate()[1]['Worksheet design/convertors/3v3.toml']['status'], 'UNVERIFIED')

    def test_the_schematic_is_compared_with_its_table(self):
        (self.root / 'design' / 'connections.toml').write_text('nonsense = 1\n')
        self.assertEqual(self.run_gate()[1]['Schematic']['status'], 'UNVERIFIED')         # no netlist
        (self.root / 'hw' / 'x.net').write_text('(export (version "E") (components) (nets))')
        self.assertEqual(self.run_gate()[1]['Schematic']['status'], 'FAIL')
        shutil.copy(FX.parent / 'relay-node' / 'design' / 'connections.toml', self.root / 'design' / 'connections.toml')
        r = self.run_gate()[1]['Schematic']
        self.assertEqual(r['status'], 'FAIL')                                             # an empty netlist lacks every part
        self.assertRegex(r['value'], r'[1-9]\d* FAIL')

    def test_the_board_table_is_checked(self):
        (self.root / 'design' / 'board.toml').write_text('nonsense = 1\n')
        r = self.run_gate()[1]['Board']
        self.assertEqual((r['status'], r['value']), ('FAIL', 'check did not run'))

    def test_a_missing_kicad_is_not_a_fault_of_the_board(self):
        for said, want in (('pcb_tool: kicad-cli not found: install KiCad 8 or newer', 'UNVERIFIED'), ('pcb_tool: design/board.toml: no [board]', 'FAIL')):
            (self.root / 'design' / 'board.toml').write_text('')
            s = rc.Sheet()
            with mock.patch.object(rc, 'run', return_value=(2, said)):
                rc.gate_board(self.root, s)
            self.assertEqual(s.rows[0]['status'], want)

    def test_an_empty_parts_list_is_not_a_pass(self):
        (self.root / 'design' / 'parts.md').write_text('# Parts\n')
        self.assertEqual(self.run_gate()[1]['Parts']['status'], 'UNVERIFIED')

    def test_changelog_needs_this_revision(self):
        self.assertEqual(self.run_gate('--rev', 'C')[1]['Changes']['status'], 'FAIL')

    def test_flagged_part_and_incomplete_package(self):
        (self.root / 'design' / 'parts.md').write_text('| Q2 | EXQ3001-T | rev A | NRND |\n')
        (self.root / 'fab' / 'positions.csv').unlink()
        _, rows, _ = self.run_gate()
        self.assertEqual(rows['Parts']['status'], 'UNVERIFIED')
        self.assertEqual(rows['Package files']['status'], 'FAIL')
        self.assertIn('missing: placement', rows['Package files']['note'])

    def test_missing_items_are_never_pass(self):
        empty = tempfile.TemporaryDirectory()
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = rc.main(['--root', empty.name, '--json'])
        out = json.loads(buf.getvalue())
        empty.cleanup()
        self.assertEqual(out['counts']['PASS'], 0)
        self.assertEqual(code, 3)


if __name__ == '__main__':
    unittest.main()
