"""Run: python3 -m unittest discover -s tests   (from the repository root)
The pages that a visitor reads first: links that lead somewhere, forms that GitHub accepts, a version that has notes."""
import importlib.util, json, re, subprocess, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PAGES = ['plugin/README.md', 'README.md', 'CONTRIBUTING.md', 'VALIDATION.md', 'ROADMAP.md', 'SECURITY.md', 'CHANGELOG.md', 'docs/PROCESS.md', 'docs/INSTALL.md']


@unittest.skipUnless((ROOT / '.github').is_dir(), 'only in the repository')
class Repo(unittest.TestCase):
    def test_links_between_pages(self):
        for page in PAGES:
            for link in re.findall(r'\]\(([^)\s]+)\)', (ROOT / page).read_text()):
                path = re.sub(r'^https://github.com/LatentSpace-Labs/supercircuits/blob/main/', '/', link)
                form = re.search(r'issues/new\?template=([\w.-]+)', link)
                if form:
                    self.assertTrue((ROOT / '.github' / 'ISSUE_TEMPLATE' / form[1]).exists(), f'{page}: {link}')
                elif not path.startswith(('http', '#', 'mailto')):
                    target = path.partition('#')[0]
                    self.assertTrue((ROOT / target[1:] if target.startswith('/') else (ROOT / page).parent / target).exists(), f'{page}: {link}')

    def test_the_readme_shows_what_the_example_really_says(self):
        cmd = ['python3', 'plugin/scripts/ledger_check.py', '--bom', 'examples/fan-controller/bom.csv', '--ledger', 'examples/fan-controller/ledger.toml',
               '--policy', 'examples/fan-controller/policy.toml']
        out = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True).stdout
        shown = re.search(r'```\n\$ python3.*?\n```', (ROOT / 'README.md').read_text(), re.S)[0]
        lines = [x for x in shown.splitlines() if x.startswith(('ERROR', '2 error'))]
        self.assertEqual(len(lines), 3)
        for x in lines:
            self.assertIn(x, out)

    def test_this_version_has_notes(self):
        spec = importlib.util.spec_from_file_location('releases', ROOT / '.github' / 'scripts' / 'releases.py')
        releases = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(releases)
        notes = releases.notes((ROOT / 'CHANGELOG.md').read_text())
        version = json.loads((ROOT / 'plugin' / '.claude-plugin' / 'plugin.json').read_text())['version']
        self.assertEqual(next(iter(notes)), version)
        self.assertTrue(all(notes.values()))
        self.assertNotIn('## ', notes[version])


if __name__ == '__main__':
    unittest.main()
