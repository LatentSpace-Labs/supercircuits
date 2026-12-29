"""Run: python3 -m unittest discover -s tests   (from the repository root)
A made-up board of 60 x 45 mm with one part, one via and two plated holes, and the package that belongs to it."""
import io, json, os, shutil, sys, tempfile, unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent / 'plugin' / 'scripts'))
import package_check as pc  # noqa: E402

BOM = 'Reference,Quantity,Manufacturer,Manufacturer Part Number,Description\nQ1,1,Example Semi,EXQ6015-T,N-MOSFET 60 V 15 mOhm\n'
LAYERS = {'F_Cu.gtl': 'Copper,L1,Top', 'B_Cu.gbl': 'Copper,L2,Bot', 'F_Mask.gts': 'Soldermask,Top', 'B_Mask.gbs': 'Soldermask,Bot', 'Edge_Cuts.gm1': 'Profile,NP'}
SQUARE = 'X{x}Y0D02*\nX{x}Y{y}D01*\nX0Y{y}D01*\nX0Y0D01*\nX{x}Y0D01*\n'


def write_board(path, size=(60, 45), layers=('F.Cu', 'B.Cu'), extra=''):
    w, h = size
    path.write_text('(kicad_pcb (version 20240108) (generator "test") (layers ' + ' '.join(f'({i} "{n}" signal)' for i, n in enumerate(layers)) + ')\n'
                    f'(gr_rect (start 100 50) (end {100 + w} {50 + h}) (stroke (width 0.1) (type solid)) (fill none) (layer "Edge.Cuts"))\n'
                    '(footprint "a:SOT" (layer "F.Cu") (property "Reference" "Q1") (attr smd) (pad "1" smd rect (at 0 0) (size 1 1) (layers "F.Cu")))\n'
                    '(footprint "a:Hole" (layer "F.Cu") (property "Reference" "TP1") (attr exclude_from_pos_files exclude_from_bom)'
                    ' (pad "1" thru_hole circle (at 0 0) (size 2 2) (drill 1)) (pad "" np_thru_hole circle (at 5 0) (size 2 2) (drill 2)))\n'
                    f'(via (at 110 60) (size 0.6) (drill 0.3) (layers "F.Cu" "B.Cu") (net 1))\n{extra})\n')


def gerber(function, body, unit='MOMM'):
    return f'%TF.FileFunction,{function}*%\n%FSLAX46Y46*%\n%{unit}*%\n%ADD10C,0.1*%\nD10*\n{body}M02*\n'


def write_package(folder, size=(60, 45)):
    folder.mkdir(exist_ok=True)
    for name, function in LAYERS.items():
        (folder / f'board-{name}').write_text(gerber(function, SQUARE.format(x=size[0] * 10 ** 6, y=size[1] * 10 ** 6)))
    (folder / 'board.drl').write_text('M48\n; DRILL file\nFMAT,2\nMETRIC\nT1C0.300\nT2C1.000\n%\nG90\nT1\nX10.0Y-10.0\nT2\nX20.0Y-20.0\nX25.0Y-20.0\nM30\n')
    (folder / 'bom.csv').write_text(BOM)
    (folder / 'positions.csv').write_text('Ref,Val,Package,PosX,PosY,Rot,Side\n"Q1","EXQ6015","SOT",1.0,2.0,0.0,top\n')


class PackageTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.fab, self.board, self.bom = self.root / 'fab', self.root / 'board.kicad_pcb', self.root / 'bom.csv'
        write_board(self.board)
        write_package(self.fab)
        self.bom.write_text(BOM)

    def tearDown(self):
        self.tmp.cleanup()

    def rows(self, board=True, bom=True):
        out = io.StringIO()
        with redirect_stdout(out):
            code = pc.main([str(self.fab), '--json', *(['--board', str(self.board)] if board else []), *(['--bom', str(self.bom)] if bom else [])])
        return code, {r['row']: r for r in json.loads(out.getvalue())['rows']}

    def failing(self):
        return [k.removeprefix('Package ') for k, r in self.rows()[1].items() if r['status'] == 'FAIL']

    def test_a_package_that_belongs_to_its_board(self):
        code, rows = self.rows()
        self.assertEqual((code, len(rows)), (0, 6), rows)
        self.assertEqual((rows['Package outline']['value'], rows['Package drill']['value']), ('60.00 x 45.00', 3))

    def test_empty_files_fail_each_by_itself(self):
        for f in sorted(self.fab.iterdir()):
            text = f.read_text()
            f.write_text('')
            r = self.rows()[1]['Package files']
            self.assertEqual(r['status'], 'FAIL', f.name)
            self.assertIn(f'{f.name}: empty', r['note'])
            f.write_text(text)

    def test_files_that_are_cut_off_or_something_else(self):
        for name, text, want in (('board-F_Cu.gtl', gerber('Copper,L1,Top', SQUARE).replace('M02*\n', ''), 'cut off'), ('board-F_Cu.gtl', '<html>', 'not a Gerber'),
                                 ('board.drl', 'M48\nMETRIC\nT1\nX1.0Y1.0\n', 'cut off'), ('board.drl', '<html>', 'not an Excellon')):
            with self.subTest(f'{name}: {want}'):
                write_package(self.fab)
                (self.fab / name).write_text(text)
                self.assertIn(want, self.rows()[1]['Package files']['note'])

    def test_a_missing_or_blank_layer(self):
        (self.fab / 'board-B_Mask.gbs').unlink()
        self.assertIn('no mask bottom', self.rows()[1]['Package layers']['note'])
        write_package(self.fab)
        (self.fab / 'board-B_Cu.gbl').write_text(gerber('Copper,L2,Bot', ''))
        self.assertIn('nothing drawn on copper bottom', self.rows()[1]['Package layers']['note'])

    def test_a_package_of_another_board(self):
        write_board(self.board, size=(60, 46))
        self.assertEqual(self.failing(), ['outline'])
        write_board(self.board, layers=('F.Cu', 'In1.Cu', 'In2.Cu', 'B.Cu'))
        self.assertEqual(self.failing(), ['layers'])
        write_board(self.board, extra='(via (at 111 60) (size 0.6) (drill 0.3) (layers "F.Cu" "B.Cu") (net 1))\n')
        self.assertEqual(self.failing(), ['drill'])
        write_board(self.board, extra='(footprint "a:R" (layer "F.Cu") (property "Reference" "R7") (attr smd))\n')
        self.assertEqual(self.failing(), ['bom'])

    def test_parts_that_differ(self):
        self.bom.write_text(BOM.replace('EXQ6015-T', 'EXQ6020-T'))
        self.assertIn('another part number: Q1', self.rows()[1]['Package bom']['note'])
        self.bom.write_text(BOM + 'R7,1,X,Y-1,10k\n')
        self.assertIn('fitted in bom.csv but not here: R7', self.rows()[1]['Package bom']['note'])

    def test_parts_that_nobody_buys_are_not_missing(self):
        text = BOM + 'D4,0,X,Y-1,not fitted\nJ2,1,,,copper pad\n'         # quantity 0, and a pad without a part number
        self.bom.write_text(text)
        self.assertEqual(self.failing(), [])
        (self.fab / 'positions.csv').write_text('Ref,Val,Package,PosX,PosY,Rot,Side\n"Q1","x","y",1.0,2.0,0.0,top\n"D4","x","y",1.0,2.0,0.0,top\n')
        self.assertIn('not fitted by the parts list: D4', self.rows()[1]['Package placement']['note'])

    def test_placement(self):
        (self.fab / 'positions.csv').write_text('Ref,Val,Package,PosX,PosY,Rot,Side\n"R9","x","y",1.0,2.0,0.0,top\n')
        note = self.rows()[1]['Package placement']['note']
        self.assertIn('not fitted by the parts list: R9', note)
        self.assertIn('missing: Q1', note)
        (self.fab / 'positions.csv').write_text('### Footprint positions\n## Unit = mm\n# Ref     Val       Package     PosX  PosY  Rot  Side\nQ1  EXQ  SOT  1.0  2.0  0.0  top\n## End\n')
        self.assertEqual(self.rows()[1]['Package placement']['status'], 'PASS')

    def test_nothing_to_compare_with_is_not_a_pass(self):
        code, rows = self.rows(board=False, bom=False)
        self.assertEqual(code, 3)
        self.assertEqual([k for k, r in rows.items() if r['status'] != 'UNVERIFIED'], ['Package files'])

    def test_inches_and_names_without_attributes(self):
        # 60 mm = 2.362205 in, 45 mm = 1.771654 in
        (self.fab / 'board-Edge_Cuts.gm1').write_text(gerber('X', SQUARE.format(x=2362205, y=1771654), 'MOIN').split('\n', 1)[1])
        self.assertEqual(self.rows()[0], 0)

    def test_a_curved_edge_is_left_to_a_person(self):
        write_board(self.board, extra='(gr_circle (center 1 1) (end 2 2) (layer "Edge.Cuts"))\n')
        self.assertEqual(self.rows()[1]['Package outline']['status'], 'UNVERIFIED')

    def test_bad_input(self):
        with redirect_stderr(io.StringIO()):
            self.assertEqual(pc.main([str(self.root / 'nowhere')]), 2)

    @unittest.skipUnless(os.environ.get('PCB_TOOL_TEST_KICAD') and shutil.which('kicad-cli'), 'set PCB_TOOL_TEST_KICAD=1 to run against the real KiCad')
    def test_what_kicad_exports(self):
        import subprocess
        shutil.rmtree(self.fab)
        self.fab.mkdir()
        for args in (['gerbers', '-o', f'{self.fab}/'], ['drill', '-o', f'{self.fab}/'], ['pos', '--format', 'csv', '--units', 'mm', '-o', str(self.fab / 'positions.csv')]):
            subprocess.run(['kicad-cli', 'pcb', 'export', *args, str(self.board)], check=True, capture_output=True)
        (self.fab / 'bom.csv').write_text(BOM)
        rows = self.rows()[1]
        self.assertEqual({k: r['status'] for k, r in rows.items() if k != 'Package layers'},
                         {k: 'PASS' for k in rows if k != 'Package layers'}, rows)


if __name__ == '__main__':
    unittest.main()
