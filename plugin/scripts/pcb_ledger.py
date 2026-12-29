"""pcb_ledger.py - let analysis code read values from design/ledger.toml instead of retyping them.

    import sys; sys.path.insert(0, '<plugin>/scripts')
    from pcb_ledger import load
    P = load('design/ledger.toml')
    Rs = P['R_sense']            # value in SI units
    P.source('L_loop')            # 'assumption'
    P.stamp('analysis/reports/T4.md', __file__)     # last: records in the report the values that were read, and this script

Python 3.11+, standard library only.
"""
import sys
import tomllib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import evidence  # noqa: E402


class Ledger(dict):
    def __init__(self, data, path='design/ledger.toml'):
        self._path, self._read = Path(path), {}
        super().__init__({k: v['value'] for k, v in data.get('params', {}).items() if 'value' in v})
        self._raw = data.get('params', {})

    def __getitem__(self, name):
        self._read[name] = True
        return super().__getitem__(name)

    def get(self, name, default=None):
        return self[name] if name in self else default

    def stamp(self, report, *files):
        """Writes into the report which files and which ledger values it was made from (evidence.py)."""
        return evidence.stamp(report, [*(Path(f).resolve() for f in files), *(f'L:{n}' for n in self._read)], evidence.project(self._path))

    def source(self, name):
        return self._raw[name].get('source')

    def assumptions(self):
        return [k for k, v in self._raw.items() if str(v.get('source', '')).lower().startswith('assumption')]


def load(path='design/ledger.toml'):
    return Ledger(tomllib.loads(Path(path).read_text()), path)
