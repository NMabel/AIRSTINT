"""Offline wheel-response exercise using recorded F1 forces and synthetic hand motion.

The recorded car cannot react to the newly simulated steering, so this is not
a live game feedback-loop test. No driver, headset or controller is used.
"""
import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parent.parent / 'src'))
import argparse
from datetime import datetime
import json
import math
from force_feedback import ForceFeedback
from wheel_dynamics import WheelDynamics


def replay(path):
    clock = [0.]
    feedback = ForceFeedback(lambda:clock[0])
    models = [WheelDynamics(strength=s) for s in (0., .35, 1.)]
    models += [WheelDynamics(held_response='Direct hands')]
    models += [WheelDynamics(inertia=i) for i in (0., .25)]
    first = previous = None
    previous_hand = 0.
    was_grabbed = False
    errors = [0.] * len(models)
    held_errors = [0.] * len(models)
    target_errors = [0.] * len(models)
    target_times = [0.] * len(models)
    max_speeds = [0.] * len(models)
    release_motion = [0] * len(models)
    valid_time = 0.
    held_time = 0.
    reports = gap_resets = 0
    with open(path, encoding='utf-8', errors='replace') as trace:
        for line in trace:
            fields = line.strip().split('\t')
            if len(fields) < 4: continue
            try:
                packet = dict(v.split('=', 1) for v in fields[1:])
                now = datetime.fromisoformat(fields[0]).timestamp()
                rid, data, source = int(packet['report'],16), bytes.fromhex(packet['data']), packet['source']
            except (ValueError, KeyError): continue
            if first is None: first = previous = now
            elapsed, dt = now-first, max(0., now-previous)
            previous = now
            clock[0] = now
            feedback.heartbeat()
            feedback.report(rid, data, source)
            force = feedback.force()
            phase = elapsed % 8.
            grabbed = phase < 6.
            # Return hands smoothly to center before releasing. This avoids
            # introducing a directional ratchet through repeated regrabs.
            hand = 90.*math.sin(2*math.pi*phase/6)*math.sin(math.pi*phase/6)**2 if grabbed else 0.
            delta = hand-previous_hand if grabbed and was_grabbed else 0.
            previous_hand, was_grabbed = hand, grabbed
            before = [m.angle for m in models]
            for i, model in enumerate(models):
                value = model.update(delta, grabbed, force, dt)
                if not all(math.isfinite(v) for v in (value,model.angle,model.velocity)) or abs(value)>1 or abs(model.angle)>model.range:
                    raise AssertionError('Unbounded or invalid wheel state')
                if grabbed and model.valid and model.held_response == 'Direct hands':
                    if abs(model.angle-max(-model.range,min(model.range,model.target))) > 1e-8:
                        raise AssertionError('Direct hands added steering lag')
                max_speeds[i] = max(max_speeds[i], abs(model.velocity))
                if not grabbed and abs(model.angle-before[i]) > .00001: release_motion[i] += 1
            if dt > .25: gap_resets += 1
            else:
                valid_time += dt
                for i, model in enumerate(models): errors[i] += abs(model.angle-models[0].angle)*dt
                if grabbed:
                    held_time += dt
                    for i, model in enumerate(models): held_errors[i] += abs(model.angle-models[0].angle)*dt
                    for i, model in enumerate(models):
                        if abs(model.target) <= model.range:
                            target_errors[i] += abs(model.angle-model.target)*dt
                            target_times[i] += dt
            reports += 1
    result = dict(reports=reports, force_packets=feedback.reports,
                  tested_strengths=[m.strength for m in models],
                  tested_profiles=[dict(held_response=m.held_response, inertia_percent=m.inertia*100, strength=m.strength) for m in models],
                  direct_hands_no_added_lag=True,
                  mean_deviation_from_zero_strength_deg=[e/max(.001,valid_time) for e in errors],
                  held_mean_deviation_deg=[e/max(.001,held_time) for e in held_errors],
                  held_mean_hand_target_error_deg=[e/max(.001,t) for e,t in zip(target_errors,target_times)],
                  max_speed_deg_per_sec=max_speeds, released_motion_samples=release_motion,
                  final_angles_deg=[m.angle for m in models], gap_resets=gap_resets,
                  bounded=True, synthetic_hand_motion=True, transport_heartbeat_simulated=True,
                  live_game_feedback_loop_verified=False)
    if reports == 0 or not feedback.resolved_updates or errors[1] <= 0 or errors[2] <= 0:
        raise AssertionError('Capture did not exercise game-force influence')
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('trace')
    print(json.dumps(replay(parser.parse_args().trace), indent=2))
