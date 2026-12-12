"""Ordered, acknowledged dashboard commands over the existing loopback session."""
import json
from collections import deque
from telemetry import encode


class CommandReceiver:
    def __init__(self, token, source_port, allowed):
        self.token, self.source_port = token, source_port
        # A set of action names, or a function that says whether an action is acceptable.
        self.allowed = allowed if callable(allowed) else frozenset(allowed)
        self.ack = 0

    def receive(self, sock):
        actions = []
        for _ in range(64):
            try:
                payload, address = sock.recvfrom(8192)
            except (BlockingIOError, OSError):
                break
            if address != ('127.0.0.1', self.source_port):
                continue
            try:
                item = json.loads(payload.decode('utf-8'))
                if not isinstance(item, dict) or item.get('token') != self.token:
                    continue
                number, action = item.get('command_id'), item.get('action')
                if type(number) is not int or number != self.ack + 1:
                    continue
            except (UnicodeError, ValueError):
                continue
            self.ack = number                                          # an authenticated command is always consumed, so a refused one cannot hold up every one behind it
            if isinstance(action, str) and (self.allowed(action) if callable(self.allowed) else action in self.allowed):
                actions.append(action)
        return actions


class CommandQueue:
    def __init__(self, token):
        self.token = token
        self.pending = deque()
        self.serial = 0
        self.port = None

    def append(self, action):
        # Bound clicks while the bridge is busy or unavailable.
        if len(self.pending) >= 32:
            return False
        self.serial += 1
        self.pending.append((self.serial, action))
        return True

    def acknowledge(self, port, number):
        if type(port) is not int or not 1 <= port <= 65535:
            return
        if type(number) is not int or not 0 <= number <= self.serial:
            return
        self.port = port
        while self.pending and self.pending[0][0] <= number:
            self.pending.popleft()

    def send_pending(self, sock, burst=8):
        """Sends the oldest unacknowledged commands in order (the receiver takes them one after the other and ignores what it has already done),
        so a quick run of clicks is not one command per round trip."""
        if not self.port:
            return
        for number, action in list(self.pending)[:burst]:
            try:
                sock.sendto(encode(self.token, command_id=number, action=action), ('127.0.0.1', self.port))
            except OSError:
                return  # Retry the same commands until acknowledged; never repeat their effect.
