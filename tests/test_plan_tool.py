"""Run: python3 -m unittest discover -s tests   (from the repository root)
Uses the made-up fan-controller plan in evals/fixtures/plan-fan (T1, T2 done; T3 blocks T4;
T4 and T5 block T6; T6 blocks T7)."""
import io, os, shutil, sys, tempfile, unittest
from contextlib import redirect_stdout, redirect_stderr
from pathlib import Path
from unittest import mock

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent / 'plugin' / 'scripts'))
import plan_tool as pt  # noqa: E402

FX = HERE.parent / 'evals' / 'fixtures' / 'plan-fan'
TEMPLATE = HERE.parent / 'plugin' / 'templates' / 'plan.md'


class PlanToolTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        d = Path(self.tmp.name)
        shutil.copy(FX / 'plan.md', d / 'plan.md')
        shutil.copy(FX / 'progress.md', d / 'progress.md')
        self.plan, self.prog = d / 'plan.md', d / 'progress.md'
        env = mock.patch.dict(os.environ, {'SUPERCIRCUITS_CONFIG': str(d / 'config')})
        env.start()
        self.addCleanup(env.stop)
        self.run_cmd('trust', '--by', 'Priya')

    def tearDown(self):
        self.tmp.cleanup()

    def run_cmd(self, *args, plan=None):
        buf = io.StringIO()
        with redirect_stdout(buf), redirect_stderr(buf):
            code = pt.main([*args, '--plan', str(plan or self.plan), '--progress', str(self.prog)])
        return code, buf.getvalue()

    def status(self):
        code, out = self.run_cmd('status')
        self.assertEqual(code, 0)
        rows = {}
        for line in out.splitlines():
            parts = line.split()
            if parts and parts[0].startswith('T') and parts[0][1:].isdigit():
                rows[parts[0]] = parts[1]
        return rows, out

    PLAN = ("# P\n\n### T1 - a\nSpec: R1\nInputs: x\nOutput: design/a.toml\nProduces: Vout_v; fsw_hz\n"
            "Verification: 0 FAIL\nCheck: `{cmd}`\nExpect: 0 FAIL\nBlocks: {blocks}\n\n"
            "### T2 - b\nSpec: R1\nInputs: x\nOutput: design/b.toml\nConsumes: fsw_hz (from T1); Vin_v\n"
            "Verification: signed by the lead\nBlocks: none\n")

    def small(self, cmd="echo '0 FAIL'", blocks='T2'):
        p = self.plan.with_name('small.md')
        p.write_text(self.PLAN.format(cmd=cmd, blocks=blocks))
        self.prog = self.plan.with_name('small-progress.md')
        return p

    def test_done_asks_about_limits_the_check_does_not_test(self):
        p = self.small()
        p.write_text(p.read_text().replace('Verification: 0 FAIL', 'Verification: 0 FAIL; area <= 50 %'))
        code, out = self.run_cmd('done', 'T1', plan=p)
        self.assertEqual(code, 1)
        self.assertIn('area <= 50 %', out)
        self.assertEqual(self.run_cmd('done', 'T1', '--evidence', 'area.py -> 48 % <= 50 %', plan=p)[0], 0)

    REPLACED = ("### T3 - a again\nSpec: R1\nInputs: x\nOutput: design/a.toml\nProduces: Vout_v; fsw_hz\n"
                "Verification: 0 FAIL\nBlocks: T2\n")

    def test_replace_hands_over_what_a_task_blocks(self):
        p = self.small()
        p.write_text(p.read_text() + '\n' + self.REPLACED)
        self.assertEqual(self.run_cmd('scan', plan=p)[0], 1)                      # two makers of fsw_hz
        self.assertEqual(self.run_cmd('replace', 'T1', '--with', 'T9', '--reason', 'x', plan=p)[0], 2)
        self.assertEqual(self.run_cmd('replace', 'T1', '--with', 'T3', '--reason', 'better stage', plan=p)[0], 0)
        self.assertEqual(self.run_cmd('scan', plan=p)[0], 0)
        code, out = self.run_cmd('status', plan=p)
        self.assertIn('by T3', out)
        self.assertRegex(out, r'T2 +waiting .*on T3')
        self.run_cmd('done', 'T3', '--evidence', 'a -> 0 FAIL', plan=p)
        self.assertEqual(self.run_cmd('done', 'T2', '--evidence', 'review.md -> signed Jo', plan=p)[0], 0)
        code, out = self.run_cmd('finish', plan=p)
        self.assertEqual(code, 0, out)

    def test_replace_refuses_a_task_that_drops_a_requirement(self):
        p = self.small()
        p.write_text(p.read_text().replace('Spec: R1', 'Spec: REQ-P1, REQ-P2', 1) + '\n'
                     + self.REPLACED.replace('R1', 'REQ-P1'))
        code, out = self.run_cmd('replace', 'T1', '--with', 'T3', '--reason', 'x', plan=p)
        self.assertEqual(code, 1)
        self.assertIn('REQ-P2', out)

    def test_a_command_of_an_untrusted_project_does_not_run(self):
        shutil.rmtree(self.plan.parent / 'config')
        mark = self.plan.parent / 'ran'
        p = self.small(cmd=f"touch {mark}; echo '0 FAIL'")
        for cmd in ('check', 'done'):
            code, out = self.run_cmd(cmd, 'T1', plan=p)
            self.assertEqual(code, 1)
            self.assertIn(f'touch {mark}', out)                      # the person sees what it is
        self.assertFalse(mark.exists())
        code, out = self.run_cmd('trust', plan=p)
        self.assertEqual(code, 0)
        self.assertIn(f'touch {mark}', out)
        self.assertEqual(self.run_cmd('check', 'T1', plan=p)[0], 1)  # listing is not trusting
        self.assertEqual(self.run_cmd('trust', '--by', 'Claude', plan=p)[0], 2)
        self.assertEqual(self.run_cmd('trust', '--by', 'Priya', plan=p)[0], 0)
        self.assertEqual(self.run_cmd('check', 'T1', plan=p)[0], 0)
        self.assertTrue(mark.exists())

    def test_a_requirement_without_a_task_is_listed(self):
        p = self.plan.with_name('req.md')
        rows = ''.join(f'| REQ-C{i} | x | 1 V |\n' for i in range(1, 6)) + '| REQ-P1 | x | 1 V |\n'
        (p.parent / 'design.md').write_text(f'# X\n## 3. Requirements\n| ID | Requirement | Limit |\n|---|---|---|\n{rows}')
        p.write_text('### T1 - A\nSpec: REQ-C1 to REQ-C3, REQ-P1 (9 V)\nInputs: x\nOutput: y\nVerification: 0 FAIL\nBlocks: T2\n\n'
                     '### T2 - Release\nSpec: all\nInputs: x\nOutput: z\nVerification: all lines evidenced\nGate: release\nBlocks: none\n')
        code, out = self.run_cmd('lint', plan=p)
        self.assertEqual((code, out.count('no task names it')), (0, 2), out)
        self.assertIn('REQ-C4:', out)

    def test_a_stale_check_does_not_close_a_task(self):
        p = self.small(cmd="echo '0 FAIL, 0 UNVERIFIED, 3 PASS, 1 STALE'")
        self.assertIn('reports 1 STALE', self.run_cmd('done', 'T1', plan=p)[1])

    def test_trust_is_for_one_project(self):
        other = self.plan.parent / 'other' / 'design'
        other.mkdir(parents=True)
        shutil.copy(self.small(), other / 'plan.md')
        self.assertEqual(self.run_cmd('check', 'T1', plan=other / 'plan.md')[0], 1)

    def test_the_plugins_own_checks_need_no_trust(self):
        shutil.rmtree(self.plan.parent / 'config')
        sheet = HERE.parent / 'plugin' / 'templates' / 'pdn.toml'
        p = self.small(cmd=f'python3 <plugin>/scripts/pdn_check.py {sheet}')
        code, out = self.run_cmd('check', 'T1', plan=p)
        self.assertIn('0 FAIL, 1 UNVERIFIED', out)

    def test_what_counts_as_an_own_check(self):
        own = HERE.parent / 'plugin' / 'scripts'
        for cmd in ('python3 <plugin>/scripts/pdn_check.py a.toml', f'python {own}/thermal_check.py "a b.toml" --policy p.toml',
                    f'python3 {own}/pcb_tool.py check b.toml && python3 {own}/sch_tool.py check c.toml n.net',
                    'python3 /old/version/scripts/converter_check.py a.toml', f'python3 {own}/enclosure_check.py e.toml'):
            self.assertTrue(pt.own_steps(cmd), cmd)
            self.assertEqual(pt.own_steps(cmd)[0][0], sys.executable)
        self.assertEqual(pt.own_steps(f'python {own}/thermal_check.py "a b.toml"')[0][1:], [str(own / 'thermal_check.py'), 'a b.toml'])
        fake = self.plan.parent / 'pdn_check.py'
        fake.write_text('print("0 FAIL")')
        a = 'python3 <plugin>/scripts/pdn_check.py a.toml'
        for cmd in (f'{a}; rm x', f'{a} & rm x', f'{a} | tee x', f'{a} > x', f'{a} && rm x', f'{a} $(rm x)', f'{a} `rm x`', f'{a}\nrm x', f'python3 {fake} a.toml',
                    f'python3 {own}/pcb_tool.py route b.toml', f'python3 {own}/enclosure_check.py draw e.toml', f'python3 {own}/enclosure_check.py --policy p.toml draw e.toml',
                    f'python3 {own}/kicad_netlist.py n.net bom --ou x.csv', f'python3 {own}/rev_tool.py restore A', 'python3 -c "print(1)"', 'X=1 python3 a.py', 'python3 analysis/tj.py'):
            self.assertIsNone(pt.own_steps(cmd), cmd)

    def test_done_runs_the_check_and_records_what_it_saw(self):
        p = self.small()
        code, out = self.run_cmd('done', 'T1', plan=p)
        self.assertEqual(code, 0, out)
        log = self.prog.read_text()
        self.assertIn("Check: echo '0 FAIL' -> exit 0; 0 FAIL", log)
        self.assertIn('0 FAIL', (p.parent / 'work' / 'T1-check.txt').read_text())

    def test_done_refuses_a_check_that_fails_whatever_evidence_is_typed(self):
        for cmd in ("echo '2 FAIL'", "echo '0 FAIL'; exit 1", "echo '0 FAIL, 1 UNVERIFIED'", "echo nothing", "no-such-tool-x"):
            p = self.small(cmd)
            code, out = self.run_cmd('done', 'T1', '--evidence', 'it passes, 0 FAIL', plan=p)
            self.assertEqual(code, 1, cmd)
            self.assertIn('did not pass', out)
            self.assertFalse(self.prog.exists())

    def test_done_without_a_check_is_marked_as_not_run(self):
        p = self.small()
        self.run_cmd('done', 'T1', plan=p)
        code, _ = self.run_cmd('done', 'T2', plan=p)
        self.assertEqual(code, 1)
        code, _ = self.run_cmd('done', 'T2', '--evidence', 'review.md -> signed Jo', plan=p)
        self.assertEqual(code, 0)
        code, out = self.run_cmd('finish', plan=p)
        self.assertEqual(code, 0, out)
        self.assertIn('not run by the tool (1)', out)

    def test_scan_finds_order_and_conflicts(self):
        code, out = self.run_cmd('scan', plan=self.small())
        self.assertEqual(code, 0, out)
        self.assertRegex(out, r'ok +T1->T2 +fsw_hz')
        self.assertRegex(out, r'LOOK +T2 +Vin_v')
        code, out = self.run_cmd('scan', plan=self.small(blocks='none'))
        self.assertEqual(code, 1)
        self.assertIn('ORDER', out)
        p = self.small(blocks='none')
        p.write_text(p.read_text().replace('design/b.toml\n', 'design/a.toml\nProduces: fsw_hz\n'))
        code, out = self.run_cmd('scan', plan=p)
        self.assertEqual(out.count('CONFLICT'), 2, out)

    def test_lint_warns_when_a_script_has_no_check(self):
        p = self.small()
        p.write_text(p.read_text().replace("Check: `echo '0 FAIL'`\n", '').replace('0 FAIL\nExpect', 'x_check.py 0 FAIL\nExpect'))
        code, out = self.run_cmd('lint', plan=p)
        self.assertEqual(code, 0)
        self.assertIn('WARN   T1', out)

    def test_finish_lists_decisions_notes_and_unfinished(self):
        self.decide()
        self.run_cmd('note', 'T4', '--kind', 'minor', '--text', 'no plot of the cold corner')
        self.run_cmd('note', 'T4', '--kind', 'parked', '--text', 'reviewer wants 10 uF; 4.7 uF passes')
        code, out = self.run_cmd('note', 'T4', '--kind', 'verification', '--text', 'x')
        self.assertEqual(code, 2)
        code, out = self.run_cmd('finish')
        self.assertEqual(code, 1)
        for want in ('Not finished', 'If wrong:', 'no plot of the cold corner', '4.7 uF passes'):
            self.assertIn(want, out)

    def test_fixture_lints_clean(self):
        code, out = self.run_cmd('lint')
        self.assertEqual(code, 0, out)
        self.assertIn('7 task(s), 0 error(s)', out)

    def test_lint_catches_missing_fields_vague_verification_unknown_and_cycle(self):
        bad = self.plan.with_name('bad.md')
        bad.write_text('### T1 - a\nSpec: R1\nInputs: x\nOutput: y\nVerification: check\nBlocks: T2\n\n'
                       '### T2 - b\nSpec: R1\nInputs: x\nOutput: y\nVerification: margin >= 20 %\nBlocks: T1, T9\n\n'
                       '### T3 - c\nSpec: R2\nOutput: z\nVerification: script passes\nBlocks: none\n')
        code, out = self.run_cmd('lint', plan=bad)
        self.assertEqual(code, 1)
        self.assertIn('T1 (line 1): verification "check" has no pass criterion', out)
        self.assertIn('T2 (line 8): blocks unknown task T9', out)
        self.assertIn('T3 (line 15): missing "Inputs:"', out)
        self.assertIn('dependency cycle among T1, T2', out)
        self.assertIn('4 error(s)', out)

    def test_template_parses_to_one_task(self):
        tasks, order = pt.parse_plan(TEMPLATE.read_text())
        self.assertEqual(order, ['T1'])

    def test_status_derives_ready_and_waiting(self):
        rows, out = self.status()
        self.assertEqual(rows, {'T1': 'done', 'T2': 'done', 'T3': 'ready', 'T4': 'waiting',
                                'T5': 'ready', 'T6': 'waiting', 'T7': 'waiting'})
        self.assertIn('next: T3, T5', out)

    def test_start_refused_while_predecessor_open(self):
        code, out = self.run_cmd('start', 'T4')
        self.assertEqual(code, 1)
        self.assertIn('waiting on T3', out)

    def test_done_needs_evidence_without_failures(self):
        self.assertEqual(self.run_cmd('done', 'T5')[0], 1)
        code, out = self.run_cmd('done', 'T5', '--evidence', 'ldo_check -> 0 FAIL, 1 UNVERIFIED')
        self.assertEqual(code, 1)
        self.assertIn('UNVERIFIED', out)
        code, _ = self.run_cmd('done', 'T5', '--evidence', 'python3 analysis/ldo.py -> Tj 96 C <= 115 C, 0 FAIL')
        self.assertEqual(code, 0)
        self.assertEqual(self.status()[0]['T5'], 'done')
        self.assertEqual(self.run_cmd('done', 'T5', '--evidence', 'again')[0], 1)   # already done

    def test_stop_holds_dependents_and_ruling_releases_with_open_items(self):
        code, out = self.run_cmd('stop', 'T3', '--kind', 'verification', '--reason', 'trip 8.0 A, needs 9.5-10.5 A')
        self.assertEqual(code, 0)
        self.assertIn('holds T4', out)
        self.assertEqual(self.status()[0]['T3'], 'stopped')
        self.assertEqual(self.run_cmd('done', 'T3', '--evidence', 'fine')[0], 1)        # stopped needs a ruling
        self.assertEqual(self.run_cmd('rule', 'T3', '--by', 'Priya', '--decision', 'accept')[0], 1)  # no --open
        self.assertEqual(self.run_cmd('rule', 'T3', '--decision', 'accept', '--open', 'x')[0], 2)   # no --by
        code, _ = self.run_cmd('rule', 'T3', '--by', 'Priya', '--decision', 'accept until CR-4',
                               '--open', 'R1-R4 to 0.08 ohm (CR-4)')
        self.assertEqual(code, 0)
        rows, out = self.status()
        self.assertEqual((rows['T3'], rows['T4']), ('ruled', 'ready'))
        self.assertIn('open: R1-R4 to 0.08 ohm (CR-4)', out)
        self.assertIn('open items: 1', out)

    def test_stop_after_done_flags_downstream(self):
        self.run_cmd('done', 'T5', '--evidence', 'Tj 96 C <= 115 C')
        self.run_cmd('stop', 'T2', '--kind', 'input', '--reason', 'BOM R1-R4 changed')
        rows, out = self.status()
        self.assertEqual(rows['T3'], 'waiting')
        self.assertIn('upstream T2 stopped: re-verify', out)

    def test_progress_is_append_only(self):
        before = self.prog.read_text()
        self.run_cmd('start', 'T5')
        after = self.prog.read_text()
        self.assertTrue(after.startswith(before.rstrip('\n')))
        self.assertIn('## T5 - started -', after)

    def test_stop_needs_kind_and_reason(self):
        self.assertEqual(self.run_cmd('stop', 'T3', '--reason', 'x')[0], 2)
        self.assertEqual(self.run_cmd('stop', 'T9', '--kind', 'plan', '--reason', 'x')[0], 2)

    def decide(self, task='T5'):
        return self.run_cmd('decide', task, '--decision', 'U5 = EXL3301', '--why', '12 K cooler', '--if-wrong', 'swap U5')

    def test_decision_is_listed_until_a_person_reviews_it(self):
        self.assertEqual(self.run_cmd('decide', 'T5', '--decision', 'x')[0], 2)            # no why / if-wrong
        self.assertEqual(self.decide()[0], 0)
        self.assertIn('D2 recorded', self.decide()[1])
        rows, out = self.status()
        self.assertEqual(rows['T5'], 'ready')                                              # state unchanged
        self.assertIn('decisions awaiting review: 2', out)
        self.assertEqual(self.run_cmd('review', 'D1', '--by', 'the agent', '--outcome', 'accepted')[0], 2)
        self.assertEqual(self.run_cmd('review', 'D9', '--by', 'Priya', '--outcome', 'accepted')[0], 2)
        self.assertEqual(self.run_cmd('review', 'D1', '--by', 'Priya', '--outcome', 'changed')[0], 2)  # to what?
        self.assertEqual(self.run_cmd('review', 'D1', '--by', 'Priya', '--outcome', 'changed', '--decision', 'use U9')[0], 0)
        self.assertEqual(self.run_cmd('review', 'all', '--by', 'Priya', '--outcome', 'accepted')[0], 0)
        self.assertNotIn('awaiting review', self.status()[1])
        self.assertEqual([v['state'] for v in pt.parse_decisions(self.prog.read_text()).values()], ['changed', 'accepted'])

    def test_a_decision_never_releases_a_failing_task(self):
        self.run_cmd('stop', 'T3', '--kind', 'verification', '--reason', 'trip 8.0 A')
        self.decide('T3')
        rows, _ = self.status()
        self.assertEqual((rows['T3'], rows['T4']), ('stopped', 'waiting'))
        for who in ('Claude', 'agent', 'AI assistant'):
            self.assertEqual(self.run_cmd('rule', 'T3', '--by', who, '--decision', 'accept', '--open', 'x')[0], 1)
        self.assertEqual(self.status()[0]['T3'], 'stopped')

    CHECK3 = "echo 'UNVERIFIED  surge level: placeholder'; echo 'x: 0 FAIL, 1 UNVERIFIED, 4 PASS'; exit 3"

    def test_a_check_that_leaves_rows_open_needs_each_one_named(self):
        p = self.small(self.CHECK3)
        self.assertEqual(self.run_cmd('start', 'T1', plan=p)[0], 0)
        code, out = self.run_cmd('done', 'T1', plan=p)
        self.assertEqual(code, 1)
        self.assertIn('surge level: placeholder', out)
        code, out = self.run_cmd('done', 'T1', '--unverified', 'surge level: edition not read, Priya brings it', plan=p)
        self.assertEqual(code, 0, out)
        self.assertIn('open: surge level: edition not read', self.run_cmd('status', plan=p)[1])
        out = self.run_cmd('finish', plan=p)[1]
        self.assertIn('nothing has verified yet (1)', out)
        self.assertIn('Accepted by a person with items still open (0)', out)

    def test_open_rows_do_not_pass_when_the_plan_wants_none(self):
        p = self.small(self.CHECK3)
        p.write_text(p.read_text().replace('Expect: 0 FAIL', 'Expect: 0 FAIL, 0 UNVERIFIED'))
        self.assertIn('did not pass', self.run_cmd('done', 'T1', '--unverified', 'a: b', plan=p)[1])

    def test_going_on_at_risk(self):
        p = self.small()
        risk = ('risk', 'T1', '--why', 'changes D1 only', '--if-wrong', 'swap D1', '--open', 'surge level')
        self.assertEqual(self.run_cmd(*risk, plan=p)[0], 1)                          # not stopped yet
        self.run_cmd('stop', 'T1', '--kind', 'input', '--reason', 'level unknown', plan=p)
        self.assertEqual(self.run_cmd('start', 'T2', plan=p)[0], 1)
        self.assertEqual(self.run_cmd('risk', 'T1', '--why', 'x', plan=p)[0], 2)
        self.assertEqual(self.run_cmd(*risk, plan=p)[0], 0)
        self.assertEqual(self.run_cmd('start', 'T2', plan=p)[0], 0)
        self.assertEqual(self.run_cmd('done', 'T1', plan=p)[0], 1)                   # only a person closes it
        self.run_cmd('done', 'T2', '--evidence', 'signed', plan=p)
        code, out = self.run_cmd('finish', plan=p)
        self.assertEqual(code, 1)
        self.assertIn('Built on an open question, needs a person first (1)', out)
        self.assertIn('swap D1', out)
        self.assertEqual(self.run_cmd('rule', 'T1', '--by', 'Priya', '--decision', 'level 2', '--open', 'test it', plan=p)[0], 0)

    def test_what_cannot_be_undone_is_never_at_risk(self):
        p = self.small()
        self.run_cmd('stop', 'T1', '--kind', 'irreversible', '--reason', 'order boards', plan=p)
        self.assertEqual(self.run_cmd('risk', 'T1', '--why', 'x', '--if-wrong', 'y', '--open', 'z', plan=p)[0], 1)

    def test_decision_after_ruling_keeps_the_open_items(self):
        self.run_cmd('rule', 'T3', '--by', 'Priya', '--decision', 'accept', '--open', 'CR-4')
        self.decide('T4')
        self.assertIn('open: CR-4', self.status()[1])

    def test_brief_holds_the_task_its_header_and_upstream_evidence_only(self):
        self.plan.write_text(self.plan.read_text().replace('### T1 -', '## Decisions ahead\n| 1 | shunt | 0.08 ohm |\n\n### T1 -', 1))
        code, out = self.run_cmd('brief', 'T3')
        self.assertEqual(code, 0, out)
        text = (self.plan.parent / 'work' / 'T3-brief.md').read_text()
        for part in ('| 1 | shunt | 0.08 ohm |', '### T3 - Verify the current-limit', 'T2 - Set up the design ledger',
                     'every parameter has a source', '## Added by the coordinator'):
            self.assertIn(part, text)
        self.assertNotIn('### T4', text)
        self.assertNotIn('reviewed by Priya on 2026-12-18', text)          # T1 is not a direct predecessor
        self.assertEqual(self.run_cmd('brief', 'T3')[0], 1)                 # never overwrites
        self.assertEqual(self.run_cmd('brief', 'T4')[0], 1)                 # waits on T3


if __name__ == '__main__':
    unittest.main()
