"""Run: python3 -m unittest discover -s tests   (from the repository root)
The rules that every checker shares: a value that is missing, misspelled or without a source never gives a PASS."""
import importlib, io, json, re, sys, tempfile, tomllib, unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent / 'plugin' / 'scripts'))
import ledger_check  # noqa: E402
import worksheet as ws  # noqa: E402

ROOT = HERE.parent / 'plugin'
FX = HERE / 'fixtures'
TEMPLATES = {'analog': 'analog', 'converter': 'converter', 'enclosure': 'enclosure', 'fixture': 'fixture', 'gate_drive': 'gate-drive', 'hv_emc': 'hv-emc',
             'interface': 'interfaces', 'mcu': 'mcu', 'operation': 'operation', 'pdn': 'pdn', 'protection': 'protection', 'thermal': 'thermal'}


def checker(name):
    return importlib.import_module(f'{name}_check')


def run(name, text, *extra):
    """(exit code, rows by name, what went to stderr)"""
    out, err = io.StringIO(), io.StringIO()
    with tempfile.TemporaryDirectory() as t, redirect_stdout(out), redirect_stderr(err):
        f = Path(t) / 'x.toml'
        f.write_text(text)
        first = ['check'] if name == 'fixture' else []
        code = checker(name).main([*first, str(f), '--json', *extra])
    return code, {r['row']: r for r in json.loads(out.getvalue())['rows']} if code != 2 else {}, err.getvalue()


def template(name):
    return (ROOT / 'templates' / f'{name}.toml').read_text()


class Keys(unittest.TestCase):
    KEYS = {'': 'name vin', 'losses': 'rds_ctrl_hot qg', 'budget.term': 'value', 'clamp.ipp': None, 'probe.*': 'tip'}

    def wrong(self, text):
        return ws.unknown_keys(tomllib.loads(text), self.KEYS)

    def test_known_keys_and_free_text(self):
        self.assertEqual(self.wrong('name = "x"\nvin = 1\n[losses]\nqg = 0\nsource = "x"\nnote = "x"\nqg_source = "x"\nfit_note = "x"\n'
                                    '[[budget]]\nname = "a"\n[[budget.term]]\nvalue = 1\n[clamp.ipp]\n"8/20" = 1\n[probe.small]\ntip = 1\n'), [])

    def test_a_misspelled_key_names_the_nearest(self):
        self.assertEqual(self.wrong('[losses]\nrds_control_hot = 1\n'), ['losses.rds_control_hot is not a key that this checker reads (did you mean rds_ctrl_hot?)'])
        self.assertIn('did you mean losses?', self.wrong('[loses]\nqg = 1\n')[0])
        self.assertIn('budget.term.valu', self.wrong('[[budget]]\n[[budget.term]]\nvalu = 1\n')[0])
        self.assertIn('did you mean tip?', self.wrong('[probe.small]\ntipp = 1\n')[0])

    def test_a_value_where_a_table_belongs(self):
        self.assertEqual(self.wrong('losses = 3\n'), ['losses must be a table'])

    def test_every_checker_refuses_a_misspelled_key(self):
        for name, file in TEMPLATES.items():
            with self.subTest(name):
                d = tomllib.loads(template(file))
                table = next(k for k, v in d.items() if (isinstance(v, dict) or isinstance(v, list) and isinstance(v[0], dict)) and f'{k}.*' not in checker(name).KEYS)
                head = f'[[{table}]]' if isinstance(d[table], list) else f'[{table}]'
                code, _, err = run(name, re.sub(rf'^{re.escape(head)}.*$', r'\g<0>\nmisspeled = 1', template(file), count=1, flags=re.M))
                self.assertEqual(code, 2)
                self.assertIn(f'{table}.misspeled is not a key', err)

    def test_every_template_key_is_known_also_the_optional_ones(self):
        for name, file in [*TEMPLATES.items(), ('converter', 'converter-flyback')]:
            keys = checker(name).KEYS
            known = set(' '.join(v or '' for v in keys.values()).split()) | ws.FREE | {part for path in keys for part in path.split('.')}
            for key in re.findall(r'^#? ?(\w+) = ', template(file), re.M):
                with self.subTest(f'{file}: {key}'):
                    self.assertTrue(key in known or key.endswith('_source'))
            self.assertEqual(ws.unknown_keys(tomllib.loads(template(file)), keys), [], file)


class Values(unittest.TestCase):
    RANGES = {'share': 'efficiency cap.retention', 'henry': 'coil.l', 'any': 'gain field.enum.*'}

    def wrong(self, text):
        return ws.wrong_values(tomllib.loads(text), self.RANGES)

    def test_values_that_can_be(self):
        self.assertEqual(self.wrong('name = "4"\nefficiency = 1\nvin = [0, 60]\ngain = -3\nflag = true\n[coil]\nl = 4.7e-6\n[[cap]]\nretention = 0\n'
                                    '[field.enum]\noff = -1\n'), [])

    def test_values_that_cannot(self):
        for text, want in (('iout = -3', 'iout = -3 cannot be negative'), ('vin = [5, -1]', 'vin = -1 cannot be negative'), ('x = inf', 'not a finite'),
                           ('gain = nan', 'not a finite'), ('efficiency = 1.4', 'efficiency = 1.4 is outside 0 to 1'), ('efficiency = "1.4"', 'outside 0 to 1'),
                           ('[coil]\nl = 4.7', 'coil.l = 4.7 is outside 1e-13 to 0.5 H'), ('[[cap]]\nretention = 0.5\n[[cap]]\nretention = 60', 'cap.retention = 60')):
            with self.subTest(text):
                bad = self.wrong(text)
                self.assertEqual(len(bad), 1)
                self.assertIn(want, bad[0])

    def test_every_range_names_a_key_of_its_checker(self):
        for name in TEMPLATES:
            c = checker(name)
            for kind, paths in c.RANGES.items():
                self.assertIn(kind, ws.UNITS)
                for path in paths.split():
                    table, _, key = path.rpartition('.')
                    with self.subTest(f'{name}: {path}'):
                        self.assertTrue(key == '*' and table in c.KEYS or key in c.KEYS[table].split())

    def test_every_checker_refuses_a_negative_and_an_infinite_value(self):
        for name, file in TEMPLATES.items():
            text = template(file)
            signed = ' '.join(checker(name).RANGES.get(k, '') for k in ('any', 'celsius', 'altitude')).split()
            d = tomllib.loads(text)
            table, key, value = next((t, k, v) for t, x in d.items() for one in [x[0] if isinstance(x, list) else x] if isinstance(one, dict)
                                     for k, v in one.items() if type(v) in (int, float) and v and f'{t}.{k}' not in signed)
            for bad in ('-1', 'inf'):
                with self.subTest(f'{name}: {table}.{key} = {bad}'):
                    changed = re.sub(rf'^{key} = [^#\n]+', f'{key} = {bad} ', text, count=1, flags=re.M)
                    code, _, err = run(name, changed)
                    self.assertEqual(code, 2)
                    self.assertIn(f'{key} = {bad}', err)


class Sources(unittest.TestCase):
    def test_what_counts_as_a_source(self):
        for text in ('EXQ6015 rev B p.4', 'measured: test/a.csv', 'none needed: no capacitor holds a charge'):
            self.assertTrue(ws.sourced({'source': text}), text)
        for text in ('', 'TBD', 'typical', 'from memory', 'Estimate from the layout', 'assumption', 'none', '<MPN>', 'PLACEHOLDER: MPN'):
            self.assertFalse(ws.sourced({'source': text}), text)
        self.assertFalse(ws.sourced({}))

    def test_no_template_passes_as_it_is(self):
        """The numbers in the templates are placeholders."""
        for name, file in [*TEMPLATES.items(), ('converter', 'converter-flyback')]:
            self.assertEqual(run(name, template(file))[0], 3, file)


class Policy(unittest.TestCase):
    def load(self, text, **kw):
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / 'policy.toml'
            p.write_text(text)
            return ws.load_policy(p, 'x', {'limit': 1, 'tj': 115}, **kw)

    def test_a_misspelled_limit_is_refused(self):
        with self.assertRaisesRegex(ValueError, 'did you mean limit'):
            self.load('[x]\nlimitt = 2\n')

    def test_the_profile_must_exist(self):
        with self.assertRaisesRegex(ValueError, r'no \[derating.military\]'):
            self.load('[project]\nderating_profile = "military"\n[derating.industrial]\ntj_max_c = 100\n', derating={'tj': 'tj_max_c'})

    def test_own_section_over_profile_over_default(self):
        prof = '[derating.industrial]\ntj_max_c = 100\n'
        self.assertEqual(self.load(prof, derating={'tj': 'tj_max_c'})[0]['tj'], 100)
        self.assertEqual(self.load(prof + '[x]\ntj = 90\n', derating={'tj': 'tj_max_c'})[0]['tj'], 90)
        self.assertIn('built-in default used: tj 115', self.load('[derating.industrial]\nother = 1\n', derating={'tj': 'tj_max_c'})[1])

    def test_the_policy_template_fits_every_checker(self):
        for name in TEMPLATES:
            self.assertEqual(checker(name).load_policy(ROOT / 'templates' / 'policy.toml')[0].keys(), checker(name).DEFAULTS.keys(), name)


class ConverterLosses(unittest.TestCase):
    """The case that used to pass: losses left out counted as 0 W, and the junction stood at ambient."""
    ROW = 'IC junction temperature'

    def losses(self, body):
        head, _, _ = template('converter').partition('\n[losses]')
        return run('converter', head + '\n[losses]\nsource = "EXU3301 rev C p.7"\n' + body)

    def test_only_the_thermal_resistance_given(self):
        code, rows, _ = self.losses('theta_ja = 40\nambient_max = 70\n')
        self.assertEqual((code, rows[self.ROW]['status']), (3, 'UNVERIFIED'))
        self.assertIn('rds_ctrl_hot', rows['all losses']['note'])

    def test_known_losses_alone_can_fail_but_not_pass(self):
        self.assertEqual(self.losses('rds_ctrl_hot = 0.6\ntheta_ja = 40\nambient_max = 70\n')[1][self.ROW]['status'], 'FAIL')     # (3 A)^2 x 0.6 x 0.25 = 1.35 W, x 40 K/W + 70 = 124 C

    def test_misspelled_loss(self):
        code, _, err = run('converter', template('converter').replace('rds_ctrl_hot', 'rds_control_hot'))
        self.assertEqual(code, 2)
        self.assertIn('did you mean rds_ctrl_hot?', err)

    def test_capacitor_without_esr_does_not_pass_the_ripple(self):
        rows = run('converter', template('converter').replace('esr = 0.003\n', ''))[1]
        self.assertEqual(rows['output ripple']['status'], 'UNVERIFIED')

    def test_everything_given_and_sourced_passes(self):
        text = template('converter').replace('PLACEHOLDER: ', 'EXU3301, ').replace('# phase_margin_deg', 'phase_margin_deg').replace('# margin_source', 'margin_source')
        self.assertEqual(run('converter', text)[1]['evidence: analysis/reports/3v3-loop.md']['status'], 'FAIL')       # nobody has written it
        text = text.replace('analysis/reports/3v3-loop.md', 'bode plot, bench')
        self.assertEqual(run('converter', text)[0], 0)
        code, rows, _ = run('converter', text.replace('efficiency = 0.9', '# efficiency'))
        self.assertEqual((code, rows['efficiency (assumed)']['status']), (3, 'UNVERIFIED'))


class ZeroForMissing(unittest.TestCase):
    """One optional key taken out of a file that is otherwise complete: its row may not pass."""
    CASES = [
        ('gate_drive', 'gate-drive', 'rg_int = 1.2\n', 'induced Vgs on the off device'),
        ('gate_drive', 'gate-drive', 'l_cs = 0.5e-9', 'induced Vgs on the off device'),
        ('gate_drive', 'gate-drive', 'di_dt = 0.5e9\n', 'induced Vgs on the off device'),
        ('gate_drive', 'gate-drive', 'r_sink = 2.0\n', 'dead time'),
        ('gate_drive', 'gate-drive', 'i_load = 1.5e-3', 'bootstrap droop'),
        ('gate_drive', 'gate-drive', 'vf = 0.6\n', 'bootstrap diode drop (assumed)'),
        ('mcu', 'mcu', 'reset_to_safe = 0.01', 'watchdog: longest time uncontrolled'),
        ('mcu', 'mcu', 'fault_time_max = 1.0', 'watchdog: longest time uncontrolled'),
        ('analog', 'analog', 'residual = 0.01', 'channel accuracy: worst-case sum'),
        ('interface', 'interfaces', 'unit_loads = 8', 'RS-485: driver load'),
        ('interface', 'interfaces', 'terminations = [120, 120]', 'RS-485: termination'),
        ('interface', 'interfaces', 'vf = 0.66', 'board-to-board SPI: velocity factor (assumed)'),
        ('pdn', 'pdn', 'l = 20e-9', 'peak |Z| 1000 Hz to 2e+07 Hz'),
        ('hv_emc', 'hv-emc', 'viotm = 6000', 'digital isolator across bus to SELV: VIOTM'),
        ('hv_emc', 'hv-emc', 'altitude_m = 2000', 'altitude (assumed)'),
        ('hv_emc', 'hv-emc', 'grade = "reinforced"', 'bus to SELV: insulation grade'),
        ('hv_emc', 'hv-emc', 'p_rating = 0.25', 'bus sense top: power per part'),
        ('protection', 'protection', 'blocker_vds_source = ', None),
        ('enclosure', 'enclosure', 'hole = ', 'tolerances'),
        ('thermal', 'thermal', 'altitude_m = ', 'altitude (assumed)'),
        ('operation', 'operation', 'host_gap_ms = ', 'bus time'),
    ]

    def test_each(self):
        for name, file, key, row in self.CASES:
            with self.subTest(f'{name}: {key}'):
                text = template(file).replace('PLACEHOLDER: ', '')
                self.assertRegex(text, rf'(?m)^{re.escape(key)}')
                before = run(name, text)[1]
                code, rows, err = run(name, re.sub(rf'(?m)^{re.escape(key)}.*\n?', '', text, count=1))
                self.assertEqual(code, 3, err)
                if row:
                    self.assertEqual(rows[row]['status'], 'UNVERIFIED')
                    self.assertNotEqual(before.get(row, {}).get('status'), 'UNVERIFIED')


class Gate(unittest.TestCase):
    def test_unbounded_on_time_is_seen_where_the_template_has_it(self):
        text = template('gate-drive').replace('# t_on_unbounded', 't_on_unbounded')
        self.assertEqual(run('gate_drive', text)[1]['100 % duty or unbounded on-time']['status'], 'FAIL')


class Ledger(unittest.TestCase):
    POLICY = {'derating': {'industrial': {'tj_max_c': 115, 'resistor_power': 0.5}}}

    def items(self, text):
        ledger_check.R = ledger_check.Report()
        d = tomllib.loads(text)
        ledger_check.check_ledger(d, {}, '.')
        ledger_check.check_stress(d, self.POLICY, {})
        return ledger_check.R.items

    def test_junction_stress_without_a_temperature_is_an_error(self):
        """The case that used to pass."""
        self.assertIn('needs applied', self.items('[stress.Q1]\nkind = "tj"\nsource = "T9.md"\n')[0]['message'])
        self.assertEqual(self.items('[stress.Q1]\nkind = "tj"\napplied = 101\nsource = "T9.md"\n'), [])
        self.assertIn('exceeds 115', self.items('[stress.Q1]\nkind = "tj"\napplied = 121\nsource = "T9.md"\n')[0]['message'])

    def test_misspelled_key(self):
        got = self.items('[params.a]\nvalue = 1\nsource = "x p.1"\nuse_in = [{file = "m.py", pattern = "(1)"}]\n')
        self.assertEqual([i['level'] for i in got], ['ERROR'])
        self.assertIn('did you mean used_in?', got[0]['message'])

    def test_no_source(self):
        self.assertEqual([i['level'] for i in self.items('[stress.R1]\nkind = "resistor_power"\napplied = 0.1\nrated = 1\n')], ['WARN'])
        self.assertEqual([i['level'] for i in self.items('[params.a]\nvalue = 1\nsource = "TBD"\n')], ['WARN'])


if __name__ == '__main__':
    unittest.main()
