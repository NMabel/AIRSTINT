"""Opt-in Windows-visible axis/button verification for the installed wheel service."""
import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parent.parent / 'src'))
import ctypes
from ctypes import wintypes as W
import json
from pathlib import Path
import socket
import threading
import time
from wheel_service_client import WheelServiceLease

class Caps(ctypes.Structure):
    _fields_=[('mid',W.WORD),('pid',W.WORD),('name',W.WCHAR*32)]+[(name,W.UINT) for name in ('xmin','xmax','ymin','ymax','zmin','zmax','buttons','periodmin','periodmax','rmin','rmax','umin','umax','vmin','vmax','caps','maxaxes','numaxes','maxbuttons')]+[('registry',W.WCHAR*32),('oem',W.WCHAR*260)]
class Position(ctypes.Structure):
    _fields_=[(name,W.DWORD) for name in ('size','flags','x','y','z','r','u','v','buttons','buttonNumber','pov','reserved1','reserved2')]
winmm=ctypes.WinDLL('winmm')
winmm.joyGetDevCapsW.argtypes=[ctypes.c_size_t,ctypes.POINTER(Caps),W.UINT]
winmm.joyGetPosEx.argtypes=[W.UINT,ctypes.POINTER(Position)]


def position(index):
    value=Position();value.size=ctypes.sizeof(value);value.flags=0xff
    error=winmm.joyGetPosEx(index,ctypes.byref(value))
    if error: raise OSError(f'joyGetPosEx failed: {error}')
    return {name:getattr(value,name) for name in ('x','y','z','r','u','v','buttons','pov')}


def run():
    lease=WheelServiceLease.connect(threading.Event())
    result={'administrator_token_enabled':bool(ctypes.windll.shell32.IsUserAnAdmin()),'samples':[]}
    try:
        deadline=time.monotonic()+5
        index=None
        while index is None and time.monotonic()<deadline:
            for candidate in range(winmm.joyGetNumDevs()):
                caps=Caps()
                if winmm.joyGetDevCapsW(candidate,ctypes.byref(caps),ctypes.sizeof(caps))==0 and caps.mid==0x1209 and caps.pid==0x5645:
                    index=candidate;break
            if index is None: time.sleep(.1)
        if index is None: raise AssertionError('Service wheel not enumerated by Windows multimedia joystick API')
        with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as sock:
            def sample(**state):
                packet=json.dumps({'token':lease.token,'healthy':True,'steering':0.,'throttle':0.,'brake':0.,**state}).encode()
                for _ in range(5):
                    sock.sendto(packet,('127.0.0.1',lease.port));time.sleep(.03)
                reading=position(index)
                result['samples'].append(reading)
                return reading
            neutral=sample()
            right=sample(steering=.6,throttle=.7,brake=.2,buttons=[1,9,25])
            left=sample(steering=-.6,throttle=.1,brake=.8)
            lost=sample(healthy=False,steering=1.,throttle=1.,brake=1.,buttons=[1,9,25])
            assert right['z']>neutral['z']>left['z'],result
            assert right['u']>left['u']>neutral['u'],result                    # throttle is the slider (U)
            assert left['r']>right['r']>neutral['r'],result
            assert right['buttons']==((1<<0)|(1<<8)|(1<<24)),result
            assert left['buttons']==0 and lost['buttons']==0,result
            assert abs(lost['z']-neutral['z'])<500 and lost['u']==neutral['u'] and lost['r']==neutral['r'],result
            # the D-pad as the wheel's hat switch: Windows reports it in hundredths of a degree clockwise from up, and a centred hat as 65535 (or more)
            hats={name:sample(hat=value)['pov'] for name,value in (('up',1),('up_right',2),('right',3),('down_right',4),('down',5),('left',7),('up_left',8))}
            centred=sample(hat=0)['pov']
            assert neutral['pov']>=36000 and centred>=36000,result
            assert hats=={'up':0,'up_right':4500,'right':9000,'down_right':13500,'down':18000,'left':27000,'up_left':31500},result
            lost_hat=sample(healthy=False,hat=3)['pov']
            assert lost_hat>=36000,result
            result['checks']=['steering both directions','separate throttle/brake','wheel buttons 1/9/25','tracking-loss neutralization','hat switch in all directions, centred and neutralised']
            result['ok']=True
    finally: lease.close()
    Path('wheel-service-input-result.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result,indent=2))
if __name__=='__main__': run()
