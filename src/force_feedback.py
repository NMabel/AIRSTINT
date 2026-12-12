"""HIDMaestro canonical HID PID effect evaluation and bounded SteamVR haptics."""
import math
import json
import struct
import time


class ForceFeedback:
    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self.effects = {}
        self.gain = 1.0
        self.enabled = True
        self.paused = False
        self.last_seen = -math.inf
        self.reports = 0
        self.unsupported = set()
        self.bad_reports = 0
        self.pending = {}
        self.resolved_updates = 0

    @staticmethod
    def parameters(rid, data):
        if rid == 0x15:
            return (1,), {'magnitude': struct.unpack_from('<h', data, 1)[0]/10000}
        if rid == 0x14:
            mag, offset, phase, period = struct.unpack_from('<HhHI', data, 1)
            return (3,4,5,6,7), dict(magnitude=mag/10000, offset=offset/10000, phase=phase*2*math.pi/36000, period=max(.001, period/1000))
        if rid == 0x16:
            start, end = struct.unpack_from('<hh', data, 1)
            return (2,), dict(start=start/10000, end=end/10000)
        raise ValueError('unsupported parameter report')

    def apply_pending(self, effect):
        # pid.dll can send parameter EBI=0 before the next Set Effect or Start
        # identifies its target. Do not guess the previous/current effect.
        for rid, (kinds, fields) in list(self.pending.items()):
            if effect['type'] in kinds:
                effect.update(fields)
                del self.pending[rid]
                self.resolved_updates += 1

    def heartbeat(self):
        self.last_seen = self.clock()

    def report(self, rid, data, source='HidOutput'):
        if source != 'HidOutput':
            return  # Feature 0x11 creates storage; it is not Set Effect.
        self.reports += 1
        try:
            if rid == 0x1C:
                op = data[0]
                if op == 1: self.enabled = True
                elif op == 2: self.enabled = False
                elif op == 3:
                    for e in self.effects.values(): e['playing'] = False
                    self.pending.clear()
                elif op == 4:
                    self.effects.clear(); self.gain = 1.; self.paused = False
                    self.pending.clear()
                elif op == 5: self.paused = True
                elif op == 6: self.paused = False
                return
            if rid == 0x1D:
                self.gain = data[0] / 255
                return
            if rid in (0x12, 0x13, 0x17, 0x18, 0x1E):
                self.unsupported.add(rid)
                return
            index = data[0]
            if index == 0 and rid in (0x14, 0x15, 0x16):
                self.pending[rid] = self.parameters(rid, data)
                return
            if not 1 <= index <= 40: return
            if rid == 0x1B:
                self.effects.pop(index, None)
                return
            e = self.effects.setdefault(index, {'playing': False, 'type': 0, 'gain': 1., 'direction': 1., 'duration': 0x7fff})
            if rid == 0x11:
                if len(data) < 19: raise ValueError('short Set Effect')
                e.update(type=data[1], duration=struct.unpack_from('<H', data, 2)[0], gain=data[10]/255)
                # Direction Enabled follows two Axes Enable bits. Logical 0..32767 maps to 0..360 degrees.
                # DirectInput polar north is -Y; east (90 degrees) is the
                # steering X component. cos() wrongly nearly erased F1's force.
                e['direction'] = math.sin(struct.unpack_from('<H', data, 13)[0] * 2*math.pi/32767) if data[12] & 4 else 1.
                self.apply_pending(e)
            elif rid in (0x14, 0x15, 0x16):
                _, fields = self.parameters(rid, data)
                e.update(fields)
            elif rid == 0x1A:
                op, loops = data[1:3]
                if op == 2:
                    for other in self.effects.values(): other['playing'] = False
                if op in (1, 2):
                    self.apply_pending(e)
                    e.update(playing=True, started=self.clock(), loops=max(1, loops))
                elif op == 3: e['playing'] = False
        except (IndexError, ValueError, struct.error):
            self.bad_reports += 1

    def force(self):
        if not self.enabled or self.paused or self.clock()-self.last_seen > .5: return 0.
        total = 0.
        for e in self.effects.values():
            if not e['playing']: continue
            elapsed = self.clock()-e.get('started', self.clock())
            duration = e['duration']/1000
            if e['duration'] not in (0x7fff, 0xffff) and elapsed >= duration*e.get('loops', 1): continue
            kind = e['type']
            if kind == 1: force = e.get('magnitude', 0.)
            elif kind == 2:
                t = min(1., elapsed/max(.001, duration))
                force = e.get('start', 0.)*(1-t)+e.get('end', 0.)*t
            elif 3 <= kind <= 7:
                phase = elapsed/e.get('period', 1.)+e.get('phase', 0.)/(2*math.pi)
                phase %= 1.
                wave = {3: 1. if phase < .5 else -1., 4: math.sin(phase*2*math.pi), 5: 1-4*abs(phase-.5), 6: 2*phase-1, 7: 1-2*phase}[kind]
                force = e.get('offset', 0.)+e.get('magnitude', 0.)*wave
            else:
                self.unsupported.add(('effect', kind))
                continue
            total += force*e['gain']*e['direction']
        return max(-1., min(1., total*self.gain))


class Haptics:
    def __init__(self, vr, gain=.25, clock=time.monotonic):
        self.api = vr.VRInput()
        self.handles = [self.api.getActionHandle('/actions/racing/out/'+side+'_haptic') for side in ('left', 'right')]
        self.restriction = vr.k_ulInvalidInputValueHandle
        self.gain, self.clock = gain, clock
        self.last = -math.inf
        self.commands = 0
        self.nonzero_commands = 0
        self.errors = 0
        self.last_error = None

    def update(self, force, enabled=True):
        if self.clock()-self.last < .02: return
        self.last = self.clock()
        amplitude = min(1., abs(force)*self.gain) if enabled and math.isfinite(force) else 0.
        # Both hands feel load; the stronger side communicates torque sign.
        levels = (amplitude, amplitude*.5) if force < 0 else (amplitude*.5, amplitude)
        for handle, level in zip(self.handles, levels):
            try:
                result = self.api.triggerHapticVibrationAction(handle, 0., .04, 100., level, self.restriction)
                if result not in (None, 0): raise RuntimeError(str(result))
                self.commands += 1
                if level > 0: self.nonzero_commands += 1
            except Exception as exc:
                self.errors += 1
                self.last_error = repr(exc)


def receive_feedback(sock, port, token, feedback):
    for _ in range(256):
        try: packet, peer = sock.recvfrom(8192)
        except BlockingIOError: break
        if peer != ('127.0.0.1', port): continue
        try:
            report = json.loads(packet)
            if report.get('token') != token: continue
            if report.get('kind') == 'ffb_heartbeat': feedback.heartbeat()
            elif report.get('kind') == 'ffb': feedback.report(int(report['report']), bytes.fromhex(report['data']), report['source'])
        except (ValueError, KeyError, TypeError, AttributeError): continue
