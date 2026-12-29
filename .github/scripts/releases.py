"""releases.py - a GitHub release for every version in CHANGELOG.md that has none yet.

    python3 .github/scripts/releases.py --list        what would be released, and from which commit
    python3 .github/scripts/releases.py               create them with the gh command (GH_TOKEN, contents: write)

A version belongs to the first commit on the main line whose plugin.json names it. Its notes are its section of
CHANGELOG.md. The newest version also gets the skill zips for claude.ai. Newest first: an old version that
GitHub refuses (its token may not tag a commit with other workflow files) gives a warning and does not hold up the new one.
"""
import json
import re
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MANIFESTS = 'plugin/.claude-plugin/plugin.json', '.claude-plugin/plugin.json'      # the second: before 0.35.0


def notes(changelog):
    """{version: its section without the heading}, newest first as in the file"""
    parts = re.split(r'^## (\d+\.\d+\.\d+)[^\n]*\n', changelog, flags=re.M)
    return {v: text.strip() for v, text in zip(parts[1::2], parts[2::2])}


def out(*cmd):
    return subprocess.run(cmd, cwd=ROOT, check=True, capture_output=True, text=True).stdout


def commits():
    """{version: the first commit of the main line that has it}"""
    found = {}
    for sha in out('git', 'rev-list', '--first-parent', '--reverse', 'HEAD', '--', *MANIFESTS).split():
        there = out('git', 'ls-tree', '--name-only', '-r', sha, '--', *MANIFESTS).split()
        found.setdefault(json.loads(out('git', 'show', f'{sha}:{there[-1]}'))['version'], sha)
    return found


def main(argv):
    text, where = notes((ROOT / 'CHANGELOG.md').read_text(encoding='utf-8')), commits()
    if '--list' in argv:
        for v in reversed(text):
            print(f'{v}  {where.get(v, "no commit has this version")[:10]}  {len(text[v].splitlines())} lines of notes')
        return 0
    newest = json.loads((ROOT / MANIFESTS[0]).read_text())['version']
    if newest not in text:
        sys.exit(f'CHANGELOG.md has no section for {newest}')
    there = set(out('gh', 'release', 'list', '--limit', '1000', '--json', 'tagName', '--jq', '.[].tagName').split())
    for v in [v for v in text if v in where and f'v{v}' not in there]:
        with tempfile.TemporaryDirectory() as tmp:
            note, files = Path(tmp) / 'notes.md', []
            note.write_text(text[v] + '\n', encoding='utf-8')
            if v == newest:
                out(sys.executable, 'tools/package_skills.py', '--out', f'{tmp}/zips')
                files = [f'{tmp}/supercircuits-{v}-claude-ai-skills.zip']
                with zipfile.ZipFile(files[0], 'w') as z:
                    for f in sorted(Path(tmp, 'zips').glob('*.zip')):
                        z.write(f, f.name)
            p = subprocess.run(['gh', 'release', 'create', f'v{v}', *files, '--target', where[v], '--title', f'{v} (beta)', '--notes-file', str(note),
                                f'--latest={"true" if v == newest else "false"}'], cwd=ROOT, capture_output=True, text=True)
            if p.returncode and v == newest:
                sys.exit(p.stderr)
            print(f'::warning::no release for {v}: {p.stderr.strip()}' if p.returncode else p.stdout.strip())
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
