"""Where AIRSTINT keeps its files: all of them in the app's own folder, so the app is portable.

`BASE` is the folder of AIRSTINT.exe (or the project folder when run from source, the parent of src). `DATA` is its `data` subfolder, which holds binding profiles, wheel part profiles,
the 3D wheel cache, the controller drawings and the learned rev limits. Nothing goes to %APPDATA%. A copy of the older %APPDATA%\\AIRSTINT
folder is made into `data` once (the old folder is left alone), so nothing is lost when moving to this version.
"""
import os
import shutil
import sys
from pathlib import Path

SOURCE_ROOT = Path(__file__).resolve().parent.parent      # the project folder (src's parent) when run from source
BASE = Path(sys.executable).resolve().parent if getattr(sys, 'frozen', False) else SOURCE_ROOT
RESOURCE = Path(getattr(sys, '_MEIPASS', None) or SOURCE_ROOT)      # where web/ and assets/ are: the bundle when frozen
DATA = BASE / 'data'


def steamvr_dir():
    """Folder with actions.json, the binding files and the vrmanifest: beside the exe in a release, else the project's steamvr folder."""
    return BASE if (BASE / 'actions.json').is_file() else BASE / 'steamvr'

_OLD = Path(os.environ.get('APPDATA') or os.path.expanduser('~')) / 'AIRSTINT'
_MARK = '.imported-from-appdata'
_done = False


def _import_old():
    """Copies the old %APPDATA%\\AIRSTINT folder into data once. Never raises."""
    global _done
    if _done:
        return
    _done = True
    try:
        if (DATA / _MARK).exists() or not _OLD.is_dir():
            return
        DATA.mkdir(parents=True, exist_ok=True)
        shutil.copytree(_OLD, DATA, dirs_exist_ok=True)
        (DATA / _MARK).write_text('copied once from the old %APPDATA%\\AIRSTINT folder', encoding='utf-8')
    except OSError:
        pass


def data_dir(*parts):
    """The data folder (or a path inside it), made ready for use. Falls back to a folder in %TEMP% when the app folder cannot be written."""
    _import_old()
    folder = DATA
    try:
        folder.mkdir(parents=True, exist_ok=True)
        probe = folder / '.write-test'
        probe.write_text('x')
        probe.unlink()
    except OSError:
        import tempfile
        folder = Path(tempfile.gettempdir()) / 'AIRSTINT-data'
    return str(folder.joinpath(*parts))
