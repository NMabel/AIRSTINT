"""Puts the app modules (src/) and the dev scripts (scripts/) on the import path so the tests can import them by name.

Run from the project folder:  python -m unittest discover -s tests -t .
"""
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
for _folder in (_ROOT / 'tests', _ROOT / 'scripts', _ROOT / 'src'):
    if str(_folder) not in sys.path:
        sys.path.insert(0, str(_folder))
