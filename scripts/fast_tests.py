"""Run only the tests that matter for what changed (uncommitted files plus untracked ones).

    python scripts/fast_tests.py            tests for changed src modules and changed test files
    python scripts/fast_tests.py --full     the whole suite (use once before a commit)
    python scripts/fast_tests.py --list     only print what would run

A test file is picked when it imports a changed src module. The web golden test is added whenever anything the
web window shows could have changed. Docs, CSS and other non-code files run nothing. See docs/dev/TESTING.md.
"""
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PY = ROOT / '.build' / 'venv' / 'Scripts' / 'python.exe'
GOLDEN = 'test_web_golden'
WEB_RELATED = {'web_ui', 'web_views', 'ui_shared', 'panel_ui', 'launcher',
               'assign_page',
               'input_map', 'controls', 'essentials', }


def changed_files():
    out = subprocess.run(['git', 'status', '--porcelain', '-uall'], cwd=ROOT, capture_output=True, text=True).stdout
    return [line[3:].strip().strip('"').replace('\\', '/') for line in out.splitlines() if line.strip()]


def imports_of(path):
    text = path.read_text(encoding='utf-8', errors='ignore')
    found = set(re.findall(r'^\s*(?:from|import)\s+(\w+)', text, re.M))
    for group in re.findall(r'^\s*import\s+(\w+(?:\s*,\s*\w+)+)', text, re.M):
        found.update(n.strip() for n in group.split(','))
    return found


def pick(files):
    src = {p.stem for p in (ROOT / 'src').glob('*.py')}
    tests = {p.stem: imports_of(p) for p in (ROOT / 'tests').glob('test_*.py')}
    changed_src = {Path(f).stem for f in files if f.startswith('src/') and f.endswith('.py')}
    chosen = {Path(f).stem for f in files if f.startswith('tests/test_') and f.endswith('.py') and Path(f).stem in tests}     # a deleted test file is not run
    chosen |= {name for name, imps in tests.items() if imps & changed_src & src}
    web_files = any(f.startswith('web/') and f.endswith(('.js', '.html')) for f in files)
    if (changed_src & WEB_RELATED or web_files or 'tests/golden/web_state.json' in files) and GOLDEN in tests:
        chosen.add(GOLDEN)
    return sorted(chosen), sorted(changed_src - {m for m in changed_src if any(m in i for i in tests.values())})


def main():
    args = sys.argv[1:]
    if '--full' in args:
        names = None
    else:
        names, untested = pick(changed_files())
        if not names:
            print('Nothing to run: no changed source module has tests. (--full runs everything.)')
            return 0
        if untested:
            print('Note: no test imports', ', '.join(untested))
        print('Running:', ' '.join(names))
    if '--list' in args:
        return 0
    cmd = [str(PY), '-m', 'unittest']
    cmd += ['discover', '-f', '-s', 'tests', '-t', '.'] if names is None else ['-f'] + [f'tests.{n}' for n in names]
    return subprocess.run(cmd, cwd=ROOT).returncode


if __name__ == '__main__':
    sys.exit(main())
