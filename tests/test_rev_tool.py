"""Run: python3 -m unittest discover -s tests   (from the repository root)
Saves, compares and restores a made-up project kept in plain folders."""
import io, os, subprocess, sys, tempfile, unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'plugin' / 'scripts'))
import rev_tool as rt  # noqa: E402


class Case(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve() / 'Tank gauge'      # a space, as people name folders
        self.put('hw/board.kicad_sch', 'sheet 1')
        self.put('design/spec.md', 'REQ-1')
        self.put('design/progress.md', 'log 1')

    def put(self, rel, text):
        f = self.root / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text)
        return f

    def get(self, rel):
        return (self.root / rel).read_text()

    def run_(self, *args, code=0):
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(out):
            got = rt.main([*args, '--root', str(self.root)])
        self.assertEqual(got, code, out.getvalue())
        return out.getvalue()


class Save(Case):
    def test_a_copy_opens_like_the_project(self):
        self.put('hw/board.kicad_prl', 'window')
        self.put('hw/board-backups/x.zip', 'z')
        self.put('fab/rev-A/top.gtl', 'g')
        out = self.run_('save', 'B', '--note', 'to the fab\nMonday')
        self.assertIn('saved revisions/B: 3 files', out)
        self.assertIn('not in the copy: fab/', out)
        b = self.root / 'revisions' / 'B'
        self.assertEqual(sorted(p.relative_to(b).as_posix() for p in b.rglob('*') if p.is_file()),
                         ['_revision.txt', 'design/progress.md', 'design/spec.md', 'hw/board.kicad_sch'])
        self.assertIn('Note: to the fab Monday', (b / '_revision.txt').read_text())
        self.assertNotIn('revisions', self.run_('save', 'C').split('files')[1])       # no copy inside a copy
        self.assertFalse((self.root / 'revisions' / 'C' / 'revisions').exists())

    def test_a_name_is_used_once(self):
        self.run_('save', 'B')
        self.put('design/spec.md', 'REQ-2')
        self.assertIn('exists', self.run_('save', 'b', code=2))
        self.run_('save', 'B', '--replace')
        self.assertEqual(self.get('revisions/B.old1/design/spec.md'), 'REQ-1')
        self.assertEqual(self.get('revisions/B/design/spec.md'), 'REQ-2')

    def test_names_that_are_not_folder_names(self):
        for name in ('../B', 'a/b', 'steps', '.x', 'B.'):
            self.run_('save', name, code=2)

    def test_steps_share_unchanged_files_and_stay_separate_from_the_project(self):
        self.run_('save', 'T1', '--step')
        self.put('design/spec.md', 'REQ-2')
        self.run_('save', 'T2', '--step')
        one, two = (self.root / 'revisions/steps' / n for n in ('0001-T1', '0002-T2'))
        self.assertTrue(os.path.samefile(one / 'hw/board.kicad_sch', two / 'hw/board.kicad_sch'))
        self.put('hw/board.kicad_sch', 'sheet 2')
        self.assertEqual((two / 'hw/board.kicad_sch').read_text(), 'sheet 1')
        self.assertEqual((one / 'design/spec.md').read_text(), 'REQ-1')

    def test_a_disk_without_links_or_file_modes(self):
        self.run_('save', 'T1', '--step')
        with mock.patch('os.link', side_effect=OSError), mock.patch('pathlib.Path.chmod', side_effect=OSError):
            self.run_('save', 'T2', '--step')
        self.assertIn('T2', self.run_('list'))

    def test_a_board_open_in_kicad_is_mentioned(self):
        self.put('hw/~board.kicad_pcb.lck', '')
        self.assertIn('open in KiCad', self.run_('save', 'B'))
        self.assertIn('close these', self.run_('restore', 'B', code=2))

    def test_git_projects_are_refused_with_or_without_git_installed(self):
        (self.root / '.git').mkdir()
        self.assertIn('in git', self.run_('save', 'B', code=2))
        (self.root / '.git').rmdir()
        with mock.patch('subprocess.run', side_effect=FileNotFoundError):
            self.run_('save', 'B')

    def test_a_project_tracked_from_a_folder_above_is_in_git(self):
        top = self.root.parent
        subprocess.run(['git', 'init', '-q'], cwd=top, check=True)
        self.assertFalse(rt.uses_git(self.root))                # a repository above that does not hold it
        subprocess.run(['git', 'add', '.'], cwd=top, check=True)
        self.assertTrue(rt.uses_git(self.root))


class Look(Case):
    def test_list_and_diff(self):
        self.assertIn('nothing saved', self.run_('list'))
        self.run_('save', 'B')
        self.assertIn('same as B', self.run_('list'))
        self.put('design/progress.md', 'log 2')                 # the log grows; the design did not change
        self.assertIn('same as B', self.run_('list'))
        self.put('design/spec.md', 'REQ-2')
        self.put('new.csv', 'n')
        (self.root / 'hw/board.kicad_sch').unlink()
        out = self.run_('diff', 'B')
        for line in ('changed  design/spec.md', 'added    new.csv', 'removed  hw/board.kicad_sch', '3 file(s)'):
            self.assertIn(line, out)
        self.run_('save', 'C')
        self.assertIn('between B and C', self.run_('diff', 'B', 'C'))
        self.assertIn('no saved revision', self.run_('diff', 'Z', code=2))

    def test_an_altered_or_unfinished_copy_is_reported(self):
        self.run_('save', 'B')
        f = self.root / 'revisions/B/design/spec.md'
        f.chmod(0o644)
        f.write_text('edited in place')
        (self.root / 'revisions/C').mkdir()
        out = self.run_('list', code=1)
        self.assertIn('ALTERED: design/spec.md', out)
        self.assertIn('INCOMPLETE', out)
        self.assertEqual(rt.standing(self.root, 'B')[0], False)
        self.run_('restore', 'B', code=1)


class Restore(Case):
    def test_whole_restore_can_itself_be_undone(self):
        self.run_('save', 'before-x')
        self.put('hw/board.kicad_sch', 'sheet 2')
        self.put('hw/extra.csv', 'x')
        self.put('design/progress.md', 'log 2')
        self.run_('restore', 'before-x')
        self.assertEqual(self.get('hw/board.kicad_sch'), 'sheet 1')
        self.assertFalse((self.root / 'hw/extra.csv').exists())
        self.assertEqual(self.get('design/progress.md'), 'log 2')     # the log is never rolled back
        self.run_('restore', 'before-restore')
        self.assertEqual((self.get('hw/board.kicad_sch'), self.get('hw/extra.csv')), ('sheet 2', 'x'))
        self.put('hw/board.kicad_sch', 'still writable')

    def test_one_file_or_folder(self):
        self.run_('save', 'T1', '--step')
        self.put('hw/board.kicad_sch', 'sheet 2')
        self.put('design/spec.md', 'REQ-2')
        self.run_('restore', 'T1', 'hw')
        self.assertEqual((self.get('hw/board.kicad_sch'), self.get('design/spec.md')), ('sheet 1', 'REQ-2'))
        self.assertIn('is not in', self.run_('restore', 'T1', 'hw/none', code=2))
        self.assertIn('nothing to do', self.run_('restore', 'T1', 'hw'))


if __name__ == '__main__':
    unittest.main()
