"""Offline prototype only. No Kodi integration or native dispatch."""
from dataclasses import dataclass
from enum import Enum
from time import monotonic

class State(Enum):
    IDLE = "idle"
    PREPARING = "preparing"
    READY = "ready"
    HOLD = "hold"
    COMMITTED = "committed"

@dataclass(frozen=True)
class Lease:
    generation: int
    source: str
    target: str
    deadline: float

class Coordinator:
    PROFILES = frozenset(("Ricky", "Christine", "Cricky", "Guest", "Ross", "Ria"))

    def __init__(self, participants, clock=monotonic):
        self.required = frozenset(participants)
        if not self.required:
            raise ValueError("participants required")
        self.clock = clock
        self.state = State.IDLE
        self.generation = 0
        self.lease = None
        self.ready = set()

    def begin(self, source, target, *, idle, seconds=5):
        if self.state is not State.IDLE:
            raise RuntimeError("transition already active")
        if not idle or source not in self.PROFILES or target not in self.PROFILES or source == target or not 0 < seconds <= 30:
            raise ValueError("invalid preparation")
        self.generation += 1
        self.ready.clear()
        self.lease = Lease(self.generation, source, target, self.clock() + seconds)
        self.state = State.PREPARING
        return self.lease

    def check(self, source):
        if self.state in (State.PREPARING, State.READY):
            if source != self.lease.source or self.clock() >= self.lease.deadline:
                self.state = State.HOLD
                self.ready.clear()
        return self.state

    def acknowledge(self, participant, generation, *, drained, source):
        if self.check(source) not in (State.PREPARING, State.READY):
            return False
        if generation != self.lease.generation or participant not in self.required:
            return False
        if not drained:
            self.ready.discard(participant)
            self.state = State.PREPARING
            return False
        self.ready.add(participant)
        if self.ready == self.required:
            self.state = State.READY
        return True

    def cancel(self):
        if self.state in (State.PREPARING, State.READY):
            self.state = State.HOLD
            self.ready.clear()

    def reset(self, *, resumed):
        if self.state is not State.HOLD or not resumed:
            raise RuntimeError("recovery not confirmed")
        self.lease = None
        self.state = State.IDLE

    def commit_intent(self, source, *, idle):
        """Return a one-shot intent, never execute a Kodi command."""
        if self.check(source) is not State.READY or not idle:
            self.cancel()
            return None
        self.state = State.COMMITTED
        return self.lease.target
