"""Run: python3 -m unittest discover -s tests   (from the repository root)
Expected values are hand calculations written next to each assertion."""
import math, sys, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'plugin' / 'scripts'))
import hwcalc as hc  # noqa: E402


class HwcalcTest(unittest.TestCase):
    def test_si_prefixes(self):
        for text, v in [('4.7u', 4.7e-6), ('4u7', 4.7e-6), ('2n2', 2.2e-9), ('1M5', 1.5e6), ('0R1', 0.1),
                        ('10k', 1e4), ('330p', 330e-12), ('10m', 0.01), ('4.7uF', 4.7e-6), ('1e-6', 1e-6), ('-5', -5)]:
            self.assertAlmostEqual(hc.si(text), v, delta=abs(v) * 1e-12, msg=text)
        for bad in ('', 'abc', '1.2.3', '4.7u7'):
            with self.assertRaises(ValueError, msg=bad):
                hc.si(bad)

    def test_parallel(self):
        self.assertAlmostEqual(hc.parallel(0.1, 0.1, 0.1, 0.1), 0.025)      # 0.1 / 4
        self.assertAlmostEqual(hc.parallel(10e3, 15e3), 6e3)                # 150M / 25k

    def test_divider_worst_case(self):
        d = hc.divider(100e3, 10e3, vin=24, tol=0.01)
        self.assertAlmostEqual(d['vout'], 24 / 11)                           # 2.1818
        self.assertAlmostEqual(d['vout_min'], 24 * 9.9e3 / (101e3 + 9.9e3))  # 2.1425
        self.assertAlmostEqual(d['vout_max'], 24 * 10.1e3 / (99e3 + 10.1e3))  # 2.2218
        f = hc.divider(100e3, 10e3, vref=0.8, tol=0.01, vref_tol=0.01)
        self.assertAlmostEqual(f['vset'], 8.8)                               # 0.8 x 11
        self.assertAlmostEqual(f['vset_max'], 0.808 * (1 + 101 / 9.9))       # 9.0505
        with self.assertRaises(ValueError):
            hc.divider(1, 1)

    def test_lc_and_rc(self):
        r = hc.lc(1e-6, 1e-6)
        self.assertAlmostEqual(r['f_res'], 1 / (2 * math.pi * 1e-6))          # 159.15 kHz
        self.assertAlmostEqual(r['z0'], 1.0)
        self.assertAlmostEqual(hc.rc(10e3, 10e-9)['f_c'], 1591.549, places=2)

    def test_ringing_halving_gives_cadd_over_3(self):
        r = hc.ringing(100e6, 50e6, 300e-12, v=24, fsw=500e3)
        self.assertAlmostEqual(r['c_par'], 100e-12)                          # 300p / (4 - 1)
        self.assertAlmostEqual(r['l_par'], 1 / ((2 * math.pi * 100e6) ** 2 * 100e-12))  # 25.33 nH
        self.assertAlmostEqual(r['z0'], math.sqrt(r['l_par'] / 100e-12))     # 15.9 ohm
        self.assertAlmostEqual(r['snub_loss_at_c_min'], 300e-12 * 576 * 500e3)  # 86.4 mW
        with self.assertRaises(ValueError):
            hc.ringing(50e6, 60e6, 1e-9)

    def test_tj(self):
        r = hc.tj(0.255, 160, 60, tj_max=125, fraction=0.92)
        self.assertAlmostEqual(r['tj'], 100.8)                               # 60 + 40.8
        self.assertAlmostEqual(r['limit'], 115.0)
        self.assertTrue(r['pass'])
        self.assertAlmostEqual(r['rth_max_for_limit'], 55 / 0.255)           # 215.7 C/W

    def test_overshoot_relations(self):
        self.assertAlmostEqual(hc.overshoot(zeta=0.5)['overshoot'], 0.16303, places=4)   # exp(-pi/sqrt3)
        self.assertAlmostEqual(hc.overshoot(os=0.16303)['zeta'], 0.5, places=4)
        self.assertAlmostEqual(hc.overshoot(zeta=0.5)['phase_margin_deg'], 51.83, places=1)
        self.assertAlmostEqual(hc.overshoot(pm=51.83)['zeta'], 0.5, places=3)
        self.assertEqual(hc.overshoot(zeta=1.2)['overshoot'], 0.0)

    def test_ipc2221_external_3a_10c(self):
        r = hc.ipc2221(3, 10, 1)
        area = (3 / (0.048 * 10 ** 0.44)) ** (1 / 0.725)                     # 74.2 mil^2
        self.assertAlmostEqual(r['area_mil2'], area)
        self.assertAlmostEqual(r['width_mil'], area / 1.378)                 # 53.8 mil
        self.assertGreater(hc.ipc2221(3, 10, 1, internal=True)['width_mil'], r['width_mil'] * 2.5)

    def test_cli(self):
        self.assertEqual(hc.main(['parallel', '0R1', '0R1']), 0)
        self.assertEqual(hc.main(['units', 'zz']), 2)


if __name__ == '__main__':
    unittest.main()
