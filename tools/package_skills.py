"""package_skills.py - build one zip per skill for claude.ai (Settings > Capabilities > Skills).

Each zip holds the skill folder plus copies of scripts/ and templates/ inside it, so the
skill's `<plugin>/scripts/...` and `<plugin>/templates/...` paths resolve to the skill folder
itself in the claude.ai code sandbox. Claude Code users install the plugin instead.

    python3 tools/package_skills.py [--out dist] [--only selecting-components ...]

Python 3.11+, standard library only.
"""
import argparse
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / 'plugin'
SKIP_PARTS = {'__pycache__', 'tests'}


def files_under(d):
    return [f for f in sorted(d.rglob('*')) if f.is_file() and not (SKIP_PARTS & set(f.relative_to(d).parts))
            and f.suffix != '.pyc']


def build(skill_dir, out_dir):
    name = skill_dir.name
    out = out_dir / f'{name}.zip'
    with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as z:
        for f in files_under(skill_dir):
            z.write(f, f'{name}/{f.relative_to(skill_dir).as_posix()}')
        for shared in ('scripts', 'templates'):
            for f in files_under(ROOT / shared):
                z.write(f, f'{name}/{shared}/{f.relative_to(ROOT / shared).as_posix()}')
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--out', default='dist')
    ap.add_argument('--only', nargs='*')
    a = ap.parse_args(argv)
    skills = sorted(p.parent for p in (ROOT / 'skills').glob('*/SKILL.md'))
    if a.only:
        unknown = set(a.only) - {s.name for s in skills}
        if unknown:
            print(f'unknown skill(s): {", ".join(sorted(unknown))}', file=sys.stderr)
            return 2
        skills = [s for s in skills if s.name in a.only]
    out_dir = Path(a.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    for s in skills:
        print(build(s, out_dir))
    print(f'{len(skills)} skill zip(s) in {out_dir}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
