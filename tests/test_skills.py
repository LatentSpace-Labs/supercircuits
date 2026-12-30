"""Run: python3 -m unittest discover -s tests   (from the repository root)
Checks every skill file for the rules in CONTRIBUTING.md that a script can check."""
import json, os, re, subprocess, tempfile, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / 'plugin'
SKILLS = {p.parent.name: p.read_text(encoding='utf-8') for p in sorted((ROOT / 'skills').glob('*/SKILL.md'))}
TEXTS = {p: p.read_text(encoding='utf-8') for d in ('plugin/skills', 'plugin/templates', 'docs') for p in (ROOT.parent / d).rglob('*.md')}
STARTER_WORDS = 500
HANDS_OVER_TO = {      # the main path: each skill must name the one that follows it
    'brainstorming-hardware': 'writing-hardware-plans',
    'writing-hardware-plans': 'starting-design-work',
    'starting-design-work': 'running-plans-with-subagents',
    'running-plans-with-subagents': 'finishing-design-work',
    'executing-hardware-plans': 'finishing-design-work',
    'finishing-design-work': 'releasing-for-fabrication',
    'releasing-for-fabrication': 'planning-bringup-and-test',
}


class SkillFiles(unittest.TestCase):
    def test_frontmatter_says_only_when_to_use_it(self):
        for name, text in SKILLS.items():
            with self.subTest(name):
                head = text.split('---')[1].strip().splitlines()
                keys = dict(line.split(': ', 1) for line in head)
                self.assertEqual(set(keys), {'name', 'description'})
                self.assertEqual(keys['name'], name)
                d = keys['description']
                self.assertRegex(d, r'^(Use (when|before)|You MUST use this before)')
                self.assertLess(len(d), 500)
                self.assertNotRegex(d, r'\w+_check\.py|, then |dispatch|0 FAIL')

    def test_short_enough_to_survive_compaction(self):
        for name, text in SKILLS.items():
            self.assertLess(len(text.encode()), 20000, name)

    def test_starter_is_short_and_loads_in_an_empty_folder(self):
        self.assertLess(len(SKILLS['using-supercircuits'].split()), STARTER_WORDS)
        self.assertIn(SKILLS['using-supercircuits'], self.hook(ROOT))

    def test_a_broken_hook_never_blocks_a_session(self):
        with tempfile.TemporaryDirectory() as empty:
            self.assertNotIn('name:', self.hook(empty))

    def hook(self, root):
        hooks = json.loads((ROOT / 'hooks' / 'hooks.json').read_text())['hooks']['SessionStart']
        script = ROOT / 'hooks' / 'session-start.sh'
        self.assertEqual(hooks[0]['hooks'][0]['command'], 'sh "${CLAUDE_PLUGIN_ROOT}/hooks/session-start.sh"')
        return subprocess.run(['sh', str(script)], capture_output=True, text=True, cwd='/', check=True,
                              env={'PATH': os.environ['PATH'], 'CLAUDE_PLUGIN_ROOT': str(root)}).stdout

    def test_every_skill_and_file_named_exists(self):
        stems = {n.split('-')[0] for n in SKILLS}
        for path, text in TEXTS.items():
            for word in set(re.findall(r'(?<![/\w.-])[a-z]+(?:-[a-z]+){2,}(?![\w./-])', text)):
                if word.split('-')[0] in stems and re.search(r'-(hardware|plans|design|requirements|budgets|subagents|work|sessions|reviews|schematics)', word):
                    self.assertIn(word, SKILLS, f'{path.relative_to(ROOT.parent)} names {word}')
            if path.name == 'SKILL.md':
                for ref in set(re.findall(r'`(references/[\w.-]+)`', text)):
                    ok = (path.parent / ref).exists() or any((ROOT / 'skills' / s / ref).exists() for s in SKILLS if s in text)
                    self.assertTrue(ok, f'{path.relative_to(ROOT.parent)}: {ref}')
            for script in set(re.findall(r'scripts/([\w.]+\.py)', text)):
                self.assertTrue((ROOT / 'scripts' / script).exists(), f'{path.relative_to(ROOT.parent)}: {script}')

    def test_the_main_path_is_connected(self):
        for a, b in HANDS_OVER_TO.items():
            self.assertIn(b, SKILLS[a], f'{a} does not hand over to {b}')


if __name__ == '__main__':
    unittest.main()
