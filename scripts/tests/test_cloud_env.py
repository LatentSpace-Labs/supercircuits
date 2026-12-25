"""The cloud environment files: the script parses and reaches only hosts the environment allows."""
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

ENV = Path(__file__).resolve().parents[2] / 'cloud' / 'pcb-design'
# Allowed by the environment's "package managers" option.
PACKAGE_HOSTS = {'keyserver.ubuntu.com', 'repo1.maven.org'}


class CloudEnvironment(unittest.TestCase):
    def test_script_parses(self):
        r = subprocess.run(['bash', '-n', str(ENV / 'setup.sh')], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_library_tables_are_copied_once(self):
        """ERC warns about every symbol without them; a table that is already there is the user's."""
        text = (ENV / 'setup.sh').read_text()
        part = text[text.index('CONF='):text.index('\ndone\n') + 6]
        with tempfile.TemporaryDirectory() as d:
            src, home = Path(d) / 'template', Path(d) / 'home'
            src.mkdir()
            conf = home / '.config/kicad/10.0'
            conf.mkdir(parents=True)
            for f in ('sym-lib-table', 'fp-lib-table'):
                (src / f).write_text('default')
            (conf / 'fp-lib-table').write_text('mine')
            r = subprocess.run(['bash', '-ec', part.replace('/usr/share/kicad/template', str(src))], env={'HOME': str(home), 'PATH': '/usr/bin:/bin'}, capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(((conf / 'sym-lib-table').read_text(), (conf / 'fp-lib-table').read_text()), ('default', 'mine'))

    def test_domains_are_bare_hosts_and_unique(self):
        hosts = (ENV / 'allowed-domains.txt').read_text().split('\n')[:-1]
        self.assertEqual(len(hosts), len(set(hosts)))
        for h in hosts:
            self.assertRegex(h, r'^[a-z0-9-]+(\.[a-z0-9-]+)+$')

    def test_script_hosts_are_allowed(self):
        allowed = set((ENV / 'allowed-domains.txt').read_text().split()) | PACKAGE_HOSTS
        used = set(re.findall(r'https?://([^/"\s]+)', (ENV / 'setup.sh').read_text()))
        self.assertTrue(used)
        self.assertEqual(used - allowed, set())


if __name__ == '__main__':
    unittest.main()
