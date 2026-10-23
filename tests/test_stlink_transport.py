"""UART protocol over SWD (bench/stlink_transport.py) without hardware.

A simulated target copies the fake rig's output into a 4096-byte ring the way
firmware/App/link.c does, and hands command lines to it, so rig.Rig runs on
SwdTransport exactly as run_plan.py --stlink does on the board.

    python tests/test_stlink_transport.py      (or: pytest tests)
"""
import os
import random
import sys
import threading
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "bench"))
sys.path.insert(0, os.path.join(ROOT, "sim"))

from stlink_transport import TX_SIZE, RingReader, SwdTransport  # noqa: E402


class Ring:
    """Firmware TX ring: head advances as bytes are queued, wraps at TX_SIZE."""

    def __init__(self):
        self.buf, self.head = bytearray(TX_SIZE), 0
        self.lock = threading.Lock()

    def put(self, data):
        with self.lock:
            for b in data:
                self.buf[self.head] = b
                self.head = (self.head + 1) % TX_SIZE

    def read_head(self):
        return self.head

    def read_bytes(self, pos, n):
        return bytes(self.buf[pos:pos + n])


class RingReaderTest(unittest.TestCase):
    def test_lines_survive_wraps_and_split_reads(self):
        rng = random.Random(3)
        ring = Ring()
        ring.put(b"tail of an old line\n")
        reader = RingReader(ring.read_head, ring.read_bytes)
        ring.put(b"rest of a line already being written\n")
        sent, got = [], []
        for k in range(3000):
            line = f"G,{k}," + "x" * rng.randrange(0, 90) + "\n"
            sent.append(line)
            ring.put(line.encode())
            if rng.random() < 0.3:          # polls land mid-line and across the wrap
                got += reader.poll()
        got += reader.poll()
        self.assertEqual(got, sent)


class FakeTarget:
    """Board side: copies the fake rig's lines into the ring, forwards commands."""

    def __init__(self, fake):
        self.fake, self.ring = fake, Ring()
        self.stop = threading.Event()
        threading.Thread(target=self._pump, daemon=True).start()

    def _pump(self):
        while not self.stop.is_set():
            line = self.fake.readline()
            if line:
                self.ring.put(line.encode())

    def command(self, line):
        self.fake.write(line + "\n")


class RigOverSwdTest(unittest.TestCase):
    def test_rig_commands_acks_and_closed_loop(self):
        from fake_rig import FakeRig
        from rig import Rig
        # speed 5: 250 G lines per host second, ~0.3 s to fill the ring, as on the
        # board the poller must keep ahead of it
        target = FakeTarget(FakeRig(speed=5.0))
        rig = Rig(SwdTransport(RingReader(target.ring.read_head, target.ring.read_bytes),
                               target.command, poll_s=0.02))
        try:
            rig.start()
            rig.cmd("MODE IDLE")
            rig.cmd("SP 40")
            rig.cmd("FF 1")
            rig.cmd("CTRL 1 -0.8 0.8")
            rig.cmd("MODE CTRL")
            self.assertTrue(rig.wait_for(lambda s: s.get("mode") == 3, timeout_s=2.0))
            y0 = rig.state["temp_c"]
            self.assertTrue(rig.wait_for(lambda s: s["temp_c"] > y0 + 2.0, timeout_s=120))
            self.assertEqual(rig.last_c["ctrl"], 1)
            rig.cmd("MODE IDLE")
        finally:
            target.stop.set()
            rig.close()


class RecoveryTest(unittest.TestCase):
    def test_failed_polls_restart_the_link_and_lines_resume(self):
        ring = Ring()
        broken = {"left": 4}

        def read_head():
            if broken["left"] > 0:
                broken["left"] -= 1
                raise ValueError("invalid literal for int() with base 0: 'read_memory:'")
            return ring.read_head()

        class Restarting(SwdTransport):
            restarts = 0

            def recover(self):
                type(self).restarts += 1
                self.ring = RingReader(ring.read_head, ring.read_bytes)

        tr = Restarting(RingReader(ring.read_head, ring.read_bytes), lambda line: None, poll_s=0.01)
        tr.ring.read_head = read_head   # the link breaks after the reader has started
        try:
            deadline = time.time() + 10
            while tr.recoveries == 0 and time.time() < deadline:
                time.sleep(0.05)
            self.assertEqual(Restarting.restarts, 1)
            ring.put(b"junk\nG,1\nG,2\n")    # first fragment after a restart is dropped
            got = []
            while len(got) < 2 and time.time() < deadline:
                ln = tr.readline()
                if ln and not ln.startswith("E,HOST_SWD"):
                    got.append(ln)
            self.assertEqual(got, ["G,1\n", "G,2\n"])
        finally:
            tr.close()


if __name__ == "__main__":
    unittest.main()
