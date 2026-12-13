"""A diagnostics report a person can attach to a bug report: versions, settings and the tail of AIRSTINT's logs, made anonymous.

Nothing here sends anything. The report is built on request, saved beside the exe so the person can read exactly what it says, and copied to the clipboard.
Anonymous means: the Windows user name, the computer name, home and install folders, e-mail addresses, IP addresses, the web window's access token,
Steam and device identifiers never appear. Everything is scrubbed twice: by the known values of this machine, then by patterns that catch the rest."""
import getpass
import os
import platform
import re
from pathlib import Path

LOG_NAMES = ('airstint-app.log', 'airstint.log', 'wheel-host-error.log', 'ffb-output.log')
TAIL_LINES = 150
MIN_NAME = 3                       # shorter names would erase ordinary letters, so they are left to the path patterns

_PATTERNS = (
    (re.compile(r'(?i)\b[A-Z]:[\\/]+Users[\\/]+[^\\/\s"\'<>|:]+'), r'C:\\Users\\<user>'),
    (re.compile(r'(?i)(?<![\w])/Users/[^/\s"\'<>|:]+'), '/Users/<user>'),
    (re.compile(r'(?i)\b(token|key|secret|password|pwd|auth)=[^\s&"\'<>]+'), r'\1=<hidden>'),
    (re.compile(r'[\w.+-]+@[\w-]+(?:\.[\w-]+)+'), '<email>'),
    (re.compile(r'\b(?!127\.0\.0\.1\b)(?:\d{1,3}\.){3}\d{1,3}\b'), '<ip>'),
    (re.compile(r'\b(?:[0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2}\b'), '<mac>'),
    (re.compile(r'\b[0-9A-Fa-f]{8}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{12}\b'), '<id>'),
    (re.compile(r'\b7656\d{13}\b'), '<steam-id>'),
    (re.compile(r'(?i)\b(?:serial|sn)[ =:]+[A-Za-z0-9._-]{4,}'), 'serial=<hidden>'),
)
# folder names may contain spaces ("My Games"), so the middle parts of a path run to the next slash; the last part ends at a space
_DRIVE_PATH = re.compile(r'(?i)\b[A-Z]:[\\/](?:[^\\/\n"\'<>|*?:]+[\\/])*[^\\/\s"\'<>|*?:]*')


def machine_names(base=None):
    """The values that identify this machine and person: user name, computer name, home and install folders."""
    names = set()
    for value in (getpass.getuser(), os.environ.get('USERNAME'), os.environ.get('USER'), os.environ.get('COMPUTERNAME'), platform.node()):
        if value and len(value) >= MIN_NAME:
            names.add(value)
    folders = {str(Path.home())}
    if base:
        folders.add(str(base))
    return sorted(names, key=len, reverse=True), sorted((f for f in folders if f), key=len, reverse=True)


def _basename(path):
    cleaned = path.rstrip('\\/').replace('\\', '/')
    return cleaned.rsplit('/', 1)[-1]


def scrub(text, base=None, names=None, folders=None):
    """The text with everything that could identify the person or machine replaced by a neutral placeholder."""
    if names is None or folders is None:
        auto_names, auto_folders = machine_names(base)
        names = auto_names if names is None else names
        folders = auto_folders if folders is None else folders
    for folder in folders:                                  # the install and home folders first, so spaces in them do not split a path
        for form in {folder, folder.replace('\\', '/'), folder.replace('/', '\\')}:
            text = re.sub(re.escape(form), '<app>' if base and form.lower() == str(base).lower() else '<home>', text, flags=re.I)
    for name in names:
        text = re.sub(re.escape(name), '<name>', text, flags=re.I)
    for pattern, replacement in _PATTERNS:
        text = pattern.sub(replacement, text)
    # any other drive path keeps only its last part: the folder layout of someone's disks is not ours to read
    return _DRIVE_PATH.sub(lambda m: '<path>/' + _basename(m.group(0)) if _basename(m.group(0)) else '<path>', text)


def tail(path, lines=TAIL_LINES):
    try:
        with open(path, 'r', encoding='utf-8', errors='replace') as handle:
            return ''.join(handle.readlines()[-lines:])
    except OSError:
        return '(not found)\n'


def settings_lines(settings):
    """The settings as plain 'name: value' lines; values that are folder or file paths are reduced to their last part by scrub()."""
    return '\n'.join(f'{key}: {settings[key]}' for key in sorted(settings))


def build_report(version, base, settings, notes=''):
    """The whole report as one scrubbed text. 'notes' is anything else the app wants to add (for example the last status message)."""
    base = Path(base)
    parts = [
        f'AIRSTINT {version} diagnostics (anonymous: no user name, computer name, folders, addresses or identifiers)',
        f'Windows: {platform.platform()}',
        f'Python: {platform.python_version()} ({"packaged exe" if getattr(__import__("sys"), "frozen", False) else "from source"})',
        '', '== Settings ==', settings_lines(settings),
    ]
    if notes:
        parts += ['', '== Notes ==', notes]
    for name in LOG_NAMES:
        parts += ['', f'== {name} (last {TAIL_LINES} lines) ==', tail(base / name).rstrip('\n')]
    return scrub('\n'.join(parts) + '\n', base=base)
