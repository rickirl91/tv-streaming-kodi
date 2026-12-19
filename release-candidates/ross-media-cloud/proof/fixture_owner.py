"""Nonblocking, service-thread ownership checkpoint for the synthetic clip only.

Not imported by Kodi's installed service; no child playback, permission or
resolver path. Caller supplies a pre-verified fixed bundled fixture and a
monotonic generation that changes with profile/context. Never stores URLs.
"""
from dataclasses import dataclass

@dataclass(frozen=True)
class Sample:
    playing: bool
    source: str
    video: bool
    starts: int
    playlist: int

class FixtureOwner:
    """One dispatch and a bounded polling lifecycle; no stop-event dependency."""
    def __init__(self, *, source, verified, generation, allowed, sample, dispatch, stop, clock):
        self.source=source
        self.verified=verified
        self.generation=generation
        self.allowed=allowed
        self.sample=sample
        self.dispatch=dispatch
        self.stop=stop
        self.clock=clock
        self.result=None;self.phase='idle';self.origin=None;self.base_starts=0
        self.start_until=0;self.lease_until=0;self.stop_until=0;self.reason=None
        self.observed=False;self.stop_confirmed=False

    def begin(self, duration=6):
        if self.phase!='idle':return False
        state=self.sample()
        if (type(duration) not in (int,float) or not 0<duration<=10
                or state.playing or state.playlist>1 or not self.allowed()
                or not self.verified()):
            self.finish('PREFLIGHT_DENIED');return False
        self.origin=self.generation();self.base_starts=state.starts
        self.start_until=self.clock()+5;self.lease_until=self.clock()+duration
        self.phase='starting'
        if self.generation()!=self.origin or not self.allowed() or self.sample()!=state:
            self.finish('PREFLIGHT_CHANGED');return False
        try:self.dispatch(self.source)
        except Exception:self.request_stop('DISPATCH_ERROR')
        return self.phase=='starting'

    def finish(self,reason):
        self.result=reason;self.phase='done'
        return self.result

    def request_stop(self,reason):
        self.reason=reason;self.phase='stopping'
        self.stop_until=max(self.clock()+2,self.start_until+1)
        # Re-sample immediately before stop; no general player.stop on another source.
        self._stop_if_exact()

    def _stop_if_exact(self):
        state=self.sample()
        if state.playing and state.source==self.source:
            self.stop()
            return True
        return False

    def tick(self):
        if self.phase in ('idle','done'):return self.result
        now=self.clock();state=self.sample()
        if self.phase=='stopping':
            # Monitor until the original start window closes if dispatch was
            # never observed. A delayed start cannot inherit a cancelled lease.
            if state.playing and state.source and state.source!=self.source:
                return self.finish('UNRELATED_SOURCE')
            if not state.playing and (self.observed or now>=self.start_until):
                self.stop_confirmed=True
                return self.finish(self.reason)
            if now>=self.stop_until:return self.finish('STOP_NOT_CONFIRMED')
            self._stop_if_exact();return None
        if self.generation()!=self.origin or not self.allowed():
            self.request_stop('REVOKED');return None
        if now>=self.lease_until:
            self.request_stop('EXPIRED');return None
        starts=state.starts-self.base_starts
        if state.playlist>1 or starts not in (0,1):
            self.request_stop('UNEXPECTED_PLAYBACK');return None
        if state.playing and state.source and state.source!=self.source:
            return self.finish('UNRELATED_SOURCE')
        if self.phase=='starting':
            if state.playing and state.video and state.source==self.source and starts==1:
                self.phase='observed';self.observed=True
            elif now>=self.start_until:self.request_stop('START_TIMEOUT')
        elif not state.playing:
            self.finish('ENDED')
        elif not state.video or state.source!=self.source or starts!=1:
            self.request_stop('UNEXPECTED_PLAYBACK')
        return self.result
