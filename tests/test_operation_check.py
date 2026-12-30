"""Run: python3 -m unittest discover -s tests   (from the repository root)
Expected values are hand calculations written next to each assertion."""
import copy, io, json, sys, tempfile, tomllib, unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent / 'plugin' / 'scripts'))
import operation_check as oc  # noqa: E402

ROOT = HERE.parent / 'plugin'
TEMPLATE = ROOT / 'templates' / 'operation.toml'
BASE = tomllib.loads(TEMPLATE.read_text().replace('PLACEHOLDER: ', ''))
BASE.pop('question')


def rows(d):
    return {r['row']: r for r in oc.check(d).rows}


def changed(fn):
    d = copy.deepcopy(BASE)
    fn(d)
    return rows(d)


class Behaviour(unittest.TestCase):
    def test_sourced_template_passes(self):
        self.assertEqual({r['status'] for r in rows(BASE).values()}, {'PASS', 'INFO'})

    def test_forgotten_event(self):
        r = changed(lambda d: d['event'].append({'name': 'host silent'}))['every state answers every event']
        self.assertEqual((r['value'], r['status']), (3, 'FAIL'))       # one new event, three states

    def test_star_gives_way_to_a_named_state(self):
        def f(d):
            d['ignore'] = [x for x in d['ignore'] if x['event'] != 'start'] + [{'state': '*', 'event': 'start', 'why': 'x'}]
        r = changed(f)
        self.assertEqual(r['every state answers every event']['status'], 'PASS')
        self.assertEqual(r['one answer each']['status'], 'PASS')

    def test_two_answers_and_guards(self):
        extra = {'state': 'Running', 'event': 'stop', 'to': 'Fault'}
        self.assertEqual(changed(lambda d: d['on'].append(dict(extra)))['one answer each']['status'], 'FAIL')
        self.assertEqual(changed(lambda d: d['on'].append(dict(extra, guard='hot')))['one answer each']['status'], 'PASS')
        self.assertEqual(changed(lambda d: d['on'][0].update(guard='tank full'))['one answer each']['status'], 'FAIL')

    def test_unreachable_and_stuck(self):
        def f(d):
            d['state'].append({'name': 'Service', 'outputs': {'PUMP_ON': 'off', 'LED': 'off'}})
            d['ignore'].append({'state': 'Service', 'event': ['start', 'stop', 'dry'], 'why': 'x'})
        r = changed(f)
        self.assertEqual(r['every state can be reached']['note'], 'Service')
        self.assertEqual(r['every state can be left']['note'], 'Service')

    def test_hazard_at_reset(self):
        k = 'outputs safe at reset and without firmware'
        self.assertEqual(changed(lambda d: d['output'][0].update(at_reset='on'))[k]['status'], 'FAIL')
        self.assertEqual(changed(lambda d: d['output'][0].update(source=''))[k]['status'], 'UNVERIFIED')

    def test_start_by_itself(self):
        def f(d, **kw):
            d['event'].append({'name': 'wet again'})
            d['ignore'].append({'state': ['Stopped', 'Running'], 'event': 'wet again', 'why': 'x'})
            d['on'].append({'state': 'Fault', 'event': 'wet again', 'to': 'Running', 'guard': 'was running', **kw})
            d['ignore'].append({'state': 'Fault', 'event': 'wet again', 'why': 'x', 'guard': 'otherwise'})
        k = 'Fault + wet again -> Running'
        self.assertEqual(changed(f)[k]['status'], 'FAIL')
        self.assertEqual(changed(lambda d: f(d, open='ask'))[k]['status'], 'UNVERIFIED')
        self.assertEqual(changed(lambda d: f(d, accepted_by='R. Diaz, 2026-12-01'))[k]['status'], 'PASS')

        def no_stop(d):                    # waiting to start again, and stop is ignored there
            f(d, accepted_by='R. Diaz, 2026-12-01')
            d['on'] = [x for x in d['on'] if (x['state'], x['event']) != ('Fault', 'stop')]
            d['ignore'].append({'state': 'Fault', 'event': 'stop', 'why': 'x'})
        self.assertEqual(changed(no_stop)['stop works wherever a hazard is on or can start by itself']['note'], 'Fault ignores stop')

        def forgot(d):                     # the same, with no answer at all
            no_stop(d)
            d['ignore'].pop()
        self.assertEqual(changed(forgot)['stop works wherever a hazard is on or can start by itself']['note'], 'Fault has no answer to stop')

    def test_open_points_never_pass(self):
        r = changed(lambda d: (d['bus'].update(open='8E1?', built='8E1', who='R. Diaz'), d.update(question=[{'question': 'who cleans it?'}])))
        self.assertEqual((r['open: link to the host']['status'], r['open: general']['status']), ('UNVERIFIED', 'UNVERIFIED'))

    def test_clearing_a_fault_does_not_start(self):
        def f(d):
            next(x for x in d['on'] if x['state'] == 'Fault')['to'] = 'Running'
        self.assertIn('two actions', changed(f)['Fault + stop -> Running']['note'])


class Numbers(unittest.TestCase):
    def test_reaction(self):
        # 50 + 5 x 100 + 10 = 560 ms against 0.8 x 1000; at 200 ms per reading 1060
        r = changed(lambda d: d['reaction'][0]['terms'][1].update(period_ms=200))['reaction: dry pump -> PUMP_ON off']
        self.assertEqual((r['value'], r['status']), (1060.0, 'FAIL'))

    def test_memory_wear(self):
        # every 10 s for 10 years = 3.16e7 writes against 255 x 2 x 10000 = 5.1e6: gone after 1.6 years
        r = changed(lambda d: d['setting'][0].update(write_every_s=10))['memory writes over the life']
        self.assertEqual((r['value'], r['status']), ('3.16e+07', 'FAIL'))
        self.assertIn('1.6 years', r['note'])

    def test_setting_beyond_the_hardware(self):
        self.assertEqual(changed(lambda d: d['setting'][0].update(max=3300))['Speed: range inside hard_max']['status'], 'FAIL')

    def test_control_band_and_requirement(self):
        # up to 3000 swinging by 250 passes 3200; limited to 2900 it misses what the requirement wants to set
        self.assertEqual(changed(lambda d: d['setting'][0].update(band=250))['Speed: range inside hard_max']['status'], 'FAIL')
        self.assertEqual(changed(lambda d: d['setting'][0].update(max=2900))['Speed: range covers required_max']['status'], 'FAIL')
        self.assertEqual(changed(lambda d: d['setting'][0].update(max=2900, open='?'))['Speed: range covers required_max']['status'], 'UNVERIFIED')

    def test_bus_time(self):
        # 9600 baud, 11 bits: 1.1458 ms per character. Read 2: 8 + 9 = 17 characters = 19.48 ms, answer 10 ms,
        # silence 3.5 characters = 4.01 ms, less than the host's 5 ms: 34.48 ms
        self.assertAlmostEqual(oc.exchange_ms(BASE['poll'][0], BASE['bus']), 34.48, places=2)
        # 4 nodes: 4 x 34.48 + 0.4 x 33.33 = 151.2; 24 nodes: 907 ms > 800
        self.assertEqual(rows(BASE)['bus time per cycle']['value'], 151.2)
        self.assertEqual(changed(lambda d: d['bus'].update(nodes=24))['bus time per cycle']['status'], 'FAIL')

    def test_register_faults(self):
        k = 'registers: type, scale and range agree'
        self.assertEqual(changed(lambda d: d['register'][2].update(scale=0.01))[k]['status'], 'FAIL')      # 300000 in 16 bits
        self.assertEqual(changed(lambda d: d['register'][0]['enum'].pop('Fault'))[k]['status'], 'FAIL')
        self.assertEqual(changed(lambda d: d['register'][1].update(type='u32'))['register addresses']['status'], 'FAIL')
        self.assertEqual(changed(lambda d: d['register'][1].update(access='w'))['read status: registers exist']['status'], 'FAIL')

    def test_silent_host_has_to_be_decided(self):
        self.assertEqual(changed(lambda d: d.pop('host_loss'))['host goes silent']['status'], 'FAIL')


class Command(unittest.TestCase):
    def run_main(self, *args):
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(out):
            code = oc.main([str(a) for a in args])
        return code, out.getvalue()

    def test_template_has_no_fail(self):
        code, text = self.run_main(TEMPLATE, '--policy', ROOT / 'templates' / 'policy.toml', '--json')
        self.assertEqual((code, json.loads(text)['counts']['FAIL']), (3, 0))

    def test_policy_and_defaults_agree(self):
        self.assertEqual(oc.load_policy(ROOT / 'templates' / 'policy.toml')[0], oc.DEFAULTS)

    def test_write_keeps_the_prose(self):
        with tempfile.TemporaryDirectory() as t:
            f = Path(t) / 'operation.md'
            f.write_text((ROOT / 'templates' / 'operation.md').read_text().replace('## 6.', 'My words\n\n## 6.'))
            for _ in range(2):
                self.run_main(TEMPLATE, '--write', f)
            text = f.read_text()
            self.assertEqual(text.count('### Next state'), 1)
            self.assertIn('My words', text)
            f.write_text('no marks')
            code, _ = self.run_main(TEMPLATE, '--write', f)
            self.assertEqual((code, f.read_text()), (2, 'no marks'))

    def test_guards_read_well(self):
        d = copy.deepcopy(BASE)
        d['on'][0]['guard'] = 'tank full'
        d['ignore'].append({'state': 'Stopped', 'event': 'start', 'guard': 'otherwise', 'why': 'x'})
        self.assertIn('if tank full: Running; otherwise -', oc.tables(d, 'x'))

    def test_unknown_names_are_bad_input(self):
        with tempfile.TemporaryDirectory() as t:
            f = Path(t) / 'o.toml'
            f.write_text(TEMPLATE.read_text().replace('to = "Running"', 'to = "Runing"'))
            self.assertEqual(self.run_main(f)[0], 2)


if __name__ == '__main__':
    unittest.main()
