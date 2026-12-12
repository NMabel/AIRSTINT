import socket
import unittest
from telemetry import encode, read_latest, send

class SocketStub:
    def __init__(self, queue=()): self.queue=list(queue); self.sent=[]
    def recvfrom(self, size):
        if not self.queue: raise BlockingIOError()
        return self.queue.pop(0)
    def sendto(self, data, address): self.sent.append((data,address))

class TelemetryTests(unittest.TestCase):
    def test_round_trip_and_reject_wrong_token(self):
        sender=SocketStub()
        send(sender, 1234, 'correct', steering=.25)
        data, address = sender.sent[0]
        self.assertEqual(address, ('127.0.0.1',1234))
        receiver=SocketStub([(encode('wrong',steering=1),('127.0.0.1',10)),(data,('127.0.0.1',10))])
        self.assertEqual(read_latest(receiver,'correct')['steering'], .25)
    def test_bad_packet_and_empty(self):
        receiver=SocketStub([(b'invalid',('127.0.0.1',10))])
        self.assertIsNone(read_latest(receiver,'token'))
    def test_telemetry_failure_is_nonfatal(self):
        class Broken:
            def sendto(self, *args): raise OSError('offline')
        send(Broken(), 1, 'token', steering=0)

if __name__ == '__main__': unittest.main()
