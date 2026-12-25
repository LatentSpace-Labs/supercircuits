"""rev_tool.py - keep revisions of a board project as folders, for projects that do not use git.

    python3 rev_tool.py save B [--note "ordered from fab X"]      revisions/B/
    python3 rev_tool.py save T4 --step [--note "sized MOSFETs"]   revisions/steps/0004-T4/
    python3 rev_tool.py list                                      every copy, whether it is intact, what changed since
    python3 rev_tool.py diff B [C]                                files that differ between B and the project (or C)
    python3 rev_tool.py restore B [hw/board.kicad_sch ...]        bring files back; the present state is saved first
    (all: --root <project folder>, default the current folder)

The project folder is where the work happens. revisions/ inside it holds full copies that nobody edits. Each
copy opens like the project itself, and its _revision.txt lists the date, the note and a SHA-256 per file.
A name is used once: save B --replace keeps the earlier copy as B.old1. Steps are undo points during a plan.

Left out of a copy, and named when that happens: fab/ (exported from a saved revision into fab/rev-<x>),
revisions/, linked folders. Left out silently: caches, locks, backups and window settings of KiCad and the system.
The plan's log and the release note (design/progress.md, design/work/, design/release-*.md) are copied, but
writing in them does not count as a change to the design, and restoring a whole revision leaves them alone.

A project that is in git is refused: use git there. "In git" means .git in the project folder, or files of the
project tracked by a repository above it.
Exit codes: 0 fine, 1 a saved copy is damaged or incomplete, 2 bad input.
Python 3.11+, standard library only.
"""
import argparse
import datetime
import fnmatch
import hashlib
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

STORE, STEPS, LABEL = 'revisions', 'steps', '_revision.txt'
OUTPUTS = {'fab'}                                               # top-level folders that are made from a revision
JUNK_DIRS = ('.git', '__pycache__', '.venv', 'node_modules', '.history', '*-backups')
JUNK_FILES = ('*.kicad_prl', 'fp-info-cache', '*.lck', '~$*', '*.pyc', '.DS_Store', 'Thumbs.db', 'desktop.ini')
RECORDS = ('design/progress.md', 'design/work/*', 'design/release-*.md')
NAME = re.compile(r'[A-Za-z0-9][A-Za-z0-9._-]*')


class Bad(Exception):
    pass


def matches(name, patterns):
    return any(fnmatch.fnmatchcase(name, p) for p in patterns)


def git(root, *args):
    """(exit code, output) of a git command; a machine without git answers like a folder without git."""
    try:
        p = subprocess.run(['git', *args], cwd=root, capture_output=True, text=True)
    except OSError:
        return 127, ''
    return p.returncode, p.stdout.rstrip('\n')


def uses_git(root):
    if (root / '.git').exists():
        return True
    code, out = git(root, 'ls-files', '--', '.')
    return code == 0 and bool(out)


def digest(path):
    with open(path, 'rb') as fh:
        return hashlib.file_digest(fh, 'sha256').hexdigest()


def project_files(root):
    """({relative path: file}, [what was left out and should be named])"""
    files, left = {}, []
    for here, dirs, names in os.walk(root):
        here = Path(here)
        for d in sorted(dirs):
            rel = (here / d).relative_to(root).as_posix()
            if (here / d).is_symlink():
                left.append(f'{rel} (a link to another folder)')
            elif rel in OUTPUTS:
                left.append(f'{rel}/ (exports)')
            elif rel != STORE and not matches(d, JUNK_DIRS):
                continue
            dirs.remove(d)
        for n in names:
            rel = (here / n).relative_to(root).as_posix()
            if not matches(n, JUNK_FILES) and rel != LABEL:
                if (here / n).is_file():
                    files[rel] = here / n
                else:
                    left.append(f'{rel} (a broken link)')
    return files, left


def state(root):
    return {rel: digest(f) for rel, f in project_files(root)[0].items()}


def read_label(folder):
    """{'revision','saved','note','files'} or None for a copy whose save did not finish"""
    f = folder / LABEL
    if not f.is_file():
        return None
    head, _, listing = f.read_text(encoding='utf-8').partition('\nFiles (sha256):\n')
    out = {'note': ''}
    for ln in head.splitlines():
        key, _, val = ln.partition(': ')
        out[key.strip().lower()] = val.strip()
    out['files'] = {ln[66:]: ln[:64] for ln in listing.splitlines() if ln.strip()}
    return out


def copies(root):
    """[(name, folder)] oldest first: revisions, then steps"""
    store = root / STORE
    def saved(p):
        lab = read_label(p)
        return ((lab or {}).get('saved', ''), p.name)
    named = [p for p in store.iterdir() if p.is_dir() and p.name != STEPS] if store.is_dir() else []
    steps = [p for p in (store / STEPS).iterdir() if p.is_dir()] if (store / STEPS).is_dir() else []
    return [(p.name, p) for p in sorted(named, key=saved)], [(p.name, p) for p in sorted(steps)]


def find(root, name):
    """The folder of a revision, or of a step by its full name, its four-digit number or its label (the latest one)."""
    named, steps = copies(root)
    for n, p in named:
        if n.lower() == name.lower():
            return p
    for n, p in reversed(steps):
        num, _, label = n.partition('-')
        if name.lower() in (n.lower(), num, label.lower()):
            return p
    return None


def damage(folder, label):
    """Files of a saved copy that are gone, altered or added"""
    now = {rel: digest(f) for rel, f in project_files_of_copy(folder).items()}
    return sorted(rel for rel in set(now) | set(label['files']) if now.get(rel) != label['files'].get(rel))


def project_files_of_copy(folder):
    return {f.relative_to(folder).as_posix(): f for f in folder.rglob('*')
            if f.is_file() and f.relative_to(folder).as_posix() != LABEL and not matches(f.name, JUNK_FILES)
            and not any(matches(d, JUNK_DIRS) for d in f.relative_to(folder).parts[:-1])}


def compare(old, new):
    """[(added|removed|changed, path)], records left aside"""
    out = []
    for rel in sorted(set(old) | set(new)):
        if old.get(rel) != new.get(rel) and not matches(rel, RECORDS):
            out.append(('added' if rel not in old else 'removed' if rel not in new else 'changed', rel))
    return out


def load(root, name):
    folder = find(root, name)
    if folder is None:
        raise Bad(f'no saved revision or step called {name}: see rev_tool.py list')
    label = read_label(folder)
    if label is None:
        raise Bad(f'{folder.relative_to(root).as_posix()} is incomplete: its save was interrupted')
    return folder, label


def changed_since(root, name, paths):
    """Those of paths that differ from a saved copy; None if there is no such copy. Used by doc_check.py."""
    try:
        _, label = load(root, name)
    except Bad:
        return None
    return sorted(p for p in paths if label['files'].get(p) != (digest(root / p) if (root / p).is_file() else None))


def standing(root, rev):
    """(passes: True/False/None, revision, sentence) for the release gate. Used by release_check.py."""
    named, _ = copies(root)
    done = [(n, p) for n, p in named if read_label(p)]
    if not done:
        return None, None, 'no saved revision: rev_tool.py save <rev>, then export the package from it'
    folder = find(root, rev) if rev else done[-1][1]
    if folder is None or folder.parent.name == STEPS:
        return None, None, f'revision {rev} is not saved: rev_tool.py save {rev}, then export the package from it'
    label = read_label(folder)
    if label is None or damage(folder, label):
        return False, folder.name, f'the saved copy {STORE}/{folder.name} was altered or is incomplete'
    ch = compare(label['files'], state(root))
    if ch:
        return False, folder.name, (f'{len(ch)} file(s) changed since it was saved, first {ch[0][1]}: save the design again, '
                                    'as a new revision if this one went out')
    return (True if rev else None), folder.name, 'saved, intact, equal to the project' if rev else 'pass --rev'


def locks(root):
    return sorted(p.relative_to(root).as_posix() for p in root.rglob('~*.lck') if STORE not in p.relative_to(root).parts)


def stamp():
    return datetime.datetime.now().astimezone().isoformat(timespec='seconds')


def write_copy(root, folder, name, note, previous=None):
    """Copy, check, then write the label last: a copy without one is an interrupted save."""
    files, left = project_files(root)
    if not files:
        raise Bad(f'nothing to save in {root}')
    old = (read_label(previous) or {}).get('files', {}) if previous else {}
    folder.mkdir(parents=True)
    sums = {}
    for rel, src in sorted(files.items()):
        dst = folder / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dst)
        shutil.copystat(src, dst)
        sums[rel] = digest(dst)
        if old.get(rel) == sums[rel] and (previous / rel).is_file() and digest(previous / rel) == sums[rel]:
            try:                                                # steps share unchanged files, to save space
                os.link(previous / rel, folder / (rel + '.lnk~'))
                os.replace(folder / (rel + '.lnk~'), dst)
            except OSError:
                pass                                            # a disk without hard links keeps the full copy
        try:
            dst.chmod(0o444)
        except OSError:
            pass
    text = [f'Revision: {name}', f'Saved: {stamp()}', f'Note: {" ".join(note.split())}',
            'Do not edit files in this folder: work in the project folder and save a new revision.', '', 'Files (sha256):']
    (folder / LABEL).write_text('\n'.join(text) + '\n' + ''.join(f'{h}  {rel}\n' for rel, h in sums.items()), encoding='utf-8')
    return sums, left


def save_step(root, name, note):
    _, steps = copies(root)
    number = max((int(n.split('-')[0]) for n, _ in steps if n.split('-')[0].isdigit()), default=0) + 1
    folder = root / STORE / STEPS / f'{number:04d}-{name}'
    sums, left = write_copy(root, folder, folder.name, note, steps[-1][1] if steps else None)
    return folder, sums, left


def save(root, name, note, step, replace):
    if not NAME.fullmatch(name) or name.lower() == STEPS or name.endswith('.'):
        raise Bad(f'"{name}" cannot be a folder name here: use letters, digits, dot, dash and underscore')
    opened = locks(root)
    if step:
        folder, sums, left = save_step(root, name, note)
    else:
        folder = root / STORE / name
        there = next((p for n, p in copies(root)[0] if n.lower() == name.lower()), None)
        if there and not replace:
            raise Bad(f'revision {there.name} exists. If it went out to anyone, use the next revision name. If not, '
                      '--replace keeps the earlier copy under another name')
        if there:
            k = 1
            while (root / STORE / f'{there.name}.old{k}').exists():
                k += 1
            there.rename(root / STORE / f'{there.name}.old{k}')
            print(f'earlier copy kept as {STORE}/{there.name}.old{k}')
        sums, left = write_copy(root, folder, name, note)
    print(f'saved {folder.relative_to(root).as_posix()}: {len(sums)} files')
    for x in left:
        print(f'  not in the copy: {x}')
    for x in opened:
        print(f'  open in KiCad while saving: {x}. Unsaved edits are not in the copy')
    return 0


def show(root):
    named, steps = copies(root)
    if not named and not steps:
        print('nothing saved yet')
        return 0
    bad = 0
    last = None
    for title, group in (('Revisions', named), ('Steps', steps)):
        if group:
            print(title)
        for n, p in group:
            label = read_label(p)
            wrong = damage(p, label) if label else []
            text = 'INCOMPLETE: the save was interrupted' if not label else f'ALTERED: {", ".join(wrong[:3])}' if wrong else 'intact'
            bad += text != 'intact'
            print(f"  {n:<24}{(label or {}).get('saved', '')[:16].replace('T', ' '):<18}{text}"
                  + (f"  {label['note']}" if label and label['note'] else ''))
            if label and (last is None or label['saved'] >= last[1]['saved']):
                last = (n, label)
    if last:
        ch = compare(last[1]['files'], state(root))
        print(f'project folder: {len(ch)} file(s) differ from {last[0]}' if ch else f'project folder: same as {last[0]}')
    return 1 if bad else 0


def diff(root, a, b):
    old = load(root, a)[1]['files']
    ch = compare(old, load(root, b)[1]['files'] if b else state(root))
    for kind, rel in ch:
        print(f'{kind:<9}{rel}')
    print(f'{len(ch)} file(s) differ between {a} and {b or "the project folder"}')
    return 0


def restore(root, name, paths):
    folder, label = load(root, name)
    wrong = damage(folder, label)
    if wrong:
        print(f'rev_tool: {folder.name} was altered after it was saved: {", ".join(wrong[:5])}', file=sys.stderr)
        return 1
    if locks(root):
        raise Bad(f'close these in KiCad first: {", ".join(locks(root))}')
    want = {}
    for p in paths:
        p = Path(p).as_posix().rstrip('/')
        hit = {r for r in label['files'] if r == p or r.startswith(p + '/')}
        if not hit:
            raise Bad(f'{p} is not in {folder.name}')
        want.update(dict.fromkeys(hit))
    whole = not paths
    now = state(root)
    if whole:
        want = {r: None for r in label['files'] if not matches(r, RECORDS)}
    changed = [r for r in want if now.get(r) != label['files'][r]]
    extra = [r for r in now if whole and r not in label['files'] and not matches(r, RECORDS)]
    if not changed and not extra:
        print(f'nothing to do: already the same as {folder.name}')
        return 0
    kept, _, _ = save_step(root, 'before-restore', f'state before restoring {folder.name}')
    for r in changed:
        dst = root / r
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(folder / r, dst)
    for r in extra:
        (root / r).unlink()
    print(f'restored {len(changed)} file(s) from {folder.name}' + (f', removed {len(extra)} that it did not have' if extra else ''))
    print(f'the state before is in {kept.relative_to(root).as_posix()}')
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument('--root', default='.')
    sub = ap.add_subparsers(dest='cmd', required=True)
    p = sub.add_parser('save', parents=[common])
    p.add_argument('name')
    p.add_argument('--note', default='')
    how = p.add_mutually_exclusive_group()
    how.add_argument('--step', action='store_true')
    how.add_argument('--replace', action='store_true')
    sub.add_parser('list', parents=[common])
    p = sub.add_parser('diff', parents=[common])
    p.add_argument('a')
    p.add_argument('b', nargs='?')
    p = sub.add_parser('restore', parents=[common])
    p.add_argument('name')
    p.add_argument('paths', nargs='*')
    a = ap.parse_args(argv)
    root = Path(a.root).resolve()
    try:
        if not root.is_dir():
            raise Bad(f'{root} is not a folder')
        if STORE in root.parts and (root / LABEL).exists():
            raise Bad('this is a saved copy: run it in the project folder')
        if uses_git(root):
            raise Bad('this project is in git: commit and tag there instead')
        if a.cmd == 'save':
            return save(root, a.name, a.note, a.step, a.replace)
        if a.cmd == 'list':
            return show(root)
        if a.cmd == 'diff':
            return diff(root, a.a, a.b)
        return restore(root, a.name, a.paths)
    except (Bad, OSError) as e:
        print(f'rev_tool: {e}', file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
