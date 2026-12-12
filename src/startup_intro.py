"""Optional, nonblocking AIRStint intro for the desktop launcher only."""
import math
import ctypes
import json
import os
from pathlib import Path
import sys
import time
import tkinter as tk


def set_brand_icon(root, asset_dir=None):
    """Use the bundled Windows icon, including for the restored control panel."""
    folder = Path(asset_dir) if asset_dir is not None else (
        Path(getattr(sys, '_MEIPASS', None) or Path(__file__).resolve().parent.parent)
        / 'assets' / 'branding' / 'airstint')
    try:
        icon = folder / 'app.ico'
        if icon.is_file():
            root.iconbitmap(default=str(icon))
    except Exception:
        # A missing/unsupported icon is cosmetic and must not block startup.
        pass


class ScopedTimerResolution:
    """Request 1 ms Windows timers only while the 120 Hz splash is active."""
    def __init__(self):
        self.active = False

    def start(self):
        if sys.platform == 'win32' and not self.active:
            try:
                self.active = ctypes.windll.winmm.timeBeginPeriod(1) == 0
            except (AttributeError, OSError):
                pass

    def close(self):
        if self.active:
            self.active = False
            ctypes.windll.winmm.timeEndPeriod(1)


class StartupIntro:
    """One Tk-owned splash and at most one pending animation callback."""

    SIZE = (640, 360)
    FRAME_RATE = 120

    def __init__(self, root, on_close, render_frame, duration=3.0, *,
                 clock=time.perf_counter, tk_module=tk, photo_factory=None,
                 asset_dir=None):
        self.root = root
        self.on_close = on_close
        self.render_frame = render_frame
        self.duration = duration
        self.clock = clock
        self.tk = tk_module
        self.photo_factory = photo_factory
        self.asset_dir = asset_dir
        self.window = None
        self.photo = None
        self.label = None
        self._after_id = None
        self._started = None
        self._finished = False
        self._timer = ScopedTimerResolution()
        self._next_frame = 1
        self.presented_at = []
        self.render_ms = []
        self.end_elapsed = None
        self.report = None

    def start(self):
        if self._started is not None or self._finished:
            return
        if self.photo_factory is None:
            from PIL import ImageTk
            self.photo_factory = ImageTk.PhotoImage
        # Warm the visible hold frame so assets load before the timer starts.
        # At t=0 the renderer can skip loading sprites because they are hidden.
        self.render_frame(1.6, size=self.SIZE, asset_dir=self.asset_dir)
        first_frame = self.render_frame(0.0, size=self.SIZE,
                                        asset_dir=self.asset_dir)
        window = self.window = self.tk.Toplevel(self.root)
        window.withdraw()
        window.title('AIRSTINT')
        window.overrideredirect(True)
        # Toplevel(root) provides Tk ownership. transient(root) would also
        # withdraw this window while the main panel is withdrawn on Windows.
        window.resizable(False, False)
        width, height = self.SIZE
        x = max(0, (window.winfo_screenwidth() - width) // 2)
        y = max(0, (window.winfo_screenheight() - height) // 2)
        window.geometry(f'{width}x{height}+{x}+{y}')
        self.photo = self.photo_factory(first_frame, master=window)
        self.label = self.tk.Label(window, image=self.photo, borderwidth=0,
                                  highlightthickness=0)
        self.label.pack(fill='both', expand=True)
        close = self.tk.Button(window, text='\u00d7', command=self.close_application,
                               font=('Segoe UI', 16), foreground='#c5d4d8',
                               background='#080A0E', activeforeground='white',
                               activebackground='#262a32', borderwidth=0,
                               highlightthickness=0, takefocus=False,
                               cursor='hand2')
        close.place(relx=1.0, x=-10, y=8, anchor='ne', width=28, height=28)
        # Button class bindings run before the toplevel click binding.
        # Ignore the close button here so it keeps its own close semantics.
        window.bind('<Button-1>', lambda event: self.skip()
                    if event.widget is not close else None)
        window.bind('<Escape>', self.skip)
        window.bind('<space>', self.skip)
        window.protocol('WM_DELETE_WINDOW', self.close_application)
        self._timer.start()
        window.deiconify()
        self._started = self.clock()
        self.presented_at.append(0.0)
        self._schedule_next()

    def _schedule_next(self):
        if self._finished or self._after_id is not None:
            return
        remaining = self.duration - (self.clock() - self._started)
        if remaining <= 0:
            self.finish()
            return
        # Absolute frame deadlines avoid adding rendering time to every period.
        elapsed = self.clock() - self._started
        self._next_frame = max(self._next_frame, math.floor(elapsed*self.FRAME_RATE)+1)
        deadline = min(self.duration, self._next_frame/self.FRAME_RATE)
        delay = max(1, math.ceil((deadline-elapsed)*1000))
        self._after_id = self.root.after(delay, self._tick)

    def _tick(self):
        self._after_id = None
        if self._finished:
            return
        elapsed = self.clock() - self._started
        if elapsed >= self.duration:
            self.finish()
            return
        try:
            frame = self.render_frame(elapsed, size=self.SIZE,
                                      asset_dir=self.asset_dir)
            self.photo.paste(frame)
            presented = self.clock() - self._started
            self.presented_at.append(presented)
            self.render_ms.append(max(0, (presented-elapsed)*1000))
            self._next_frame += 1
            self._schedule_next()
        except Exception:
            # Branding must never prevent the control panel from opening.
            self.finish()

    def skip(self, event=None):
        self.finish()
        return 'break'

    def finish(self, *, reveal=True):
        if self._finished:
            return False
        self._finished = True
        self.end_elapsed = self.clock()-self._started if self._started is not None else None
        self._timer.close()
        if self._after_id is not None:
            try:
                self.root.after_cancel(self._after_id)
            except tk.TclError:
                pass
            self._after_id = None
        if self.window is not None:
            try:
                self.window.destroy()
            except tk.TclError:
                pass
        self.photo = None
        self._write_report(reveal)
        close_renderer = getattr(self.render_frame, 'close', None)
        if close_renderer is not None:
            close_renderer()
        if reveal:
            try:
                self.root.deiconify()
            except tk.TclError:
                pass
        return True

    def _write_report(self, reveal):
        """Opt-in evidence from the real EXE; no log file in normal startup."""
        samples=self.presented_at
        intervals=[(b-a)*1000 for a,b in zip(samples,samples[1:])]
        ordered=sorted(intervals)
        self.report={
            'symbol':'approved-four-finger-driver', 'palette':'obsidian',
            'target_fps':self.FRAME_RATE, 'duration_seconds':self.duration,
            'render_mode':getattr(self.render_frame, 'kind', 'live-renderer'),
            'sequence_manifest':{k:v for k,v in getattr(self.render_frame,'manifest',{}).items() if k!='frames'},
            'elapsed_seconds':self.end_elapsed, 'presented_frames':len(samples),
            'callback_fps':(len(samples)-1)/(samples[-1]-samples[0]) if len(samples)>1 else 0,
            'p95_frame_interval_ms':ordered[min(len(ordered)-1,int(len(ordered)*.95))] if ordered else None,
            'max_render_upload_ms':max(self.render_ms,default=0),
            'completed':bool(reveal and self.end_elapsed is not None and self.end_elapsed>=self.duration),
            'timer_resolution_released':not self._timer.active,
            'frozen':bool(getattr(sys,'frozen',False)),
            'renderer_file':getattr(sys.modules.get('brand_motion'),'__file__',None),
            'presented_at':samples,
        }
        destination=os.environ.get('AIRSTINT_STARTUP_REPORT')
        if destination:
            try:
                Path(destination).write_text(json.dumps(self.report,indent=2)+'\n',encoding='utf-8')
            except OSError:
                pass

    def close_application(self):
        if self.finish(reveal=False):
            try:
                self.on_close()
            except Exception:
                # A failed close handler must not leave a hidden Tk process.
                self.root.destroy()


def show_startup_intro(root, on_close, *, skip=False):
    """Show optional branding; unavailable renderer/assets simply reveal root."""
    set_brand_icon(root)
    intro = None
    if not skip:
        try:
            from brand_motion import DURATION, render_frame
            import brand_motion
            if hasattr(brand_motion, 'prepare_playback'):
                render_frame = brand_motion.prepare_playback()
            intro = StartupIntro(root, on_close, render_frame, DURATION)
            intro.start()
            return intro
        except Exception:
            if intro is not None:
                intro.finish()
                return None
    root.deiconify()
    return None
