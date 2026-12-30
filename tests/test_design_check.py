"""Run: python3 -m unittest discover -s tests   (from the repository root)
A small made-up design that is complete, then one thing taken away at a time."""
import io, json, sys, tempfile, unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / 'plugin'
sys.path.insert(0, str(ROOT / 'scripts'))
import design_check as dc  # noqa: E402

GOOD = '''# Battery logger: 3 years on one cell

Status: draft, revision A
Tier: T2 (new board)

## 1. What you are deciding
| # | Decision | Recommended | Why | If you choose the other way |
|---|---|---|---|---|
| 1 | Cell size | C cell | 4.1 years | AA cell: 1.6 years |

## 2. Why this board
Growers walk the field to read a gauge.

## 3. Requirements
### Power
| ID | Requirement and condition | Limit | Estimate today | Why this number, and what changing it does | Verify | Status |
|---|---|---|---|---|---|---|
| REQ-P1 | Life on one cell, -20 C | 3 years min | 4.1 years | service visit cycle; 5 years needs a D cell | A | given by Ana |
| REQ-N1 | Operating temperature | -30 to 60 C | -40 C parts | coldest site; -20 C saves nothing | T | proposed |
| REQ-O1 | Report period | 10 min | 10 min | halving it halves the life | T | proposed |

## 4. Approaches compared
| | A. Primary cell | B. Solar |
|---|---|---|
| How it works | sleeps at 4 uA | charges by day |
| REQ-P1: 3 years | 4.1 years (calculated) | **fails** in December |
| REQ-N1: -30 C | -55 C (datasheet) | -40 C (datasheet) |
| REQ-O1: 10 min | yes | yes |

Picked: A, by Ana on 2026-12-01, because nobody climbs the mast.

## 5. How it behaves
```
| not | a table |
```
Reports every 10 minutes.

## 6. How each block works
**1. Cell.** Feeds the radio through a capacitor.

## 7. Budgets and stress
Sleep 4 uA, reports 9 uA: 13 uA in total.

## 8. Interfaces, insulation and mechanics
J1: sensor.

## 9. Risks, assumptions and open questions
Cell pulse current at -30 C.

## 10. Decisions
| # | Decision | Decided by | Why | If wrong |
|---|---|---|---|---|
| D1 | Primary cell | Ana, 2026-12-01 | REQ-P1 | new enclosure |

### Engineering areas
| Area | Applies | Worksheet, or why not |
|---|---|---|
''' + ''.join(
    f'| {a} | {"yes" if a == "Heat" else "no"} | {"design/thermal.toml" if a == "Heat" else "none on this board"} |\n' for a, _ in dc.AREAS)


class DesignCheck(unittest.TestCase):
    def run_(self, text):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / 'design.md'
            f.write_text(text, encoding='utf-8')
            out = io.StringIO()
            with redirect_stdout(out):
                code = dc.main([str(f), '--json'])
        r = json.loads(out.getvalue())
        return code, [f"{x['status']} {x['where']}: {x['message']}" for x in r['rows']]

    def fails(self, old, new, *expected):
        self.assertIn(old, GOOD)
        code, rows = self.run_(GOOD.replace(old, new))
        for e in expected:
            self.assertTrue(any(r.startswith('FAIL') and e in r for r in rows), (e, rows))
        self.assertEqual(code, 1)

    def test_complete_design_passes(self):
        self.assertEqual(self.run_(GOOD), (0, []))

    def test_requirements_need_limit_reason_and_verification(self):
        self.fails('service visit cycle; 5 years needs a D cell', '', 'REQ-P1: no reason')
        self.fails('| halving it halves the life | T |', '| halving it halves the life | |', 'REQ-O1: no way to verify')
        self.fails('| Operating temperature | -30 to 60 C |', '| Operating temperature | |', 'REQ-N1: no limit')
        self.fails('| REQ-O1 | Report', '| REQ-N1 | Report', 'REQ-N1: defined twice', 'REQ-O1: used, but not')

    def test_the_old_thin_table_of_approaches_fails(self):
        a, b = GOOD.index('| | A. Primary'), GOOD.index('Picked: A')
        thin = ('| Approach | How it works | Driving numbers | Trades off | Verdict |\n|---|---|---|---|---|\n'
                '| Cell | sleeps | 4 years | size | picked |\n\n')
        _, rows = self.run_(GOOD[:a] + thin + GOOD[b:])
        self.assertTrue(any('no table with one column per approach' in r for r in rows), rows)
        self.fails('| **fails** in December |', '| |', 'has no entry for B. Solar')
        self.fails('REQ-O1: 10 min', 'Period', 'scored against 2')

    def test_one_possible_approach_is_allowed_when_said(self):
        a, b = GOOD.index('| | A. Primary'), GOOD.index('Picked: A')
        code, rows = self.run_(GOOD[:a] + 'Only one approach makes sense: there is no light in the tank.\n\n' + GOOD[b:])
        self.assertEqual((code, rows), (0, []))

    def test_decisions_need_an_owner_and_a_consequence(self):
        self.fails('| REQ-P1 | new enclosure |', '| REQ-P1 | |', 'decision D1: no consequence if wrong')
        self.fails('| AA cell: 1.6 years |', '| |', 'point 1: no consequence')
        code, rows = self.run_(GOOD.replace('Ana, 2026-12-01 | REQ-P1', 'Ana to decide | REQ-P1'))
        self.assertEqual(code, 3)
        self.assertIn('still open', rows[0])

    def test_sections_by_tier(self):
        self.fails('## 6. How each block works\n**1. Cell.** Feeds the radio through a capacitor.\n', '', 'how each block works: section missing')
        self.fails('Tier: T2', 'Tier: T3', 'start-up', 'stress', 'insulation')
        small = GOOD[:GOOD.index('## 1.')].replace('T2', 'T1') + GOOD[GOOD.index('## 3.'):GOOD.index('## 4.')] + GOOD[GOOD.index('## 10.'):]
        self.assertEqual(self.run_(small)[0], 0)

    def test_every_area_is_settled(self):
        self.fails('| Converters | no | none on this board |\n', '', 'needs yes or no')
        self.fails('| Converters | no | none on this board |', '| Converters | maybe | later |', 'needs yes or no')
        self.fails('| Converters | no | none on this board |', '| Converters | no | |', 'without a reason')
        self.fails('| Converters | no |', '| Converter | no |', 'did you mean Converters?')
        self.fails('### Engineering areas', '### Other', 'engineering areas: no table')

    def approve(self, d, *args):
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(out):
            return dc.main([str(d / 'design.md'), *args]), out.getvalue()

    def test_an_approval_holds_until_an_approved_thing_changes(self):
        with tempfile.TemporaryDirectory() as t:
            d = Path(t)
            f, policy = d / 'design.md', d / 'policy.toml'
            f.write_text(GOOD)
            policy.write_text('[derating.industrial]\nresistor_power = 0.5\n')
            self.assertIs(dc.approval(f)[0], False)
            self.assertEqual(self.approve(d, '--approve', '--by', 'Claude')[0], 2)
            self.assertEqual(self.approve(d, '--approve', '--by', 'Ana', '--date', '2026-12-02')[0], 0)
            text = f.read_text()
            self.assertIn('Status: approved by Ana on 2026-12-02, revision A, fingerprint ', text)
            self.assertIs(dc.approval(f)[0], True)
            f.write_text(text.replace('| 4.1 years | service', '| 4.3 years | service').replace('Growers walk', 'The growers  walk'))      # an estimate and a sentence
            self.assertIs(dc.approval(f)[0], True)
            for old, new, what in (('| 3 years min |', '| 2 years min |', 'REQ-P1 was "Life on one cell, -20 C | 3 years min | A", now'), ('| REQ-O1 | Report period | 10 min | 10 min | halving it halves the life | T | proposed |\n', '', 'REQ-O1 removed'),
                                   ('Picked: A', 'Picked: B', 'approach was'), ('| D1 | Primary cell', '| D1 | Solar cell', 'decision D1 was'), ('| Heat | yes', '| Heat | no', 'area Heat was')):
                self.assertIn(old, text)
                f.write_text(text.replace(old, new))
                ok, _, why = dc.approval(f)
                self.assertIs(ok, False, what)
                self.assertIn(what, why)
            self.assertIn('changed since it was approved', self.approve(d)[1])
            f.write_text(text)
            policy.write_text('[derating.industrial]\nresistor_power = 0.9\n')
            self.assertIn('policy derating.industrial.resistor_power was "0.5", now "0.9"', dc.approval(f)[2])
            (d / 'approved.json').unlink()
            self.assertIs(dc.approval(f)[0], False)
            f.write_text(GOOD.replace('draft, revision A', 'approved by Ana on 2026-12-02'))
            self.assertIsNone(dc.approval(f)[0])

    def test_the_tier_on_the_same_line_stays(self):
        with tempfile.TemporaryDirectory() as t:
            f = Path(t) / 'design.md'
            f.write_text(GOOD.replace('Status: draft, revision A\nTier: T2 (new board)', '**Status:** draft (revision B). **Tier:** T2 (new board)'))
            self.assertEqual(self.approve(Path(t), '--approve', '--by', 'Ana', '--date', '2026-12-02')[0], 0)
            self.assertRegex(f.read_text(), r'\*\*Status:\*\* approved by Ana on 2026-12-02, revision B, fingerprint [0-9a-f]{12}\. \*\*Tier:\*\* T2 \(new board\)\n')
            self.assertIs(dc.approval(f)[0], True)
            f.write_text(f.read_text().replace('T2 (new', 'T1 (new'))
            self.assertIn('tier was "T2", now "T1"', dc.approval(f)[2])

    def test_an_incomplete_design_cannot_be_approved(self):
        with tempfile.TemporaryDirectory() as t:
            (Path(t) / 'design.md').write_text(GOOD.replace('coldest site; -20 C saves nothing', ''))
            self.assertEqual(self.approve(Path(t), '--approve', '--by', 'Ana')[0], 1)
            self.assertFalse((Path(t) / 'approved.json').exists())

    def test_open_values_are_named_not_failed(self):
        code, rows = self.run_(GOOD.replace('| 4.1 years | service', '| | service').replace('J1: sensor.', 'J1: sensor, 2 kV UNVERIFIED.'))
        self.assertEqual(code, 3)
        self.assertEqual(len(rows), 2)

    def test_the_empty_template_fails(self):
        code, rows = self.run_((ROOT / 'templates' / 'design.md').read_text(encoding='utf-8'))
        self.assertEqual(code, 1)
        self.assertTrue(any('template text' in r for r in rows))

    def test_the_template_has_every_section(self):
        _, parts = dc.read((ROOT / 'templates' / 'design.md').read_text(encoding='utf-8'))
        for name, pattern, _ in dc.SECTIONS:
            self.assertIsNotNone(dc.section(parts, pattern), name)
        for name, pattern in dc.T3_TABLES:
            self.assertIsNotNone(dc.section(parts, pattern, None), name)

    def test_missing_file(self):
        with redirect_stderr(io.StringIO()):
            self.assertEqual(dc.main(['no/such.md']), 2)

    def test_a_design_in_the_plugin_folder_fails(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d) / 'plugin'
            for sub in ('.claude-plugin', 'skills', 'design', 'templates'):
                (root / sub).mkdir(parents=True)
            (root / '.claude-plugin' / 'plugin.json').write_text('{}')
            self.assertTrue(dc.in_plugin(root / 'design' / 'design.md'))
            self.assertFalse(dc.in_plugin(root / 'templates' / 'design.md'))
            (root / 'skills' / 'using-supercircuits').mkdir()             # the repository around the plugin counts too
            self.assertTrue(dc.in_plugin(Path(d) / 'design' / 'design.md'))
            self.assertFalse(dc.in_plugin(Path(d) / 'examples' / 'x' / 'design.md'))
            self.assertFalse(dc.in_plugin(Path(d).parent / 'board' / 'design' / 'design.md'))


if __name__ == '__main__':
    unittest.main()
