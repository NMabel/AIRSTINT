"""Starting and stopping the AIRSTINT Wheel Service from the app, so nobody has to take the headset off to do it.

The service is installed so that a normal user may only look at it. `grant_access()` adds one rule for the signed-in user (start, stop and look,
nothing else); Windows asks for permission once, to add that rule. After that `start()` and `stop()` need no prompt. Without the rule they report
that it is missing and `restart_with_permission()` does the same job with a Windows permission prompt.
"""
import base64
import re
import subprocess
import threading
import time

SERVICE = 'AirstintWheelService'
NO_WINDOW = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
LOCK = threading.RLock()     # one start, stop or restart at a time: a stop that was asked for earlier must never land on top of a start that came after it
STATES = {'1': 'stopped', '2': 'starting', '3': 'stopping', '4': 'running', '5': 'starting', '6': 'stopping', '7': 'stopped'}
DENIED = 5            # Windows error: access denied
NOT_FOUND = 1060      # the service is not installed
ALREADY_RUNNING, NOT_STARTED = 1056, 1062
ALLOWED = 'LCRPWPLORC'   # query status, start, stop, interrogate, read the rules: nothing that can change or delete the service


def _run(args, timeout=20):
    try:
        done = subprocess.run(args, capture_output=True, text=True, timeout=timeout, creationflags=NO_WINDOW)
        return done.returncode, (done.stdout or '') + (done.stderr or '')
    except (OSError, subprocess.SubprocessError) as exc:
        return -1, str(exc)


def status():
    """'running', 'stopped', 'starting', 'stopping', 'missing' (not installed) or 'unknown'."""
    code, text = _run(['sc.exe', 'query', SERVICE], timeout=8)
    if code == NOT_FOUND:
        return 'missing'
    found = re.search(r'STATE\s*:\s*(\d)', text)
    return STATES.get(found.group(1), 'unknown') if found else 'unknown'


def _wait_for(state, seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if status() == state:
            return True
        time.sleep(.4)
    return status() == state


def start(wait=25):
    """(ok, text). Starts the service and waits for it to run; (False, ...) with a plain reason when Windows says no."""
    with LOCK:
        now = status()
        if now == 'running':
            return True, 'The wheel service is running.'
        if now == 'missing':
            return False, 'The wheel service is not installed.'
        if now == 'stopping':
            _wait_for('stopped', wait)
        for attempt in range(3):                                  # a stop that is still finishing can make the first start fail
            code, text = _run(['sc.exe', 'start', SERVICE])
            if code in (0, ALREADY_RUNNING):
                break
            if code == DENIED:
                return False, 'Windows has not allowed AIRSTINT to start the wheel service yet (Settings > Wheel service > Allow).'
            time.sleep(2)
        else:
            return False, f'The wheel service did not start (Windows error {code}).'
        if _wait_for('running', wait):
            return True, 'The wheel service is running.'
        return False, 'The wheel service is taking too long to start.'


def stop(wait=0, unless=None):
    """(ok, text). Asks the service to stop; waits for it only when `wait` seconds are given. A game or the Game Controllers window that has the
    wheel open can hold the service up, which the text says. `unless` is asked once this stop has its turn: when it says True (the controls started
    again meanwhile) the service is left running."""
    with LOCK:
        if unless is not None and unless():
            return True, 'The wheel service was kept: the controls are starting.'
        now = status()
        if now in ('stopped', 'missing'):
            return True, 'The wheel service is stopped.'
        code, text = _run(['sc.exe', 'stop', SERVICE])
        if code == DENIED:
            return False, 'Windows has not allowed AIRSTINT to stop the wheel service yet (Settings > Wheel service > Allow).'
        if code not in (0, NOT_STARTED, 1061):
            return False, f'The wheel service did not stop (Windows error {code}).'
        if wait and not _wait_for('stopped', wait):
            return False, 'The wheel service is still stopping. Close any game or Game Controllers window that has the wheel open.'
        return True, 'The wheel service is stopping.'


def user_sid():
    """The signed-in user's security id, or None."""
    code, text = _run(['whoami.exe', '/user', '/fo', 'csv', '/nh'], timeout=8)
    found = re.search(r'"(S-1-[0-9-]+)"', text) if code == 0 else None
    return found.group(1) if found else None


def _elevated(script, timeout=120):
    """Runs PowerShell text with administrator rights (Windows shows its permission prompt) and waits. (ok, text)."""
    encoded = base64.b64encode(script.encode('utf-16-le')).decode('ascii')
    outer = ("Start-Process powershell.exe -Verb RunAs -Wait -WindowStyle Hidden "
             f"-ArgumentList '-NoProfile','-ExecutionPolicy','Bypass','-EncodedCommand','{encoded}'")
    code, text = _run(['powershell.exe', '-NoProfile', '-Command', outer], timeout=timeout)
    return code == 0, text.strip()


def grant_script(sid):
    return ("$sid = '%s'\n"
            "$sd = ((sc.exe sdshow %s) | Where-Object { $_ -match '^D:' }) -join ''\n"
            "if ($sd -and ($sd -notmatch [regex]::Escape($sid))) {\n"
            "  $new = [regex]::Replace($sd, '^(D:(?:[A-Z]+)?)', ('$1(A;;%s;;;' + $sid + ')'))\n"
            "  sc.exe sdset %s $new | Out-Null\n"
            "}\n" % (sid, SERVICE, ALLOWED, SERVICE))


def grant_access():
    """Once: lets the signed-in user start and stop the service without a prompt each time. Windows asks for permission to do this."""
    sid = user_sid()
    if not sid:
        return False, 'Could not find your Windows account.'
    ok, text = _elevated(grant_script(sid))
    if not ok:
        return False, 'Windows permission was not given, so nothing changed.'
    return True, 'Done. AIRSTINT can now start and stop the wheel service by itself.'


def restart_with_permission():
    """Stop and start the service with a Windows permission prompt (for when the rule above has not been given)."""
    ok, text = _elevated(f"Restart-Service -Name {SERVICE} -Force")
    if not ok:
        return False, 'Windows permission was not given, so nothing changed.'
    return True, 'The wheel service was restarted.'


def restart(wait=40):
    """Stop, then start. Without the rule it falls back to the permission prompt. (ok, text)."""
    with LOCK:
        ok, text = stop(wait)
        if ok:
            return start()
        if 'not allowed' in text:
            return restart_with_permission()
        return False, text
