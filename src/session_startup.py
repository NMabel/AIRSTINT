"""Background startup preparation; never accesses Tk or sends driving inputs."""
from pathlib import Path
import json
import socket
import subprocess
from wheel_service_client import WheelServiceLease
import wheel_service


def steamvr_running():
    result = subprocess.run(['tasklist.exe', '/FI', 'IMAGENAME eq vrserver.exe', '/FO', 'CSV', '/NH'],
                            capture_output=True, text=True, timeout=5,
                            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    if result.returncode:
        raise OSError('Could not check SteamVR. Open SteamVR and retry controls.')
    return 'vrserver.exe' in result.stdout.lower()


def stop_prepared_wheel(port, token):
    if port and token:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            packet = json.dumps({'token': token, 'stop': True}).encode('utf-8')
            for _ in range(3):
                sock.sendto(packet, ('127.0.0.1', port))


def prepare_session(settings, base, cancel, events, wait_for_host):
    port = token = None
    lease = None
    handed_over = False
    try:
        import openvr
        if not openvr.isRuntimeInstalled():
            raise OSError('SteamVR is not installed. Install SteamVR, then retry controls.')
        if settings['wheel_output']:                    # the wheel exists as soon as the controls start, with or without SteamVR (it stays neutral until the bridge drives it)
            if wheel_service.status() in ('stopped', 'stopping'):
                events.put(('status', 'Starting the wheel service...'))
                ok, text = wheel_service.start()
                if not ok:
                    raise OSError(text)
            events.put(('status', 'Preparing the racing wheel automatically...'))
            lease = WheelServiceLease.connect(cancel)
            port, token = lease.port, lease.token
        events.put(('status', 'Waiting for SteamVR | open SteamVR to continue automatically'))
        while not cancel.is_set() and not steamvr_running():
            cancel.wait(1)
        if cancel.is_set():
            return
        if not cancel.is_set():
            events.put(('ready', settings, port, token, lease))
            handed_over = True
    except Exception as exc:
        events.put(('error', str(exc)))
    finally:
        if not handed_over:
            try:
                if lease: lease.close()
                else: stop_prepared_wheel(port, token)
            except OSError:
                pass
        events.put(('finished',))
