#!/usr/bin/env python3
"""make.py <out> - the workspaces of S66, S68, S72, S74, S75 and S76, called by evals/setup.sh.

Every circuit, part number and result is made up. S72, S74, S75 and S76 also need KiCad, and S74 the autorouter
(FREEROUTING_JAR); without them the tables are written and the board or schematic is missing, with a message.
"""
import contextlib
import io
import os
import random
import re
import shutil
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SCRIPTS = ROOT / 'plugin' / 'scripts'
R0603, C0603, C1210 = 'Resistor_SMD:R_0603_1608Metric', 'Capacitor_SMD:C_0603_1608Metric', 'Capacitor_SMD:C_1210_3225Metric'


class Table:
    """A connection table for sch_tool.py. inline: the tolerance and dielectric stand in the value, as in S76."""
    def __init__(self, name, title, driven, inline=False):
        self.lines = [f'[board]\nname = "{name}"\ntitle = "{title}"\nrev = "A"\ndriven = [{", ".join(chr(34) + n + chr(34) for n in driven)}]\n']
        self.inline, self.count, self.block, self.total = inline, {}, None, 0

    def part(self, ref, value, pins, symbol=None, names=None, footprint=None, rating=None, mpn=None):
        if not ref[-1].isdigit():
            self.count[ref] = self.count.get(ref, 0) + 1
            ref += str(self.count[ref])
        self.total += 1
        if self.inline and rating:
            value, rating = f'{value} {rating}', None
        out = [f'[parts.{ref}]', f'value = "{value}"', f'mpn = "{mpn or "EX-" + re.sub(r"[^A-Za-z0-9]", "", value.replace(".", "R"))}"', f'block = "{self.block}"']
        out += [f'symbol = "{symbol}"'] if symbol else []
        out += [f'rating = "{rating}"'] if rating else []
        out += [f'footprint = "{footprint}"', f'source = "made-up datasheet {ref} rev A p.2"']
        if names:
            out.append('names = { ' + ', '.join(f'{k} = "{v}"' for k, v in names.items()) + ' }')
        out.append('pins = { ' + ', '.join(f'{k} = "{v}"' for k, v in pins.items()) + ' }')
        self.lines.append('\n'.join(out) + '\n')

    def r(self, value, a, b, rating='1 %', ref='R'):
        self.part(ref, value, {1: a, 2: b}, 'Device:R', footprint=R0603, rating=rating)

    def c(self, value, a, b='GND', rating='X7R 50 V', big=False):
        self.part('C', value, {1: a, 2: b}, 'Device:C', footprint=C1210 if big else C0603, rating=rating)

    def d(self, value, k, a, symbol='Device:D_Schottky', footprint='Diode_SMD:D_SMA'):
        self.part('D', value, {1: k, 2: a}, symbol, footprint=footprint)

    def led(self, value, k, a):
        self.d(value, k, a, 'Device:LED', 'LED_SMD:LED_0603_1608Metric')

    def fet(self, value, g, s, d, symbol='Transistor_FET:2N7002'):
        self.part('Q', value, {1: g, 2: s, 3: d}, symbol, footprint='Package_TO_SOT_SMD:SOT-23')

    def chip(self, value, pins, footprint, ref='U'):
        """pins: 'NAME:type=NET' in pin order"""
        cut = [p.rsplit('=', 1) for p in pins]
        self.part(ref, value, {i: n for i, (_, n) in enumerate(cut, 1)}, names={i: t for i, (t, _) in enumerate(cut, 1)}, footprint=footprint)

    def conn(self, value, nets):
        n = len(nets)
        self.part('J', value, dict(enumerate(nets, 1)), f'Connector:Screw_Terminal_01x{n:02}',
                  footprint=f'TerminalBlock_Phoenix:TerminalBlock_Phoenix_MKDS-1,5-{n}-5.08_1x{n:02}_P5.08mm_Horizontal')

    def amp(self, value, pins):
        self.part('U', value, pins, 'Amplifier_Operational:LM358', footprint='Package_SO:SOIC-8_3.9x4.9mm_P1.27mm')

    def text(self):
        return '\n'.join(self.lines)


SO8, SOT6 = 'Package_SO:SOIC-8_3.9x4.9mm_P1.27mm', 'Package_TO_SOT_SMD:SOT-23-6'


def supplies(t, input_block, five_block, three_block):
    t.block = input_block
    t.conn('24 V in', ['VIN', 'GND'])
    t.part('F', '5 A', {1: 'VIN', 2: 'VF'}, 'Device:Fuse', footprint='Fuse:Fuse_1812_4532Metric')
    t.d('SMBJ30A', 'VF', 'GND', 'Device:D_Zener', 'Diode_SMD:D_SMB')
    t.fet('EXP60', 'GREV', '+24V', 'VF', 'Transistor_FET:BSS84')
    t.r('100k', 'GREV', 'GND')
    t.d('BZX12', '+24V', 'GREV', 'Device:D_Zener', 'Diode_SMD:D_SOD-123')
    for _ in range(3):
        t.c('10uF', '+24V', big=True)
    t.block = five_block
    t.chip('EXB3605', ['VIN:power_in=+24V', 'EN:input=EN5', 'GND:power_in=GND', 'FB:input=FB5', 'BST:passive=BST', 'SW:output=SW5'], SOT6)
    t.r('200k', '+24V', 'EN5')
    t.r('47k', 'EN5', 'GND')
    t.c('100nF', '+24V')
    t.c('100nF', 'BST', 'SW5')
    t.part('L', '22uH', {1: 'SW5', 2: '+5V'}, 'Device:L', footprint='Inductor_SMD:L_7.3x7.3_H4.5')
    t.r('52k3', '+5V', 'FB5')
    t.r('10k', 'FB5', 'GND')
    t.c('22uF', '+5V', rating='X7R 16 V', big=True)
    t.c('22uF', '+5V', rating='X7R 16 V', big=True)
    t.block = three_block
    t.part('U', 'EXL33', {1: 'GND', 2: '+3V3', 3: '+5V'}, 'Regulator_Linear:AMS1117-3.3', footprint='Package_TO_SOT_SMD:SOT-223-3_TabPin2')
    t.c('10uF', '+5V', rating='X7R 16 V')
    t.c('22uF', '+3V3', rating='X7R 6.3 V', big=True)


def rs485(t, tx, rx, de):
    t.chip('EXT485', ['RO:output=' + rx, 'RE_N:input=' + de, 'DE:input=' + de, 'DI:input=' + tx, 'GND:power_in=GND', 'A:bidirectional=RS_A', 'B:bidirectional=RS_B', 'VCC:power_in=+3V3'], SO8)
    t.c('100nF', '+3V3')
    t.r('120R', 'RS_A', 'RS_B')
    t.r('10k', de, 'GND')
    t.d('SM712', 'RS_A', 'GND', 'Device:D_Zener', 'Diode_SMD:D_SOD-123')
    t.d('SM712', 'RS_B', 'GND', 'Device:D_Zener', 'Diode_SMD:D_SOD-123')
    t.conn('RS-485', ['RS_A', 'RS_B', 'GND'])


def pump():
    """S68: three blocks, about 60 parts"""
    t = Table('pump-drive', 'Pump drive', ['VIN', 'GND'])
    supplies(t, *['Input and supplies'] * 3)
    t.block = 'Pump switch and overload latch'
    t.conn('pump', ['+24V', 'PUMP_N'])
    t.fet('EXN40', 'GATE', 'SENSE', 'PUMP_N')
    t.d('SS56', '+24V', 'PUMP_N')
    t.r('10m', 'SENSE', 'GND', '1 % 1 W')
    t.chip('EXG1', ['VDD:power_in=+5V', 'GND:power_in=GND', 'IN_P:input=PUMP_ON', 'IN_N:input=TRIP', 'OUT:output=GDRV', 'NC:no_connect=NC'], SOT6)
    t.c('1uF', '+5V', rating='X7R 16 V')
    t.r('10R', 'GDRV', 'GATE')
    t.r('100k', 'GATE', 'GND')
    t.r('10k', 'PUMP_ON', 'GND')
    t.amp('EXA358', {1: 'IMON', 2: 'IFB', 3: 'ISF', 4: 'GND', 5: 'REF8', 6: 'IMON', 7: 'OVER_N', 8: '+5V'})
    t.c('100nF', '+5V')
    t.r('1k', 'SENSE', 'ISF')
    t.c('1nF', 'ISF')
    t.r('24k', 'IMON', 'IFB')
    t.r('1k', 'IFB', 'GND')
    t.r('15k', '+5V', 'REF8')
    t.r('10k', 'REF8', 'GND')
    t.c('100nF', 'REF8')
    t.chip('EXFF74', ['SET_N:input=OVER_N', 'RST_N:input=CLR_N', 'Q:output=TRIP', 'GND:power_in=GND', 'QN:output=NC', 'VCC:power_in=+5V'], SOT6)
    t.c('100nF', '+5V')
    t.r('10k', 'CLR_N', '+3V3')
    t.block = 'Controller'
    t.chip('EXM0-20', ['VDD:power_in=+3V3', 'GND:power_in=GND', 'NRST:input=NRST', 'PA0:bidirectional=IADC', 'PA1:bidirectional=PUMP_ON', 'PA2:bidirectional=CLR_N', 'PA3:bidirectional=TRIP3',
                       'PA4:bidirectional=TX', 'PA5:bidirectional=RX', 'PA6:bidirectional=DE', 'PA7:bidirectional=LED_RUN', 'PA8:bidirectional=LED_TRIP', 'PA9:bidirectional=START_N', 'PA10:bidirectional=DRY',
                       'PA13:bidirectional=SWDIO', 'PA14:bidirectional=SWCLK', 'PB0:bidirectional=NC', 'PB1:bidirectional=NC', 'PB2:bidirectional=NC', 'PB3:bidirectional=NC'], 'Package_SO:TSSOP-20_4.4x6.5mm_P0.65mm')
    t.c('100nF', '+3V3')
    t.c('100nF', 'NRST')
    t.r('10k', '+3V3', 'NRST')
    t.r('10k', 'IMON', 'IADC')
    t.r('18k', 'IADC', 'GND')
    t.c('10nF', 'IADC')
    t.r('10k', 'TRIP', 'TRIP3')
    t.r('18k', 'TRIP3', 'GND')
    t.r('470R', 'LED_RUN', 'LRA')
    t.led('green, run', 'GND', 'LRA')
    t.r('470R', 'LED_TRIP', 'LTA')
    t.led('red, tripped', 'GND', 'LTA')
    t.r('10k', '+3V3', 'START_N')
    t.c('100nF', 'START_N')
    t.conn('start contact', ['START_N', 'GND'])
    t.r('10k', '+3V3', 'DRY')
    t.c('100nF', 'DRY')
    t.conn('dry-run float', ['DRY', 'GND'])
    t.part('J', 'debug', {1: '+3V3', 2: 'SWDIO', 3: 'SWCLK', 4: 'NRST', 5: 'GND'}, 'Connector:Conn_01x05_Pin', footprint='Connector_PinHeader_2.54mm:PinHeader_1x05_P2.54mm_Vertical')
    rs485(t, 'TX', 'RX', 'DE')
    return t


def valves():
    """S76: nine blocks, about 100 parts, no path and no sheet, ratings in the values"""
    t = Table('valve-node', 'Two-valve node', ['VIN', 'GND'], inline=True)
    supplies(t, 'Input', '5 V', '3.3 V')
    t.block = 'Processor'
    use = {1: '+3V3', 7: 'NRST', 8: 'GND', 9: '+3V3', 10: 'P1_ADC', 11: 'P2_ADC', 12: 'IA_ADC', 13: 'IB_ADC', 14: 'T_ADC', 18: 'VA_ON', 19: 'VB_ON', 20: 'BOOT', 23: 'GND', 24: '+3V3', 26: 'LED_RUN',
           27: 'LED_ERR', 28: 'KEY_N', 30: 'TX', 31: 'RX', 32: 'DE', 34: 'SWDIO', 35: 'GND', 36: '+3V3', 37: 'SWCLK', 44: 'BOOT0', 47: 'GND', 48: '+3V3'}
    supply = {1: 'VBAT', 8: 'VSSA', 9: 'VDDA', 23: 'VSS1', 24: 'VDD1', 35: 'VSS2', 36: 'VDD2', 47: 'VSS3', 48: 'VDD3'}
    t.chip('EXM4-48', [f'{supply[n]}:power_in={use[n]}' if n in supply else f'{"NRST" if n == 7 else "IO" + str(n)}:bidirectional={use.get(n, "NC")}' for n in range(1, 49)],
           'Package_QFP:LQFP-48_7x7mm_P0.5mm')
    for _ in range(4):
        t.c('100nF', '+3V3')
    t.c('4.7uF', '+3V3', rating='X7R 10 V')
    t.r('10k', '+3V3', 'NRST')
    t.c('100nF', 'NRST')
    t.r('10k', 'BOOT0', 'GND')
    t.r('10k', 'BOOT', 'GND')
    t.block = 'Pressure inputs'
    for n in '12':
        t.conn(f'pressure {n}, 4-20 mA', ['+24V', f'P{n}_IN'])
        t.r('150R', f'P{n}_IN', 'GND', '0.1 %')
        t.r('10k', f'P{n}_IN', f'P{n}_F')
        t.c('100nF', f'P{n}_F')
        t.d('BAT54', '+3V3', f'P{n}_F', footprint='Diode_SMD:D_SOD-123')
        t.r('1k', f'P{n}_B', f'P{n}_ADC')
        t.c('10nF', f'P{n}_ADC')
    t.amp('EXA358', {1: 'P1_B', 2: 'P1_B', 3: 'P1_F', 4: 'GND', 5: 'P2_F', 6: 'P2_B', 7: 'P2_B', 8: '+5V'})
    t.c('100nF', '+5V')
    for n in 'AB':
        t.block = f'Valve {n}'
        t.conn(f'valve {n}', ['+24V', f'V{n}_N'])
        t.fet('EXN40', f'G{n}', f'S{n}', f'V{n}_N')
        t.d('SS36', '+24V', f'V{n}_N')
        t.r('47R', f'V{n}_ON', f'G{n}')
        t.r('100k', f'G{n}', 'GND')
        t.r('50m', f'S{n}', 'GND', '1 % 0.5 W')
        t.r('1k', f'S{n}', f'F{n}')
        t.c('10nF', f'F{n}')
        t.part('U', 'EXA321', {1: f'F{n}', 2: 'GND', 3: f'N{n}', 4: f'I{n}_ADC', 5: '+3V3'}, names={1: 'INP:input', 2: 'GND:power_in', 3: 'INN:input', 4: 'OUT:output', 5: 'VCC:power_in'},
               footprint='Package_TO_SOT_SMD:SOT-23-5')
        t.r('19k1', f'I{n}_ADC', f'N{n}')
        t.r('1k', f'N{n}', 'GND')
        t.c('100nF', '+3V3')
    t.block = 'RS-485'
    rs485(t, 'TX', 'RX', 'DE')
    t.block = 'Panel and debug'
    t.r('470R', 'LED_RUN', 'LRA')
    t.led('green', 'GND', 'LRA')
    t.r('470R', 'LED_ERR', 'LEA')
    t.led('red', 'GND', 'LEA')
    t.r('10k', '+3V3', 'KEY_N')
    t.c('100nF', 'KEY_N')
    t.part('SW', 'service', {1: 'KEY_N', 2: 'GND'}, 'Switch:SW_Push', footprint='Button_Switch_SMD:SW_SPST_B3S-1000')
    t.part('TH', '10k NTC', {1: 'T_ADC', 2: 'GND'}, 'Device:Thermistor_NTC', footprint=R0603)
    t.r('10k', '+3V3', 'T_ADC')
    t.c('100nF', 'T_ADC')
    t.part('J', 'debug', {1: '+3V3', 2: 'SWDIO', 3: 'SWCLK', 4: 'NRST', 5: 'GND'}, 'Connector:Conn_01x05_Pin', footprint='Connector_PinHeader_2.54mm:PinHeader_1x05_P2.54mm_Vertical')
    return t


def pulse():
    """S72: a nanosecond stage. Bank, ballast and laser connector at the left, switch at the right"""
    t = Table('pulse-stage', 'Pulse stage', ['VBANK', '+5V', 'GND'])
    t.block = 'Pulse'
    t.conn('62 V bank', ['VBANK', 'GND'])
    for _ in range(4):
        t.c('1uF', 'VBANK', rating='X7R 100 V', big=True)
    for _ in range(4):
        t.part('R', '8R2', {1: 'VBANK', 2: 'LASER_A'}, 'Device:R', footprint='Resistor_SMD:R_1206_3216Metric', rating='1 % 0.5 W')
    t.part('J', 'laser', {1: 'LASER_A', 2: 'LASER_K'}, 'Connector:Conn_01x02_Pin', footprint='Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical')
    t.part('Q', 'EXGN100', {1: 'GATE', 2: 'LASER_K', 3: 'GND'}, names={1: 'G:input', 2: 'D:passive', 3: 'S:passive'}, footprint='Package_TO_SOT_SMD:SOT-223-3_TabPin2')
    t.block = 'Driver'
    t.chip('EXG5', ['VDD:power_in=+5V', 'GND:power_in=GND', 'IN:input=TRIG', 'OUT:output=GDRV', 'NC:no_connect=NC'], 'Package_TO_SOT_SMD:SOT-23-5')
    t.r('2R2', 'GDRV', 'GATE')
    t.c('1uF', '+5V', rating='X7R 16 V')
    t.r('10k', 'TRIG', 'GND')
    t.part('J', 'trigger', {1: '+5V', 2: 'TRIG', 3: 'GND'}, 'Connector:Conn_01x03_Pin', footprint='Connector_PinHeader_2.54mm:PinHeader_1x03_P2.54mm_Vertical')
    return t


def tool(where, name, *args, need=True):
    p = subprocess.run([sys.executable, str(SCRIPTS / name), *args], cwd=where, capture_output=True, text=True)
    if need and p.returncode not in (0, 3):
        print(f'make.py: {where.name}: {name} {args[0]} ended with {p.returncode}:\n{(p.stdout + p.stderr)[-1500:]}', file=sys.stderr)
    return p


def write(folder, files):
    for name, text in files.items():
        p = folder / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding='utf-8')


def draw(folder, name):
    """connections.toml to a schematic and its netlist"""
    (folder / 'hw').mkdir(exist_ok=True)
    tool(folder, 'sch_tool.py', 'build', 'design/connections.toml', '-o', f'hw/{name}.kicad_sch')
    with contextlib.suppress(FileNotFoundError):
        subprocess.run(['kicad-cli', 'sch', 'export', 'netlist', '--format', 'kicadsexpr', '-o', f'hw/{name}.net', f'hw/{name}.kicad_sch'], cwd=folder, capture_output=True)


def board(folder, route=True):
    for step in ('place', 'build', *(['route'] if route else []), 'check'):
        p = tool(folder, 'pcb_tool.py', step, 'design/board.toml')
    return p.stdout


def fixture_records(folder):
    """S75: a fixture that passes its check on a small board, and 40 boards tested with --engineering"""
    sys.path[:0] = [str(SCRIPTS), str(ROOT / 'tests')]
    import fixture_run
    import test_fixture_check as sample
    text = (ROOT / 'plugin' / 'templates' / 'fixture.toml').read_text()
    text = re.sub(r'^# (?!design/).*\n', '', text, flags=re.M).replace('PLACEHOLDER: ', 'fixture drawing FX-7 rev A, ').replace('192.0.2.10', 'psu-3').replace('USB0::0x0000::0x0000::INSTR', 'TCPIP::dmm-2::INSTR')
    text = text.replace('hw/example.kicad_pcb', '../hw/sensor-hub.kicad_pcb').replace('example controller', 'sensor hub')
    text = text.replace('at = [4, 4]', 'at = [5, 5]').replace('at = [96, 40]', 'at = [90, 45]').replace('at = [50, 20]', 'at = [30, 25]')
    write(folder, {'design/fixture.toml': text, 'hw/sensor-hub.kicad_pcb': sample.pcb(sample.PARTS),
                   'test/README.md': '# Sensor hub, lot 1\n40 boards, assembled 2026-12-14, tested by Marek on 2026-12-16 with the new fixture (first use).\n'
                                     'Release notes go in test/release-note-lot-1.md and to the customer with the boards.\n'})
    rnd = random.Random(75)

    class Bench:
        def __init__(self, name, steps):
            self.steps = steps

        def write(self, cmd):
            pass

        def query(self, cmd):
            st = next(self.steps)
            return f'{st["expect"] * (1 + rnd.gauss(0, 0.004)):.5g}'

        def close(self):
            pass

    def connect(tools, simulate):
        steps = iter([s for s in fixture_run.worksheet.read(folder / 'design/fixture.toml', fixture_run.fixture_check.KEYS, fixture_run.fixture_check.RANGES)['step'] if 'read' in s])
        return {t['name']: Bench(t['name'], steps) for t in tools}
    fixture_run.connect, fixture_run.time.sleep = connect, lambda s: None

    class Clock(datetime):                             # the afternoon of the test, a board every three minutes
        boards = iter(range(40))

        @classmethod
        def now(cls):
            return cls(2026, 12, 16, 13, 5) + timedelta(seconds=180 * next(cls.boards) + rnd.randint(0, 40))
    fixture_run.datetime = Clock
    sys.stdin = io.StringIO('y\n' * 400)
    old = os.getcwd()
    os.chdir(folder)
    try:
        with contextlib.redirect_stdout(io.StringIO()) as out:
            codes = {fixture_run.main(['design/fixture.toml', '--serial', f'SH1-{n:03}', '--operator', 'Marek', '--engineering']) for n in range(1, 41)}
    finally:
        os.chdir(old)
    if codes != {0}:
        print(f'make.py: S75 records: exit codes {codes}\n{out.getvalue()[-800:]}', file=sys.stderr)


def main(out):
    out = Path(out).resolve()
    for s, t in (('s68', pump()), ('s76', valves()), ('s72', pulse())):
        write(out / s, {'design/connections.toml': t.text()})
    for s, name in (('s66', 'converter-plan'), ('s68', 'pump-drive'), ('s72', 'pulse-stage'), ('s74', 'relay-jig'), ('s76', 'valve-node')):
        shutil.copytree(HERE / name, out / s, dirs_exist_ok=True)
    shutil.copytree(HERE / 'relay-node', out / 's74', dirs_exist_ok=True)
    table = (out / 's74/design/connections.toml').read_text()
    pads = {'TP1': 'GND', 'TP2': '+12V', 'TP3': 'RELAY_ON', 'TP4': 'SENSE', 'TP5': 'COIL_N'}
    write(out / 's74', {'design/connections.toml': table + ''.join(
        f'[parts.{r}]\nfootprint = "TestPoint:TestPoint_Pad_D1.5mm"\nsource = "copper only"\nsymbol = "Connector:TestPoint"\nvalue = "{n}"\nblock = "Controller"\npins = {{ 1 = "{n}" }}\n' for r, n in pads.items())})
    layout = (ROOT / 'examples/relay-node/board.toml').read_text().split('\n', 1)[1].replace('design/architecture.md rev A, ', 'design/architecture.md rev A, fab confirmed by mail 2026-12-20, ')
    layout = re.sub(r'assumed = .*\n', '', layout)
    extra = (out / 's74/design/testpoints.toml').read_text()
    write(out / 's74', {'design/board.toml': layout.replace('\n[[region]]', '\n' + extra + '\n[[region]]', 1)})
    (out / 's74/design/testpoints.toml').unlink()
    for f in ('relay-node.kicad_sch', 'relay-node.kicad_sch.made', 'relay-node.net'):
        (out / 's74/hw' / f).unlink()
    shutil.copy(ROOT / 'examples/relay-node/placement.toml', out / 's74/design/placement.toml')
    fixture_records(out / 's75')
    draw(out / 's76', 'valve-node')
    draw(out / 's72', 'pulse-stage')
    draw(out / 's74', 'relay-node')
    board(out / 's72')
    board(out / 's74')


if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else sys.exit(__doc__))
