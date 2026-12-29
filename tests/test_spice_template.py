"""Run: python3 -m unittest discover -s tests   (from the repository root)
The switch model template against charges worked out by hand from its own formulas."""
import math, re, shutil, subprocess, unittest
from pathlib import Path

CIR = Path(__file__).resolve().parents[1] / 'plugin' / 'templates' / 'spice' / 'switch-model.cir'


@unittest.skipUnless(shutil.which('ngspice'), 'ngspice not installed')
class SwitchModel(unittest.TestCase):
    def test_bench_agrees_with_the_formulas(self):
        out = subprocess.run(['ngspice', '-b', str(CIR)], capture_output=True, text=True, timeout=60).stdout
        got = {k: float(v) for k, v in re.findall(r'^(\S+) = (\S+)$', out, re.M)}
        q = lambda v, c0, ch, v0: ch * v + (c0 - ch) * v0 * math.log(1 + max(v, -0.8 * v0) / v0)  # noqa: E731
        gd, ds = (0.130, 0.008, 4), (0.750, 0.190, 12)                       # nF, nF, V
        self.assertAlmostEqual(got['qoss_c*1e9'], q(50, *ds) + q(50, *gd), delta=0.3)
        self.assertAlmostEqual(got['qg_nc'], 5 * 0.850 + q(50, *gd) - q(-4.9, *gd), delta=0.1)
        # plateau: 15 A / 45 A/V above 1.6 V = 1.93 V
        self.assertAlmostEqual(got['qgd_nc'], q(45 - 1.93, *gd) - q(5 - 1.93, *gd), delta=0.05)
        # 165 S x 3.4 / (3.4 + 0.7) at 5 V, 0.1 V across it, bent by tanh towards 153 A
        self.assertEqual(len(re.findall(r'^i_low', out, re.M)), 5)
        self.assertAlmostEqual(got['0.1/i_low'], 1 / (165 * 3.4 / 4.1), delta=0.0001)


if __name__ == '__main__':
    unittest.main()
