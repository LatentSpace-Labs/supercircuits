#!/usr/bin/env python3
"""SessionStart hook: put the short starter skill in front of every session.

It loads everywhere, because a new board starts in an empty folder with nothing to detect. The
starter is about 450 words and says to ignore it for work that is not hardware. Set
SUPERCIRCUITS_OFF=1 (for example in a software-only project's settings) to switch it off.
"""
import json, os, pathlib, sys


def main():
    if os.environ.get('SUPERCIRCUITS_OFF') == '1':
        return
    skill = pathlib.Path(__file__).resolve().parent.parent / 'skills/using-supercircuits/SKILL.md'
    text = skill.read_text(encoding='utf-8')
    print(json.dumps({'hookSpecificOutput': {'hookEventName': 'SessionStart',
          'additionalContext': '<supercircuits>\nYou have Supercircuits. This is its starter skill, already '
                               'loaded; use the Skill tool for the others.\n\n' + text + '\n</supercircuits>'}}))


if __name__ == '__main__':
    try:
        main()
    except Exception as e:  # a broken hook must never block a session
        print(f'supercircuits hook skipped: {e}', file=sys.stderr)
