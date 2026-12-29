"""Run: python3 -m unittest discover -s tests   (from the repository root)"""
import importlib.util, math, sys, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'plugin' / 'scripts'))
import pcb_copper as pc

NUMPY = importlib.util.find_spec('numpy')


def rect(x0, y0, x1, y1):
    return [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]


def pad(ref, n, net, x, y, w=1.0, h=1.0, layer='F.Cu'):
    b = (x - w / 2, y - h / 2, x + w / 2, y + h / 2)
    return {'ref': ref, 'n': n, 'net': net, 'at': [x, y], 'box': list(b), 'drill': 0, 'shapes': {layer: [[rect(*b)]]}}


def zone(net, *rings, layer='F.Cu', name='z'):
    return {'net': net, 'name': name, 'layer': layer, 'polygons': [list(rings)]}


def copper(pads=(), zones=(), tracks=(), vias=(), layers=('F.Cu', 'B.Cu')):
    return {'layers': list(layers), 'pads': list(pads), 'zones': list(zones), 'tracks': list(tracks), 'vias': list(vias)}


def via(net, x, y):
    return {'net': net, 'at': [x, y], 'dia': 0.6, 'drill': 0.3, 'layers': ['F.Cu', 'B.Cu']}


class Paint(unittest.TestCase):
    def test_polygon_with_a_hole(self):
        g = pc.Grid((0, 0, 10, 10), 1)
        rows = g.empty()
        g.paint(rows, [rect(.5, .5, 8.5, 8.5), rect(2.5, 2.5, 5.5, 5.5)])
        self.assertEqual(sum(r.bit_count() for r in rows), 64 - 9)
        self.assertEqual([rows[4] >> i & 1 for i in range(11)], [0, 1, 1, 0, 0, 0, 1, 1, 1, 0, 0])


class Links(unittest.TestCase):
    Z = {'net': 'V', 'name': 'z'}

    def test_every_pad_is_joined_once_and_inside_the_copper(self):
        # an L: the straight line from the first pad to the last leaves the copper
        shape = [[0, 0], [20, 0], [20, 4], [4, 4], [4, 20], [0, 20]]
        c = copper([pad('A', '1', 'V', 18, 2), pad('B', '1', 'V', 9, 2), pad('C', '1', 'V', 2, 18), pad('D', '1', 'X', 14, 10)], [zone('V', shape)])
        got = pc.links(c, self.Z, 'F.Cu', 0.5)
        u = pc.joined({**c, 'tracks': got}, 'V', False)
        self.assertEqual(len({u.root(('p', k)) for k in range(3)}), 1)
        for t in got:
            for k in range(41):
                x, y = (a + (b - a) * k / 40 for a, b in zip(t['a'], t['b']))
                self.assertTrue(.25 <= x and .25 <= y and (y <= 3.8 or x <= 3.8), (x, y))
        self.assertEqual(pc.links({**c, 'tracks': got}, self.Z, 'F.Cu', 0.5), [])       # a second run adds nothing

    def test_a_slot_is_not_crossed(self):
        c = copper([pad('A', '1', 'V', 2, 2), pad('B', '1', 'V', 8, 2)], [zone('V', rect(0, 0, 4.9, 4)), zone('V', rect(5.1, 0, 10, 4))])
        self.assertEqual(pc.links(c, self.Z, 'F.Cu', 0.3), [])

    def test_a_track_too_wide_for_the_neck_is_not_drawn(self):
        shape = [[0, 0], [4, 0], [4, 1.8], [6, 1.8], [6, 0], [10, 0], [10, 4], [6, 4], [6, 2.2], [4, 2.2], [4, 4], [0, 4]]
        c = copper([pad('A', '1', 'V', 2, 2), pad('B', '1', 'V', 8, 2)], [zone('V', shape)])
        self.assertEqual(pc.links(c, self.Z, 'F.Cu', 0.8), [])
        self.assertEqual(len(pc.links(c, self.Z, 'F.Cu', 0.2)), 1)

    def test_vias_count_as_joined_when_the_net_has_an_inner_plane(self):
        c = copper([pad('A', '1', 'V', 2, 2)], [zone('V', rect(0, 0, 10, 4))], vias=[via('V', 4, 2), via('V', 8, 2)])
        self.assertEqual(len(pc.links(c, self.Z, 'F.Cu', 0.3, plane=True)), 1)
        self.assertEqual(len(pc.links(c, self.Z, 'F.Cu', 0.3)), 2)


@unittest.skipUnless(NUMPY, 'needs numpy')
class Solver(unittest.TestCase):
    def test_flat_square_loop_against_the_wire_formula(self):
        n, pts = 40, []
        for (x, y), (dx, dy) in (((0, 0), (1, 0)), ((n, 0), (0, 1)), ((n, n), (-1, 0)), ((0, n), (0, -1))):
            pts += [('t', x + k * dx, y + k * dy) for k in range(n)]
        nodes = {p: set() for p in pts}
        for a, b in zip(pts, pts[1:]):
            nodes[a].add(b)
            nodes[b].add(a)
        got = pc.solve(nodes, {'t': 0}, 0.5, [], [pts[0]], [pts[-1]])
        self.assertAlmostEqual(got / (0.8 * 20 * (math.log(20 / 0.125) - 0.774)), 1, delta=0.05)     # a flat strip acts as a wire of a quarter of its width

    def test_standing_loop_with_vertical_ends(self):
        nodes = {(k, i, 0): set() for k in 'tb' for i in range(41)}
        for k in 'tb':
            for i in range(40):
                nodes[k, i, 0].add((k, i + 1, 0))
                nodes[k, i + 1, 0].add((k, i, 0))
        nodes['c', 0, 0] = set()
        for h in (1.6, 10):
            got = pc.solve(nodes, {'t': h, 'b': 0, 'c': 0}, 0.5, [(('t', 40, 0), ('b', 40, 0), 20, 0, .125), (('c', 0, 0), ('t', 0, 0), 0, 0, .125)],
                           [('c', 0, 0)], [('b', 0, 0)])
            a, b, r, d = 20, h, 0.125, math.hypot(20, h)
            want = .4 * (a * math.log(2 * a / r) + b * math.log(2 * b / r) + 2 * d - a * math.asinh(a / b) - b * math.asinh(b / a) - 2 * (a + b))
            self.assertAlmostEqual(got / want, 1, delta=0.06)


@unittest.skipUnless(NUMPY, 'needs numpy')
class Loop(unittest.TestCase):
    """Capacitor C at the left, switch Q at the right, 20 mm apart; the return on the second layer."""

    def board(self, plane_to=23.0):
        return copper([pad('C', '1', 'V', 2, 3), pad('C', '2', 'G', 0, 3), pad('Q', '1', 'V', 20, 3), pad('Q', '2', 'G', 22, 3), pad('X', '1', 'N', 30, 3)],
                      [zone('V', rect(1.5, 0, 20.5, 6)), zone('G', rect(-1, 0, .5, 6)), zone('G', rect(21.5, 0, 23, 6)), zone('G', rect(-1, 0, plane_to, 6), layer='B.Cu'),
                       *([zone('G', rect(plane_to - .1, 0, 23, .6), layer='B.Cu')] if plane_to < 23 else [])],
                      vias=[via('G', x, y) for x in (-.5, 22.6) for y in (.3, 2, 4, 5.7)])

    def nh(self, c, h=0.2, **k):
        return pc.inductance(c, [('C', None)], ('Q', None), [h], **k)[0]

    def test_a_return_that_stops_short_and_a_thicker_insulation_cost_inductance(self):
        good = self.nh(self.board())
        self.assertTrue(0.8 < good < 3, good)
        self.assertGreater(self.nh(self.board(12.0)), 1.4 * good)
        self.assertGreater(self.nh(self.board(), h=1.5), 1.5 * good)

    def test_a_loop_that_does_not_close_says_so(self):
        c = self.board()
        c['vias'] = c['vias'][:4]
        with self.assertRaisesRegex(pc.Bad, 'no copper path through C from one side of Q'):
            self.nh(c)

    def test_parts_with_more_nets_must_say_which(self):
        c = self.board()
        c['pads'].append(pad('Q', '3', 'GATE', 21, 5))
        with self.assertRaisesRegex(pc.Bad, 'say which two'):
            self.nh(c)
        self.assertGreater(pc.inductance(c, [('C', None)], ('Q', ['V', 'G']), [0.2])[0], 0.5)

    def test_a_large_area_gets_a_coarser_grid(self):
        old, pc.MOST = pc.MOST, 300
        try:
            nh, step, low, high = pc.inductance(self.board(), [('C', None)], ('Q', None), [0.2])
        finally:
            pc.MOST = old
        self.assertGreater(step, 0.5)
        self.assertTrue(low <= nh <= high)


if __name__ == '__main__':
    unittest.main()
