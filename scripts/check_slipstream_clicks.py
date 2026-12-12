"""Click-through check for the Slipstream window: drives the real airstint_ui.PanelHost (the Tk canvas the window uses) with real Tk mouse
events, in-process and off-screen, and saves exactly what the canvas was given to draw after each step. Nothing on the desktop is clicked or captured.

Run:  .build/venv/Scripts/python.exe check_slipstream_clicks.py [output folder]
"""
import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parent.parent / 'src'))
import sys
import tempfile
import time
from pathlib import Path
import tkinter as tk

import carbon_dashboard as cd
import panel_ui
from PIL import Image

import airstint_ui
import slipstream_ui as su

OUT = str(Path(sys.argv[1] if len(sys.argv) > 1 else tempfile.mkdtemp(prefix='slipstream-clicks-'))) + '/'


class FakeApp:
    gpu_window = False
    closing = False

    def __init__(self, root):
        self.root = root
        self.vars = {'desktop_layout': tk.StringVar(master=root, value='slipstream')}
        self.status = tk.StringVar(master=root)
        self.dashboard_settings = {}
        self.ui = panel_ui.new_ui()
        self.settings = cd.default_model()['s']
        self.log = []
        self.holder = None                                # a real WheelModel once the check loads one

    def panel_model(self, hovered=None, pressed=None):
        self.ui['feel_base'] = self.ui.get('feel_base') or {k: self.settings.get(k) for k in panel_ui.FEEL_KEYS}
        extra = {}
        if self.holder is not None and self.holder.preview is not None:
            extra = dict(model_preview=self.holder.preview, model_status=self.holder.status(), model_controls=0, model_diameter=self.holder.real_diameter,
                         model_view=self.holder.orbit_picture(*(self.ui.get('orbit') or (0, 0))) if self.ui.get('page') == 'wheel' else None)
        return cd.default_model(s=self.settings, ui=dict(self.ui), hovered=hovered, pressed=pressed, run=True, tracking=(True, True),
                                angle=25., throttle=.4, brake=.1, game_buttons=[1, 5], **extra)

    def panel_action(self, action):
        self.log.append(action)
        if action == 'feel:revert':
            import launcher
            launcher.App.revert_feel(self)           # the launcher's own Revert
            return
        if action == 'welcome_open':
            panel_ui.apply_ui(self.ui, 'welcome:0')           # the launcher's own handling
            return
        if action == 'welcome_finish':
            self.ui.pop('welcome_step', None)
            return
        if action.startswith('palette:go:'):
            import slipstream_palette
            slipstream_palette.run(self.panel_action, self.ui, int(action[11:]))
            return
        if panel_ui.apply_ui(self.ui, action):
            return
        changes = panel_ui.reduce(self.settings, action)
        self.settings.update(changes)


_shown = {}
_real = airstint_ui.ImageTk.PhotoImage


def _recording(image=None, *a, **k):
    if image is not None:
        _shown['image'] = image.copy()               # exactly what the canvas is given to draw
    return _real(image, *a, **k)


airstint_ui.ImageTk.PhotoImage = _recording
root = tk.Tk()
root.geometry('1600x900+-4000+-4000')
root.title('AIRSTINT harness')
app = FakeApp(root)
host = airstint_ui.PanelHost(app, root)


def pump(n=12):
    for _ in range(n):
        root.update()
        time.sleep(.02)


def click(px, py):
    """A click at a point of the 1600 x 900 Slipstream surface, as real Tk mouse events on the canvas."""
    x, y = int(host.origin[0] + px * host.scale), int(host.origin[1] + py * host.scale)
    host.widget.event_generate('<Motion>', x=x, y=y)
    pump(4)
    host.widget.event_generate('<ButtonPress-1>', x=x, y=y)
    pump(2)
    host.widget.event_generate('<ButtonRelease-1>', x=x, y=y)
    pump(8)


def click_action(action):
    """Find the key that sends `action` on the page now showing, and click its middle."""
    for hit in host.hits:
        if hit[4] == action:
            click((hit[0] + hit[2]) / 2, (hit[1] + hit[3]) / 2)
            return True
    return False


def shot(name):
    pump(10)
    host.signature = None                           # force a fresh draw so the capture is the page as it is now
    pump(10)
    _shown['image'].convert('RGB').save(OUT + f'{name}.png')


pump(30)
assert host.mode == 'canvas' and host.renderer is su, (host.mode, host.renderer)
steps = (('wheel', 'nav:wheel'), ('feel', 'nav:feel'), ('buttons', 'nav:buttons'), ('setup', 'nav:setup'), ('drive', 'nav:drive'))
for name, action in steps:
    ok = click_action(action)
    print(f'{action:14s} clicked={ok} page now={app.ui["page"]}')
    shot('page_' + name)
# deeper: Feel -> change the curve -> Revert; Controls tabs; Wheel size preset
click_action('nav:feel')
before = app.settings['steer_curve']
print('curve before', before, 'clicked soft', click_action('set:steer_curve:soft'), 'now', app.settings['steer_curve'])
shot('feel_changed')
print('revert clicked', click_action('feel:revert'), 'curve now', app.settings['steer_curve'], 'log tail', app.log[-3:])
shot('feel_reverted')
click_action('nav:buttons')
for tab in ('asg:tunetab:general', 'asg:tunetab:fingers', 'asg:sub:hold', 'asg:sub:assign'):
    print(tab, click_action(tab), app.ui.get('sub'), app.ui.get('tune_tab'))
    shot('controls_' + tab.split(':')[-1])
click_action('profiles:0')
print('profiles view', app.ui.get('profiles_view'))
shot('profiles')
click_action('nav:wheel')
print('road preset', click_action('set:wheel_width:0.37'), app.settings['wheel_width'])
shot('wheel_road')
def press(keysym, char='', ctrl=False):
    """A real key press on the window (Ctrl held when asked)."""
    host.widget.focus_force()
    pump(2)
    host.widget.event_generate('<Key>', keysym=keysym, state=4 if ctrl else 0)
    pump(4)


def type_text(text):
    host.widget.focus_force()
    for ch in text:
        host.widget.event_generate('<Key>', keysym='space' if ch == ' ' else ch)
        pump(2)


# the command palette, with real key events: Ctrl K, type, Enter
press('k', ctrl=True)
print('palette open', 'palette' in app.ui)
type_text('road 37')
shot('palette_typed')
press('Return')
print('palette ran: wheel width', app.settings['wheel_width'], 'palette closed', 'palette' not in app.ui)
press('k', ctrl=True)
type_text('feel')
press('Return')
print('palette went to', app.ui['page'])
press('k', ctrl=True)
press('Escape')
print('Escape closes it', 'palette' not in app.ui)
click_action('palette:open')
print('Search key opens it', 'palette' in app.ui)
click_action('palette:close')
print('clicking outside closes it', 'palette' not in app.ui)
# first-time setup, step by step
click_action('nav:setup')
click_action('welcome_open')
for step in range(5):
    print('welcome step', app.ui.get('welcome_step'))
    shot(f'welcome_{step}')
    click_action('welcome_finish' if step == 4 else f'welcome:{step + 1}')

# the preview (flask key): pretend a lost hand and paused output, then end it
click_action('nav:drive')
print('flask opens the preview', click_action('demo:open'), 'demo' in app.ui)
click_action('demo:paused')
click_action('demo:right')
shot('preview')
print('preview toggles', app.ui['demo']['paused'], app.ui['demo']['right'], '| real settings untouched:', app.settings['wheel_width'])
click_action('demo:close')
print('End preview', 'demo' not in app.ui)
# a real model on the Wheel page: drag to turn it, scroll to zoom, a view key as a preset
import os
import tempfile
os.environ.setdefault('AIRSTINT_NO_PICTURES', '1')
import wheel_model
from test_mesh_import import make_glb, ring_triangles, write
glb = write(tempfile.mkdtemp(), 'ring.glb', make_glb(*ring_triangles()))
app.holder = wheel_model.WheelModel()
app.holder.configure(glb)
end = time.monotonic() + 30
while time.monotonic() < end and (app.holder.preview is None or app.holder.busy):
    time.sleep(.05)
click_action('nav:wheel')
pump(10)
area = next(h for h in host.hits if h[4] == 'orbit:drag')
cx, cy = int(host.origin[0] + (area[0] + area[2]) / 2 * host.scale), int(host.origin[1] + (area[1] + area[3]) / 2 * host.scale)
print('drag area found', area[:4])
host.widget.event_generate('<Motion>', x=cx, y=cy)
host.widget.event_generate('<ButtonPress-1>', x=cx, y=cy)
pump(3)
for step in range(1, 9):
    host.widget.event_generate('<Motion>', x=cx + step * 14, y=cy + step * 4, state=0x100)      # the left button is down
    pump(3)
host.widget.event_generate('<ButtonRelease-1>', x=cx + 8 * 14, y=cy + 8 * 4)
pump(8)
print('after the drag: orbit', [round(v, 1) for v in app.ui['orbit']], 'view', app.ui['wview'])
time.sleep(.5)
shot('orbit_dragged')
host.widget.event_generate('<MouseWheel>', x=cx, y=cy, delta=120)
host.widget.event_generate('<MouseWheel>', x=cx, y=cy, delta=120)
pump(6)
print('after two scroll ticks up: zoom', app.ui['zoom'])
host.widget.event_generate('<MouseWheel>', x=cx, y=cy, delta=-120)
pump(4)
print('after one tick down: zoom', app.ui['zoom'])
print('side preset', click_action('wview:side'), app.ui['orbit'], app.ui['zoom'])
time.sleep(.5)
shot('orbit_side')
app.holder.close()
root.destroy()
print('done')
