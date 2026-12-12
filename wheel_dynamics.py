"""Bounded virtual wheel motion, in degrees. This simulates response, not physical torque."""
import math


class WheelDynamics:
    def __init__(self, steering_range=270., strength=.35, damping=8., reverse=False,
                 held_response='Game resistance', inertia=1.):
        if not all(math.isfinite(v) for v in (steering_range, strength, damping, inertia)) or not 10 <= steering_range <= 720 or not 0 <= strength <= 1 or not 1 <= damping <= 30 or not 0 <= inertia <= 1 or held_response not in ('Direct hands', 'Game resistance'):
            raise ValueError('Invalid wheel response settings')
        self.range, self.strength, self.damping, self.reverse = steering_range, strength, damping, reverse
        self.held_response, self.inertia = held_response, inertia
        self.reset()

    def reset(self):
        self.angle = self.velocity = self.target = 0.
        self.grabbed = False
        self.previous_response = None
        self.valid = True

    def update(self, hand_delta, grabbed, force, dt, enabled=True, deadzone=0.):
        if (not enabled or not all(math.isfinite(v) for v in (hand_delta, force, dt, self.inertia, self.range, self.strength, self.damping, deadzone))
                or dt < 0 or dt > .25 or not 0 <= self.inertia <= 1 or not 10 <= self.range <= 720
                or not 0 <= self.strength <= 1 or not 1 <= self.damping <= 30 or not 0 <= deadzone < 1
                or self.held_response not in ('Direct hands', 'Game resistance')):
            self.reset()
            self.valid = False
            return 0.
        self.valid = True
        # DirectInput reports the direction the force comes FROM. The virtual
        # wheel accelerates oppositely. Reversal is available for game conventions.
        torque = max(-1., min(1., force)) * self.range * 36 * self.strength * (1 if self.reverse else -1)
        offset = torque / 225 if self.held_response == 'Game resistance' else 0.
        if grabbed:
            # Anchor the force-adjusted target on regrab or a live mode change.
            # A constant force must not produce a fresh jump with every grab.
            if not self.grabbed or self.previous_response != self.held_response:
                self.target = self.angle - offset
                self.velocity = 0.
            self.target = max(-3600., min(3600., self.target + hand_delta))
            goal = max(-self.range, min(self.range, self.target + offset))
            if self.held_response == 'Direct hands' or self.inertia == 0:
                self.angle, self.velocity = goal, 0.
            else:
                # Exact critically damped response remains stable even at very
                # small nonzero inertia. Force compliance is independent of weight.
                effective_inertia = max(self.inertia, 1e-6)
                omega = 15. / effective_inertia
                error = self.angle - goal
                coupling = self.velocity + omega * error
                decay = math.exp(-omega * dt)
                angle = goal + (error + coupling * dt) * decay
                speed_limit = self.range * 3 / effective_inertia
                self.velocity = max(-speed_limit, min(speed_limit, (self.velocity - omega * coupling * dt) * decay))
                self.angle = max(self.angle-speed_limit*dt, min(self.angle+speed_limit*dt, angle))
        self.grabbed = grabbed
        self.previous_response = self.held_response
        steps = max(1, math.ceil(dt * 240))
        step = dt / steps
        for _ in range(steps if not grabbed else 0):
            acceleration = max(-self.range*100, min(self.range*100, torque - self.damping*self.velocity))
            self.velocity = max(-self.range*3, min(self.range*3, self.velocity + acceleration*step))
            self.angle += self.velocity*step
            self.clamp_angle()
        self.clamp_angle()
        value = self.angle / self.range
        return 0. if abs(value) <= deadzone else math.copysign((abs(value)-deadzone)/(1-deadzone), value)

    def clamp_angle(self):
        if self.angle >= self.range:
            self.angle = self.range
            self.velocity = min(0., self.velocity)
        elif self.angle <= -self.range:
            self.angle = -self.range
            self.velocity = max(0., self.velocity)
