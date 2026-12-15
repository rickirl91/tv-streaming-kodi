import unittest
from src.petflix_fast_switch.coordinator import Coordinator, State

class FastSwitchTests(unittest.TestCase):
    def setUp(self):
        self.now = 0
        self.c = Coordinator(("helper", "movies", "youtube", "embuary"), lambda: self.now)
        self.lease = self.c.begin("Cricky", "Guest", idle=True)

    def ack(self, name, drained=True, generation=None):
        return self.c.acknowledge(name, self.lease.generation if generation is None else generation, drained=drained, source="Cricky")

    def ready(self):
        for name in self.c.required:
            self.ack(name)

    def test_guest_one_shot(self):
        self.ready()
        self.assertEqual(self.c.commit_intent("Cricky", idle=True), "Guest")
        self.assertIsNone(self.c.commit_intent("Cricky", idle=True))

    def test_partial_readiness(self):
        self.ack("helper")
        self.assertIsNone(self.c.commit_intent("Cricky", idle=True))
        self.assertEqual(self.c.state, State.HOLD)

    def test_timeout(self):
        self.ready()
        self.now = 5
        self.assertIsNone(self.c.commit_intent("Cricky", idle=True))

    def test_stale_ack(self):
        self.assertFalse(self.ack("helper", generation=0))

    def test_unknown_participant(self):
        self.assertFalse(self.ack("unknown"))

    def test_revoked_readiness(self):
        self.ready()
        self.ack("helper", drained=False)
        self.assertEqual(self.c.state, State.PREPARING)

    def test_cancel_requires_resume(self):
        self.c.cancel()
        with self.assertRaises(RuntimeError):
            self.c.reset(resumed=False)
        self.c.reset(resumed=True)
        self.assertEqual(self.c.state, State.IDLE)

    def test_duplicate_begin(self):
        with self.assertRaises(RuntimeError):
            self.c.begin("Cricky", "Ricky", idle=True)

    def test_source_changed(self):
        self.ready()
        self.assertIsNone(self.c.commit_intent("Ricky", idle=True))

    def test_playback_started(self):
        self.ready()
        self.assertIsNone(self.c.commit_intent("Cricky", idle=False))

if __name__ == "__main__":
    unittest.main()
