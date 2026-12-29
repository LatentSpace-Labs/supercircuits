"""Run: python3 -m unittest discover -s tests   (from the repository root)"""
import io, sys, tempfile, unittest, zipfile
from contextlib import redirect_stdout, redirect_stderr
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent / 'tools'))
import package_skills as ps  # noqa: E402


class PackageSkillsTest(unittest.TestCase):
    def test_zip_has_skill_scripts_and_templates_without_tests(self):
        with tempfile.TemporaryDirectory() as t, redirect_stdout(io.StringIO()):
            self.assertEqual(ps.main(['--out', t, '--only', 'releasing-for-fabrication']), 0)
            names = zipfile.ZipFile(Path(t) / 'releasing-for-fabrication.zip').namelist()
        self.assertIn('releasing-for-fabrication/SKILL.md', names)
        self.assertIn('releasing-for-fabrication/scripts/release_check.py', names)
        self.assertIn('releasing-for-fabrication/templates/release.md', names)
        self.assertFalse(any('/tests/' in n or n.endswith('.pyc') for n in names))
        self.assertTrue(all(n.startswith('releasing-for-fabrication/') for n in names))

    def test_all_skills_and_unknown_name(self):
        n_skills = len(list((ps.ROOT / 'skills').glob('*/SKILL.md')))
        with tempfile.TemporaryDirectory() as t, redirect_stdout(io.StringIO()):
            ps.main(['--out', t])
            self.assertEqual(len(list(Path(t).glob('*.zip'))), n_skills)
        with redirect_stderr(io.StringIO()):
            self.assertEqual(ps.main(['--out', '/tmp/x', '--only', 'no-such-skill']), 2)


if __name__ == '__main__':
    unittest.main()
