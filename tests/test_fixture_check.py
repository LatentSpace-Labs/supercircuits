"""Run: python3 -m unittest discover -s tests   (from the repository root)"""
import copy, csv, io, sys, tempfile, tomllib, unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / 'plugin'
sys.path.insert(0, str(ROOT / 'scripts'))
import fixture_check as fc  # noqa: E402
import fixture_run as fr  # noqa: E402
import release_check as rc  # noqa: E402
from worksheet import Sheet  # noqa: E402


def part(ref, x, y, pads, side='F', rot=0, yard=None):
    c = f'(fp_rect (start {-yard} {-yard}) (end {yard} {yard}) (layer "{side}.CrtYd"))' if yard else ''
    return f'(footprint "x" (layer "{side}.Cu") (at {100 + x} {50 + y} {rot}) (property "Reference" "{ref}") {c} {pads})'


def spot(net, side='B', d=1.5, at='0 0', mask=True, n=1):
    return f'(pad "{n}" smd circle (at {at}) (size {d} {d}) (layers "{side}.Cu"{f""" "{side}.Mask" """ if mask else ""}) (net "{net}"))'


def joint(n, net, at):
    return f'(pad "{n}" thru_hole circle (at {at}) (size 2 2) (drill 1) (layers "*.Cu" "*.Mask") (net 3 "/Supply/{net}"))'


HOLE = '(pad "" np_thru_hole circle (at 0 0) (size 3.2 3.2) (drill 3.2) (layers "*.Cu" "*.Mask"))'
PARTS = {'H1': part('H1', 5, 5, HOLE), 'H2': part('H2', 90, 45, HOLE), 'TP1': part('TP1', 20, 20, spot('GND')), 'TP2': part('TP2', 40, 20, spot('GND')),
         'TP3': part('TP3', 20, 30, spot('+24V')), 'TP4': part('TP4', 40, 30, spot('+5V')), 'TP5': part('TP5', 60, 30, spot('GATE', 'F')),
         'J1': part('J1', 60, 20, joint(1, 'VIN', '0 0') + joint(2, 'GND', '5 0'), rot=-90), 'C1': part('C1', 70, 40, spot('+5V', 'B', 1, '-1 0') + spot('GND', 'B', 1, '1 0', n=2), 'B', yard=2)}


def pcb(parts):
    return '(kicad_pcb (version 20240108) (general (thickness 1.6)) (gr_rect (start 100 50) (end 200 100) (layer "Edge.Cuts")) ' + ' '.join(parts.values()) + ')'


def design():
    d = tomllib.loads((ROOT / 'templates' / 'fixture.toml').read_text().replace('PLACEHOLDER: ', 'drawing 7, '))
    d['board'] = 'b.kicad_pcb'
    d['pin'] = [{'at': [5, 5], 'd': 3.1}, {'at': [90, 45], 'd': 3.1}]
    d['support'] = [{'on': 'press', 'at': [30, 25], 'd': 5}]
    return d


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        self.parts, self.d = dict(PARTS), design()
        fc.P = dict(fc.DEFAULTS)

    def rows(self, access=False):
        (self.dir / 'b.kicad_pcb').write_text(pcb(self.parts))
        self.x, s = fc.check(self.d, self.dir, access)
        return {r['row']: r for r in s.rows}

    def status(self, name, access=False):
        got = [r for k, r in self.rows(access).items() if name in k]
        self.assertTrue(got, f'no row {name}')
        return got[0]['status']


class Access(Base):
    def test_a_sound_fixture_passes_every_row(self):
        self.assertEqual({k: r for k, r in self.rows().items() if r['status'] not in ('PASS', 'INFO')}, {})

    def test_the_template_has_only_placeholders_left(self):
        d = tomllib.loads((ROOT / 'templates' / 'fixture.toml').read_text())
        _, s = fc.check(d, self.dir)
        self.assertEqual({r['status'] for r in s.rows} & {'FAIL'}, set())
        self.assertIn('UNVERIFIED', {r['status'] for r in s.rows})

    def test_policy_and_defaults_agree(self):
        self.assertEqual(fc.load_policy(ROOT / 'templates' / 'policy.toml')[0], fc.DEFAULTS)

    def test_pads_turn_with_their_part(self):
        self.rows()
        j = {p['pin']: p for p in self.x.board.pads if p['ref'] == 'J1'}
        self.assertAlmostEqual(j['2']['x'], 60)
        self.assertAlmostEqual(j['2']['y'], 25)
        self.assertEqual(self.x.board.size, (100, 50))

    def test_joint_is_reached_from_below_with_or_without_its_sheet_name(self):
        for net in ('VIN', '/Supply/VIN'):
            self.d['probe'].append({'net': net, 'at': 'J1.1', 'type': 'small'})
            self.assertEqual(self.status(f'P5 {net} at J1.1: pad half'), 'PASS')
            self.d['probe'].pop()

    def test_pad_on_the_other_side_covered_or_on_another_net(self):
        self.d['probe'].append({'net': 'GATE', 'at': 'TP5', 'type': 'small'})
        self.assertIn('other side', self.rows(True)['P5 GATE at TP5']['note'])
        self.d['probe'].pop()
        self.parts['TP4'] = part('TP4', 40, 30, spot('+5V', mask=False))
        self.assertEqual(self.status('P4 +5V', True), 'FAIL')
        self.assertIn('+5V', self.rows(True)['every net in a step is reached']['note'])      # aimed at is not reached
        self.assertEqual(len([h for h in fc.view(self.x, 'probe') if h[3].startswith('P')]), 3)
        self.parts['TP4'] = part('TP4', 40, 30, spot('+3V3'))
        self.assertIn('+3V3', self.rows(True)['P4 +5V at TP4']['note'])

    def test_small_pad_and_near_part_and_edge(self):
        self.parts['TP4'] = part('TP4', 40, 30, spot('+5V', d=0.6))
        self.assertEqual(self.status('P4 +5V at TP4: pad half', True), 'FAIL')
        self.parts['TP4'] = part('TP4', 67, 40, spot('+5V'))
        self.assertEqual(self.status('P4 +5V at TP4: to the nearest part', True), 'FAIL')
        self.parts['TP4'] = part('TP4', 40, 48, spot('+5V'))
        self.assertEqual(self.status('P4 +5V at TP4: to the board edge', True), 'FAIL')

    def test_tip_near_another_net(self):
        self.parts['TP4'] = part('TP4', 40, 21.9, spot('+5V'))
        r = self.rows(True)
        self.assertEqual(r['P4 +5V at TP4: tip to the next net']['status'], 'PASS')
        self.assertEqual(r['P2 to P4']['status'], 'FAIL')
        self.parts['TP4'] = part('TP4', 40, 21.5, spot('+5V'))
        self.assertEqual(self.status('P4 +5V at TP4: tip', True), 'FAIL')

    def test_symmetrical_holes_let_the_board_in_turned_round(self):
        self.parts['H2'], self.d['pin'][1]['at'] = part('H2', 95, 45, HOLE), [95, 45]
        r = self.rows(True)['board goes in one way only']
        self.assertEqual(r['status'], 'FAIL')
        self.assertIn('180', r['value'])
        self.d['fixture']['keyed'] = 'block beside J1'
        self.assertEqual(self.status('one way', True), 'PASS')

    def test_other_holes_can_take_the_pins_too(self):
        self.parts['H3'], self.parts['H4'] = part('H3', 95, 45, HOLE), part('H4', 10, 5, HOLE)
        self.assertEqual(self.status('one way', True), 'FAIL')

    def test_pins_need_a_hole(self):
        self.d['pin'][1]['at'] = [50, 45]
        self.assertEqual(self.status('tooling pin 2', True), 'FAIL')

    def test_steps_must_be_reachable_and_fast_nets_left_alone(self):
        self.d['step'].insert(4, {'name': 'x', 'kind': 'measure', 'net': '+3V3'})
        self.assertEqual(self.status('every net in a step', True), 'FAIL')
        self.d['cable'].append({'net': '+3V3', 'ref': 'J2'})
        self.assertEqual(self.status('every net in a step', True), 'PASS')
        self.d['fast'] = [{'net': '+5*'}]
        self.assertEqual(self.status('fast or sensitive', True), 'FAIL')

    def test_before_layout_it_is_open_not_wrong(self):
        self.d['board'] = 'none.kicad_pcb'
        self.assertEqual(self.rows(True)['board']['status'], 'UNVERIFIED')

    def test_flat_part_pads_are_not_offered_as_targets(self):
        self.rows()
        t = fc.points(self.dir / 'b.kicad_pcb')
        self.assertIn('TP4', t)
        self.assertNotIn('C1', t)
        self.assertIn('| VIN | J1.1', t)


class Build(Base):
    def test_stroke_clamp_current_and_clearance(self):
        for key, value, row in (('gap', 7.3, 'pressed in'), ('gap', 9.5, 'pressed in'), ('clamp_n', 5, 'clamp force'), ('below', 7.8, 'clear the probe plate')):
            with self.subTest(key=key, value=value):
                keep = copy.deepcopy(self.d)
                self.d['fixture'][key] = value
                self.assertEqual(self.status(row), 'FAIL')
                self.d = keep
        self.d['probe'][0]['amps'] = 2
        self.assertEqual(self.status('current in one probe'), 'FAIL')
        self.d['probe'][0]['count'] = 2
        self.assertEqual(self.status('current in one probe'), 'PASS')

    def test_bending_by_hand(self):
        """One probe of 10 N, 10 mm from its presser, 1.6 mm board: 3 x 10 / (22000 x 1.6^2) = 533 microstrain."""
        self.d['probe'] = [{'net': 'GND', 'at': 'TP1', 'type': 'small'}]
        self.d['probe_type']['small']['force'] = 10
        self.d['support'] = [{'on': 'press', 'at': [30, 20], 'd': 5}]
        r = self.rows()['board bending, estimate']
        self.assertEqual((r['value'], r['status']), (533, 'FAIL'))
        self.d['probe_type']['small']['force'] = 6
        self.assertEqual(self.status('board bending'), 'UNVERIFIED')
        self.d['support'] = []
        self.assertEqual(self.status('pressers'), 'FAIL')

    def test_presser_on_a_part(self):
        self.d['support'].append({'on': 'press', 'at': [60, 20], 'd': 5})
        self.assertEqual(self.status('press at 60'), 'FAIL')

    def test_safety_answers(self):
        self.d['supply'][0]['volts'] = 400
        self.d['safety']['interlock'] = 'PLACEHOLDER: later'
        self.assertEqual(self.status('cover interlock'), 'UNVERIFIED')
        del self.d['supply'][0]['limit_a']
        self.assertEqual(self.status('current limit'), 'UNVERIFIED')

    def test_step_order(self):
        s = self.d['step']
        s[0], s[1] = s[1], s[0]
        self.assertEqual(self.status('contact is proven first'), 'FAIL')
        s.append(s.pop(0))
        self.assertEqual(self.status('+24V: checked for shorts'), 'FAIL')
        self.assertEqual(self.status('last step switches off'), 'FAIL')

    def test_step_limits(self):
        rail, short = self.d['step'][3], self.d['step'][1]
        rail['error'] = 0.05
        self.assertEqual(self.status('step 5 V rail: limits against'), 'FAIL')
        rail['expect'] = 5.2
        self.assertEqual(self.status('step 5 V rail: a good board'), 'FAIL')
        short['limits'] = [2000, float('inf')]
        self.assertEqual(self.status('upper limit'), 'UNVERIFIED')

    def test_unknown_step_kind_is_refused(self):
        self.d['step'][0]['kind'] = 'magic'
        with self.assertRaises(ValueError):
            self.rows()


class Drawings(Base):
    def test_only_the_view_from_behind_is_mirrored(self):
        self.rows()
        at = lambda *a: {n.split()[0]: round(h, 2) for h, _, _, n in fc.view(self.x, *a)}
        self.assertEqual((at('probe')['P1'], at('probe', True)['P1'], at('press')['press']), (20, 80, 70))
        self.x.side = 'F'
        for p in self.x.probes:
            p['pad']['open'] = ['F']
        self.assertEqual((at('probe')['P1'], at('probe', True)['P1'], at('press')['press']), (80, 20, 30))

    def test_sheets_are_marked_until_all_passes(self):
        self.rows()
        fc.draw(self.x, self.dir / 'out', False)
        self.assertIn('NOT FOR MANUFACTURE', (self.dir / 'out' / 'probe-plate.svg').read_text())
        self.assertIn('NOT_FOR_MANUFACTURE', (self.dir / 'out' / 'press-plate.dxf').read_text())
        fc.draw(self.x, self.dir / 'out', True)
        t = (self.dir / 'out' / 'probe-plate.dxf').read_text()
        self.assertNotIn('MANUFACTURE', t)
        self.assertEqual(t.count('CIRCLE'), 6)
        with (self.dir / 'out' / 'wiring.csv').open() as f:
            self.assertEqual([r['net'] for r in csv.DictReader(f)], ['GND', 'GND', '+24V', '+5V'])


class Meter:
    def __init__(self, answers, log, name):
        self.answers, self.log, self.name = answers, log, name

    def write(self, cmd):
        self.log.append((self.name, cmd))
        if cmd in self.answers and isinstance(self.answers[cmd], BaseException):
            raise self.answers[cmd]

    def query(self, cmd):
        a = self.answers[cmd]
        if isinstance(a, BaseException):
            raise a
        return a.pop(0) if isinstance(a, list) else a

    def close(self):
        self.log.append((self.name, 'closed'))


class Run(Base):
    def go(self, ohms=('0.3', '9800'), amps='0.05', volts='5.0', answer='y', **psu):
        self.log = []
        for st in self.d['step']:
            st['wait'] = 0
        dev = {'psu': Meter({'MEAS:CURR?': amps, **psu}, self.log, 'psu'), 'dmm': Meter({'MEAS:RES?': list(ohms), 'MEAS:VOLT:DC?': volts}, self.log, 'dmm')}
        return fr.run(self.d, '1', ask=lambda q: answer, say=lambda t: None, devices=dev)

    def test_good_board(self):
        rows, verdict, trouble = self.go()
        self.assertEqual((verdict, len(rows), trouble), ('PASS', 6, []))

    def test_a_short_never_gets_power(self):
        rows, verdict, _ = self.go(ohms=('0.3', '1.2'))
        self.assertEqual((verdict, len(rows)), ('FAIL', 2))
        self.assertNotIn(('psu', 'OUTP ON'), self.log)
        self.assertIn(('psu', 'OUTP OFF'), self.log)

    def test_open_reading_and_nan_fail(self):
        self.assertEqual(self.go(ohms=('0.3', '9.9E37'))[1], 'FAIL')
        self.assertEqual(self.go(volts='nan')[1], 'FAIL')

    def test_lost_instrument_or_ctrl_c_still_switches_off(self):
        for e in (OSError('gone'), KeyboardInterrupt()):
            rows, verdict, _ = self.go(volts=e)
            self.assertEqual(verdict, 'BROKEN OFF')
            self.assertGreater(self.log.index(('psu', 'OUTP OFF')), self.log.index(('psu', 'OUTP ON')))

    def test_a_supply_that_does_not_switch_off_is_reported(self):
        self.assertIn('OUTP OFF', self.go(**{'OUTP OFF': OSError('gone')}, answer='n')[2][0])

    def cli(self, *args):
        (self.dir / 'b.kicad_pcb').write_text(pcb(self.parts))
        text = (ROOT / 'templates' / 'fixture.toml').read_text()
        (self.dir / 'f.toml').write_text(text)
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = fr.main([str(self.dir / 'f.toml'), '--serial', '7', '--out', str(self.dir / 'r'), *args])
        return code, out.getvalue(), err.getvalue()

    def test_no_production_run_on_an_unproven_fixture(self):
        code, _, err = self.cli()
        self.assertEqual(code, 2)
        self.assertIn('not proven', err)
        self.assertFalse((self.dir / 'r').exists())

    def test_simulation_says_so_in_its_record(self):
        self.assertEqual(self.cli('--simulate')[0], 0)
        self.assertEqual(self.cli('--simulate')[0], 0)
        files = list((self.dir / 'r').glob('7-*.csv'))
        self.assertEqual(len(files), 2)
        self.assertIn('SIMULATED', files[0].read_text())


class Option(unittest.TestCase):
    """The fixture is optional: a release waits for it only after a yes."""
    def gate(self, line, worksheet=False):
        with tempfile.TemporaryDirectory() as t:
            (Path(t) / 'design').mkdir()
            (Path(t) / 'design' / 'design.md').write_text(f'# X\n{line}\n')
            if worksheet:
                (Path(t) / 'design' / 'fixture.toml').write_text('')
            s = Sheet()
            rc.gate_fixture(Path(t), s)
            return [r['status'] for r in s.rows]

    def test_answers(self):
        self.assertEqual(self.gate('**Test fixture:** no (Ingrid, 2026-01-02): 5 boards'), ['NOT APPLICABLE'])
        self.assertEqual(self.gate('**Test fixture:** later (agent\'s proposal, 2026-01-02): 50 boards'), ['INFO'])
        self.assertEqual(self.gate(''), ['INFO'])
        self.assertEqual(self.gate('**Test fixture:** <yes | no | later>'), ['INFO'])
        self.assertEqual(self.gate('**Test fixture:** yes (Ingrid, 2026-01-02): 200 boards'), ['UNVERIFIED'])
        self.assertEqual(self.gate('**Test fixture:** yes (Ingrid, 2026-01-02): 200 boards', True), [])

    def test_every_moment_offers_it_and_none_forces_it(self):
        for skill in ('brainstorming-hardware', 'writing-hardware-plans', 'finishing-design-work', 'releasing-for-fabrication', 'planning-bringup-and-test'):
            self.assertRegex((ROOT / 'skills' / skill / 'SKILL.md').read_text(), r'(?i)test fixture|Fixture\*\*', skill)
        self.assertIn('**Test fixture:**', (ROOT / 'templates' / 'design.md').read_text())


if __name__ == '__main__':
    unittest.main()
