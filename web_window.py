"""The window of the web UI: an Edge WebView2 window showing the page that web_ui.py serves.

Run by the launcher as `AIRSTINT.exe --webview <url> [state file]` (or `python web_window.py <url> [state file]` from source). It is its own process
because Tk owns the launcher's main thread, and a web window needs one too.

The window has no Windows title bar: the page draws its own (minimize, maximize and close buttons, and it is the place to drag the window by), so the
app is one window, not a window inside a window. The frame is only half removed (the caption goes, the sizing border stays), so the edges still
resize, the window still snaps to the screen sides and Windows still animates it. Its size, place and maximized state are kept in the state file
and used the next time it opens (1280 x 720 the first time).
"""
import ctypes
import json
import os
import sys
import threading
from ctypes import wintypes

DEFAULT_SIZE = (1280, 720)
MIN_SIZE = (960, 580)
GWL_STYLE = -16
WS_CAPTION, WS_THICKFRAME, WS_SYSMENU, WS_MINIMIZEBOX, WS_MAXIMIZEBOX = 0x00C00000, 0x00040000, 0x00080000, 0x00020000, 0x00010000
SWP_FLAGS = 0x0001 | 0x0002 | 0x0004 | 0x0010 | 0x0020          # no size, no move, no z-order, no activate, frame changed
SW_SHOWMAXIMIZED = 3


class _Placement(ctypes.Structure):
    _fields_ = [('length', wintypes.UINT), ('flags', wintypes.UINT), ('showCmd', wintypes.UINT), ('ptMin', wintypes.POINT), ('ptMax', wintypes.POINT),
                ('rcNormal', wintypes.RECT)]


# ------------------------------------------------------------------------------------------------- what is remembered
def load_state(path):
    """{'x', 'y', 'width', 'height', 'maximized'} from the state file, or {} when there is none or it is not usable."""
    try:
        with open(path, encoding='utf-8') as handle:
            data = json.load(handle)
        width, height = int(data['width']), int(data['height'])
        if not (MIN_SIZE[0] <= width <= 10000 and MIN_SIZE[1] <= height <= 10000):
            return {}
        out = {'width': width, 'height': height, 'maximized': bool(data.get('maximized'))}
        if isinstance(data.get('x'), int) and isinstance(data.get('y'), int):
            out.update(x=data['x'], y=data['y'])
        return out
    except (OSError, ValueError, KeyError, TypeError):
        return {}


def save_state(path, state):
    try:
        temporary = f'{path}.tmp'
        with open(temporary, 'w', encoding='utf-8') as handle:
            json.dump(state, handle)
        os.replace(temporary, path)
    except OSError:
        pass                                                  # not being able to remember the size is not worth a message


class Api:
    """What the page can ask of its window (the buttons in its own title bar). Names that start with an underscore are not offered to the page."""

    def __init__(self):
        self._window = None

    def minimize(self):
        self._window.minimize()

    def toggle_maximize(self):
        self._window.restore() if _placement(self._window)[1] else self._window.maximize()

    def close(self):
        self._window.destroy()

    def is_maximized(self):
        return _placement(self._window)[1]


def _hwnd(window):
    return window.native.Handle.ToInt32()


def _scale(hwnd):
    try:
        return ctypes.windll.user32.GetDpiForWindow(hwnd) / 96
    except (AttributeError, OSError):
        return 1.0


def _placement(window):
    """(restored rectangle in logical pixels (x, y, width, height), is maximized): where the window is when it is not maximized or minimized."""
    hwnd = _hwnd(window)
    wp = _Placement()
    wp.length = ctypes.sizeof(wp)
    ctypes.windll.user32.GetWindowPlacement(hwnd, ctypes.byref(wp))
    s = _scale(hwnd)
    r = wp.rcNormal
    return (round(r.left / s), round(r.top / s), round((r.right - r.left) / s), round((r.bottom - r.top) / s)), wp.showCmd == SW_SHOWMAXIMIZED


def _remove_caption(window):
    """No Windows title bar: the page has its own. The sizing border stays, so resizing, snapping and the open/close animations are still Windows'."""
    user32 = ctypes.windll.user32
    hwnd = _hwnd(window)
    style = user32.GetWindowLongW(hwnd, GWL_STYLE) & 0xFFFFFFFF
    style = (style & ~WS_CAPTION) | WS_THICKFRAME | WS_SYSMENU | WS_MINIMIZEBOX | WS_MAXIMIZEBOX
    user32.SetWindowLongW(hwnd, GWL_STYLE, ctypes.c_long(style - (1 << 32) if style >= 1 << 31 else style))
    user32.SetWindowPos(hwnd, 0, 0, 0, 0, 0, SWP_FLAGS)


def _on_screen(window):
    """False when the window is on no monitor any more (a screen was unplugged since the last time): the caller puts it back in view."""
    user32 = ctypes.windll.user32
    rect = wintypes.RECT()
    user32.GetWindowRect(_hwnd(window), ctypes.byref(rect))
    point = wintypes.POINT((rect.left + rect.right) // 2, rect.top + 20)
    return bool(user32.MonitorFromPoint(point, 0))             # 0: no monitor there


def main(url, state_file=None):
    if sys.stdout is None:                              # the windowed exe has no console
        sys.stdout = sys.stderr = open(os.devnull, 'w')
    import webview
    saved = load_state(state_file) if state_file else {}
    api = Api()
    marker = '&' if '?' in url else '?'
    window = webview.create_window('AIRSTINT', f'{url}{marker}win=1', js_api=api, width=saved.get('width', DEFAULT_SIZE[0]), height=saved.get('height', DEFAULT_SIZE[1]),
                                   x=saved.get('x'), y=saved.get('y'), min_size=MIN_SIZE, background_color='#050607', maximized=bool(saved.get('maximized')))
    api._window = window
    timer = [None]

    def remember(*_):
        if not state_file:
            return
        try:
            (x, y, width, height), maximized = _placement(window)
            if width >= MIN_SIZE[0] and height >= MIN_SIZE[1]:
                save_state(state_file, {'x': x, 'y': y, 'width': width, 'height': height, 'maximized': maximized})
        except Exception:
            pass

    def remember_soon(*_):                              # while it is being dragged or resized, once it has settled (so a crash still keeps it)
        if timer[0] is not None:
            timer[0].cancel()
        timer[0] = threading.Timer(0.8, remember)
        timer[0].daemon = True
        timer[0].start()

    def tell_page(*_):
        try:
            window.evaluate_js(f'window.setMaxState && setMaxState({str(_placement(window)[1]).lower()})')
        except Exception:
            pass

    def shown():
        _remove_caption(window)
        if not _on_screen(window):
            window.move(80, 80)

    def loaded():
        from System import Action

        def enable():                                   # the page's title bar (CSS app-region: drag) is then the window's own caption
            try:
                settings = window.native.webview.CoreWebView2.Settings
                if not settings.IsNonClientRegionSupportEnabled:
                    settings.IsNonClientRegionSupportEnabled = True
                    window.native.webview.CoreWebView2.Reload()      # the page is laid out again so its drag areas count (once; the next load finds it on)
            except Exception as error:
                print(f'Window: native dragging unavailable ({type(error).__name__}); the title bar uses the slower drag', flush=True)
        window.native.Invoke(Action(enable))
        tell_page()

    window.events.shown += shown
    window.events.loaded += loaded
    window.events.resized += remember_soon
    window.events.resized += tell_page
    window.events.moved += remember_soon
    window.events.maximized += tell_page
    window.events.restored += tell_page
    window.events.closing += remember
    import paths
    webview.start(gui='edgechromium', private_mode=False, storage_path=paths.data_dir('webview'))      # the page's own choices (log layout, capture rate...) are kept in the app folder
    return 0


if __name__ == '__main__':
    raise SystemExit(main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else None))
