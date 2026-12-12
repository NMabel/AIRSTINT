"""Keeps the user's wheel model loaded and drawn, off the main thread.

One WheelModel lives in the bridge (it feeds the VR wheel overlay) and one in the desktop launcher (it feeds the preview
on the Wheel page). configure() is cheap and may be called every frame: it only starts work when something changed.
Loading and drawing happen on a worker thread, so a big file never stalls the headset loop.
"""
import os
import threading

import mesh_import
import mesh_render
import rig as rigmod
import wheel_profile

PICTURE_SIZE = 1024
PREVIEW_SIZE = 272


class WheelModel:
    def __init__(self, picture_size=PICTURE_SIZE, renderer=None, loader=None, rig_cache=None):
        self.picture_size = picture_size
        self._rig_cache = rig_cache                  # folder where each model's rig is stored (None: scan every time, store nothing)
        self._render = renderer or mesh_render.render_mesh
        self._load = loader or mesh_import.load_model
        self._lock = threading.Lock()
        self._wake = threading.Event()
        self._want = ('', 'auto', False, 0.0)        # path, axis, flip, roll
        self._have = None                            # what the picture on show was made from
        self._mesh_path = None
        self._mesh = None
        self.picture = None                          # full size RGBA, or None for the built-in wheel
        self.fitted = None                           # the fitted Mesh (for the 3D stereo wheel), or None
        self.preview = None                          # small RGBA for the panel card
        self.rig = None                              # the wheel's working parts (see rig.py) with the person's profile applied, or None
        self.rig_rev = 0                             # counts changes to the rig alone (a profile edit); `rev` counts a new picture
        self._scanned, self._saved, self._path = None, {}, ''     # the rig as scanned, the profile changes, the model file they belong to
        self.real_diameter = None                    # metres, at the size the file was made at (None for the built-in wheel)
        self.name = ''
        self.detail = ''
        self.error = ''
        self.busy = False
        self.rev = 0                                 # bumps whenever picture/preview/status changed
        self._views, self._viewing = {}, set()      # the model seen from the side, back and top (drawn when asked for), and the ones being drawn
        self._stop = False
        self._thread = threading.Thread(target=self._run, name='airstint-wheel-model', daemon=True)
        self._thread.start()

    def configure(self, path, axis='auto', flip=False, roll=0.0):
        want = (str(path or ''), axis if axis in mesh_import.SPIN_AXES else 'auto', bool(flip), float(roll))
        with self._lock:
            if want == self._want:
                return
            self._want = want
            self.busy = bool(want[0])
        self._wake.set()

    def status(self):
        """(headline, detail, is_error) for the panel card."""
        with self._lock:
            if self.error:
                return self.name or 'Wheel model', self.error, True
            if self.busy:
                return self.name or 'Wheel model', 'Loading...', False
            if self.picture is None:
                return 'Built-in wheel', 'Choose your own .glb or .obj', False
            return self.name, self.detail, False

    def edit_control(self, control_id, name=None, type=None, numbers=None, motion=None, reset=False):
        """Changes one control's profile (name, type, Windows button numbers, tuned movement: `motion` replaces it, {} clears it) and saves it. `reset` goes back to the preset/scan.
        Returns the new rig, or None if there is no model or no such control."""
        with self._lock:
            scanned, fitted, path, saved, shown = self._scanned, self.fitted, self._path, dict(self._saved), self.name
            if scanned is None or self.rig is None or control_id not in {c['id'] for c in scanned['controls']}:
                return None
        entry = dict(saved.get(control_id) or {})
        if reset:
            entry = {}
        if name is not None:
            entry['name'] = str(name).strip() or None
        if type is not None and type in wheel_profile.TYPES:
            entry['type'] = type
        if numbers is not None:
            entry['numbers'] = dict(numbers)
        if motion is not None:
            if motion:
                entry['motion'] = dict(motion)
            else:
                entry.pop('motion', None)
        entry = {k: v for k, v in entry.items() if v is not None}
        if entry:
            saved[control_id] = entry
        else:
            saved.pop(control_id, None)
        wheel_profile.save(path, saved)
        new = wheel_profile.apply(scanned, fitted, shown, saved)
        with self._lock:
            if self._path != path:                  # another model was loaded meanwhile
                return None
            self._saved, self.rig = saved, new
            self.rig_rev += 1
        return new

    ORBIT_STEP = 5                                   # degrees: a drag draws a new picture every step, not every pixel
    ORBIT_KEEP = 90                                  # pictures kept for the model on show
    ORBIT_BUSY = 2                                   # drawings at once; a drag asks for many, the newest wins

    def view_picture(self, view):
        """The model seen from 'front', 'side', 'back' or 'top' (a small picture), or None while that view is being drawn."""
        if view not in mesh_render.VIEW_ANGLES:
            return self.preview
        return self.orbit_picture(*mesh_render.VIEW_ANGLES[view])

    def orbit_picture(self, yaw, pitch):
        """The model turned by `yaw` and `pitch` degrees (a small picture). The first ask for an angle starts drawing it on a worker thread and
        gives the nearest picture already drawn meanwhile (or None); the front picture is always ready."""
        step = self.ORBIT_STEP
        key = (round(yaw / step) * step % 360, max(-90, min(90, round(pitch / step) * step)))
        if key == (0, 0):
            return self.preview
        with self._lock:
            fitted = self.fitted
            if fitted is None:
                return None
            full = (id(fitted),) + key
            got = self._views.get(full)
            if got is not None:
                self._last_view = (id(fitted), got)
                return got
            if full not in self._viewing and len(self._viewing) < self.ORBIT_BUSY:
                self._viewing.add(full)
                threading.Thread(target=self._draw_view, args=(fitted, key, full), name='airstint-wheel-view', daemon=True).start()
            last = getattr(self, '_last_view', None)
            return last[1] if last and last[0] == id(fitted) else None

    def _draw_view(self, fitted, angles, key):
        small = None
        try:
            picture, _ = self._render(mesh_render.rotated(fitted, *angles), 512)
            small = picture.resize((PREVIEW_SIZE, PREVIEW_SIZE))
        except Exception:
            pass
        with self._lock:
            self._viewing.discard(key)
            if small is not None:
                kept = {k: v for k, v in self._views.items() if k[0] == key[0]}
                while len(kept) >= self.ORBIT_KEEP:
                    kept.pop(next(iter(kept)))
                kept[key] = small
                self._views = kept
            self.rev += 1

    def close(self):
        self._stop = True
        self._wake.set()

    def _publish(self, **fields):
        with self._lock:
            for key, value in fields.items():
                setattr(self, key, value)
            self.rev += 1

    def _run(self):
        while True:
            self._wake.wait()
            self._wake.clear()
            if self._stop:
                return
            with self._lock:
                want = self._want
            if want == self._have:
                self._publish(busy=False)
                continue
            path, axis, flip, roll = want
            if not path:
                self._mesh, self._mesh_path, self._have = None, None, want
                self._publish(picture=None, fitted=None, preview=None, rig=None, real_diameter=None, name='', detail='', error='', busy=False)
                continue
            try:
                if path != self._mesh_path:
                    self._mesh = self._load(path)
                    self._mesh_path = path
                fitted = mesh_import.fit(self._mesh, axis, flip, roll)
                picture, backend = self._render(fitted, self.picture_size)
                preview = picture.resize((PREVIEW_SIZE, PREVIEW_SIZE))
                scanned = rigmod.load_or_scan(path, fitted, self._rig_cache)
                saved = wheel_profile.load(path)
                wheel_rig = wheel_profile.apply(scanned, fitted, os.path.basename(path), saved)
                detail = f'{round(fitted.real_diameter * 100)} cm wide, {self._mesh.triangles:,} triangles'
                if backend == 'soft':
                    detail += ' (software preview)'
                self._have = want
                self._publish(picture=picture, fitted=fitted, preview=preview, name=os.path.basename(path), detail=detail, error='', busy=False,
                              real_diameter=fitted.real_diameter, rig=wheel_rig, _scanned=scanned, _saved=saved, _path=path)
            except mesh_import.MeshError as error:
                self._mesh, self._mesh_path, self._have = None, None, want
                self._publish(picture=None, fitted=None, preview=None, rig=None, real_diameter=None, name=os.path.basename(path), detail='', error=str(error), busy=False)
            except Exception as error:      # never let a bad file take the app down
                self._mesh, self._mesh_path, self._have = None, None, want
                self._publish(picture=None, fitted=None, preview=None, rig=None, real_diameter=None, name=os.path.basename(path), detail='',
                              error=f'could not draw the model ({type(error).__name__})', busy=False)
            if self._want != want:
                self._wake.set()
