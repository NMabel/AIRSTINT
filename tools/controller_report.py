"""AIRSTINT controller report.

Collects non-identifying facts about the VR controllers SteamVR sees, so
support for more controllers can be added. Run it while SteamVR is running:

    python tools/controller_report.py                   (from the AIRSTINT source folder)
    .build\\venv\\Scripts\\python.exe tools\\controller_report.py

Needs the `openvr` package (pip install openvr).
Options: --out FILE (default controller-report.txt), --no-actions,
         --actions PATH (AIRSTINT actions.json; default ../steamvr/actions.json or ./actions.json)

Serial numbers are shortened to the last 4 characters and the Windows user
name is replaced with <user>. Exit code is always 0.
"""
import argparse
import datetime
import json
import os
import re
import sys

TOOL_VERSION = 'AIRSTINT controller report 1.0'
APP_KEY = 'application.generated.virtualcockpit'
ACTION_SET = '/actions/racing'


def user_names():
    names = set()
    for n in (os.environ.get('USERNAME'), os.environ.get('USER')):
        if n:
            names.add(n)
    try:
        names.add(os.getlogin())
    except Exception:
        pass
    home = os.path.basename(os.path.expanduser('~'))
    if home and home != '~':
        names.add(home)
    return sorted((n for n in names if len(n) > 1), key=len, reverse=True)


def redact(text, names=None):
    for n in (user_names() if names is None else names):
        text = re.sub(re.escape(n), '<user>', str(text), flags=re.I)
    return text


def redact_serial(serial):
    serial = str(serial or '')
    return '****' + serial[-4:] if serial else '(none)'


def strip_json_comments(text):
    """Remove // and /* */ comments outside of strings, and trailing commas."""
    out, i, n, in_str = [], 0, len(text), False
    while i < n:
        c = text[i]
        if in_str:
            out.append(c)
            if c == '\\' and i + 1 < n:
                out.append(text[i + 1])
                i += 1
            elif c == '"':
                in_str = False
        elif c == '"':
            in_str = True
            out.append(c)
        elif text.startswith('//', i):
            while i < n and text[i] != '\n':
                i += 1
            continue
        elif text.startswith('/*', i):
            j = text.find('*/', i + 2)
            i = n if j < 0 else j + 2
            continue
        else:
            out.append(c)
        i += 1
    return re.sub(r',(\s*[}\]])', r'\1', ''.join(out))


def find_profile(runtime, profile_path):
    """'{driver}/input/x.json' -> <runtime>/drivers/<driver>/resources/input/x.json."""
    m = re.match(r'\{([^}]+)\}/?(.*)', profile_path or '')
    if not (m and runtime):
        return None
    driver, rest = m.group(1), m.group(2)
    base = os.path.join(runtime, 'drivers', driver, 'resources')
    for cand in (os.path.join(base, rest), os.path.join(base, os.path.basename(rest))):
        if os.path.isfile(cand):
            return cand
    return None


def describe_profile(runtime, profile_path):
    lines = []
    path = find_profile(runtime, profile_path)
    if not path:
        return ['  profile file not found']
    rel = os.path.relpath(path, runtime) if runtime else os.path.basename(path)
    lines.append('  profile file: ' + rel.replace('\\', '/'))
    try:
        with open(path, encoding='utf-8-sig') as f:
            data = json.loads(strip_json_comments(f.read()))
    except Exception as exc:
        return lines + ['  could not parse profile JSON (%s)' % type(exc).__name__]
    for src in data.get('input_source', []) if isinstance(data, dict) else []:
        flags = [k for k in ('click', 'touch', 'value', 'force', 'position') if k in (src.get('inputs') or {})]
        lines.append('  %s  type=%s  inputs=%s' % (
            src.get('path', '?'), src.get('type', '?'), ','.join(flags) or '-'))
    return lines


def device_lines(openvr, system, runtime):
    names = {getattr(openvr, 'TrackedDeviceClass_HMD', 1): 'HMD',
             getattr(openvr, 'TrackedDeviceClass_Controller', 2): 'Controller',
             getattr(openvr, 'TrackedDeviceClass_GenericTracker', 3): 'Tracker',
             getattr(openvr, 'TrackedDeviceClass_TrackingReference', 4): 'Base station'}
    roles = {getattr(openvr, 'TrackedControllerRole_LeftHand', 1): 'left',
             getattr(openvr, 'TrackedControllerRole_RightHand', 2): 'right'}
    invalid = getattr(openvr, 'TrackedDeviceClass_Invalid', 0)

    def prop(i, name):
        try:
            return system.getStringTrackedDeviceProperty(i, getattr(openvr, name)) or '(none)'
        except Exception:
            return 'unknown'

    out, profiles = [], []
    for i in range(openvr.k_unMaxTrackedDeviceCount):
        cls = system.getTrackedDeviceClass(i)
        if cls == invalid:
            continue
        label = names.get(cls, 'other')
        role = ''
        if label == 'Controller':
            try:
                role = roles.get(system.getControllerRoleForTrackedDeviceIndex(i), 'other')
            except Exception:
                role = 'unknown'
        profile = prop(i, 'Prop_InputProfilePath_String')
        out += ['Device %d: %s%s' % (i, label, ' (%s hand)' % role if role else ''),
                '  model:        ' + prop(i, 'Prop_ModelNumber_String'),
                '  manufacturer: ' + prop(i, 'Prop_ManufacturerName_String'),
                '  controller:   ' + prop(i, 'Prop_ControllerType_String'),
                '  input profile: ' + profile,
                '  render model: ' + prop(i, 'Prop_RenderModelName_String'),
                '  serial:       ' + redact_serial(prop(i, 'Prop_SerialNumber_String'))]
        if label == 'Controller' and profile not in profiles:
            profiles.append(profile)
    return out, profiles


def action_lines(openvr, actions_path):
    try:
        with open(actions_path, encoding='utf-8-sig') as f:
            manifest = json.loads(strip_json_comments(f.read()))
        names = [a['name'] for a in manifest.get('actions', []) if a['name'].startswith(ACTION_SET + '/in/')]
    except Exception as exc:
        return ['  could not read actions.json (%s)' % type(exc).__name__]
    try:
        vrinput = openvr.VRInput()
        vrinput.setActionManifestPath(os.path.abspath(actions_path))
        sh = vrinput.getActionSetHandle(ACTION_SET)
        try:
            sets = (openvr.VRActiveActionSet_t * 1)()
            sets[0].ulActionSet = sh
            vrinput.updateActionState(sets)
        except Exception:
            pass
    except Exception as exc:
        return ['  actions unknown (%s)' % type(exc).__name__]
    out, bound = [], 0
    for name in names:
        try:
            ah = vrinput.getActionHandle(name)
            buf = (openvr.VRInputValueHandle_t * 16)()
            # pyopenvr's getActionOrigins wrapper is broken for arrays; call the table directly
            err = vrinput.function_table.getActionOrigins(sh, ah, buf, len(buf))
            if err:
                raise RuntimeError('input error %s' % err)
            labels = []
            for o in [o for o in buf if o]:
                try:
                    labels.append(vrinput.getOriginLocalizedName(o, openvr.VRInputString_All))
                except Exception:
                    labels.append('bound')
            bound += bool(labels)
            out.append('  %-40s %s' % (name, ', '.join(labels) if labels else 'NOT BOUND'))
        except Exception:
            out.append('  %-40s unknown' % name)
    return ['  %d of %d actions have a binding' % (bound, len(names))] + out


def build_report(openvr, actions_path=None):
    lines = [TOOL_VERSION, 'Date: ' + datetime.date.today().isoformat(), '']
    try:
        openvr.init(openvr.VRApplication_Background)
    except Exception as exc:
        lines.append('SteamVR not running or not reachable (%s)' % type(exc).__name__)
        return lines
    try:
        system = openvr.VRSystem()
        try:
            runtime = openvr.getRuntimePath()
        except Exception:
            runtime = None
        try:
            lines.append('SteamVR runtime version: %s' % system.getRuntimeVersion())
        except Exception:
            lines.append('SteamVR runtime version: unknown')
        try:
            lines.append('Headset present: %s' % bool(openvr.isHmdPresent()))
        except Exception:
            lines.append('Headset present: unknown')
        lines.append('')
        dev, profiles = device_lines(openvr, system, runtime)
        lines += dev + ['']
        for p in profiles:
            lines.append('Input profile %s' % p)
            lines += describe_profile(runtime, p) + ['']
        try:
            installed = openvr.VRApplications().isApplicationInstalled(APP_KEY)
        except Exception:
            installed = 'unknown'
        lines.append('AIRSTINT registered with SteamVR: %s' % installed)
        if actions_path:
            lines += ['Action bindings (%s):' % ACTION_SET] + action_lines(openvr, actions_path)
        else:
            lines.append('Action bindings: skipped')
    finally:
        try:
            openvr.shutdown()
        except Exception:
            pass
    return lines


def default_actions_path():
    here = os.path.dirname(os.path.abspath(__file__))
    for cand in (os.path.join(here, '..', 'steamvr', 'actions.json'), os.path.join(here, '..', 'actions.json'), os.path.join(os.getcwd(), 'actions.json')):
        if os.path.isfile(cand):
            return os.path.normpath(cand)
    return None


def main(argv=None, openvr_module=None):
    ap = argparse.ArgumentParser(description='AIRSTINT controller report')
    ap.add_argument('--out', default='controller-report.txt')
    ap.add_argument('--actions', default=None)
    ap.add_argument('--no-actions', action='store_true')
    args = ap.parse_args(argv)
    openvr = openvr_module
    if openvr is None:
        try:
            import openvr
        except ImportError:
            text = 'The openvr package is missing. Install it with: pip install openvr'
            print(text)
            return 0
    actions = None if args.no_actions else (args.actions or default_actions_path())
    try:
        lines = build_report(openvr, actions)
    except Exception as exc:
        lines = [TOOL_VERSION, 'Report failed: %s' % type(exc).__name__]
    text = redact('\n'.join(lines))
    print(text)
    try:
        with open(args.out, 'w', encoding='utf-8') as f:
            f.write(text + '\n')
        print('\nSaved to ' + redact(os.path.abspath(args.out)))
    except OSError:
        print('\nCould not save the report file.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
