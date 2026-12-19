"""Nonblocking, explicitly enabled candidate; legacy watchdog remains default."""
import time
from youtube_selection import Mailbox, heartbeat, READY, PROPERTY
from youtube_service_prepare import Preparation
from youtube_native_player import NativePlayer
from youtube_session import Session


class Controller:
    def __init__(self, window, player, kodi, profile, request, resolver,
                 clock=time.monotonic, ready=None):
        self.profile, self.request, self.resolver, self.clock = profile, request, resolver, clock
        self.ready = ready
        self.window = window
        window.clearProperty(READY)
        self.mailbox = Mailbox(window, profile, clock)
        self.preparation = Preparation(profile, clock)
        self.native = NativePlayer(player, kodi, profile)
        self.session = Session(profile, self.native.stop, clock)
        self.started = False
        self.start_deadline = 0

    def close(self):
        # A failed cleanup must not prevent the inherited watchdog running.
        for cleanup in (lambda: self.window.clearProperty(READY),
                        lambda: self.window.clearProperty(PROPERTY),
                        self.preparation.cancel, self.session.close):
            try:
                cleanup()
            except Exception:
                pass
        self.started = False
        self.start_deadline = 0

    def configured(self):
        # A callable resolver alone is not evidence that it is accepted or
        # usable. The factory must explicitly provide a readiness predicate.
        return (self.profile() == 'ross'
                and getattr(self.request, 'schema_version', None) == 3
                and callable(self.request) and callable(self.resolver)
                and callable(self.ready) and self.ready() is True
                and callable(getattr(self.native.player, 'consume_starts', None)))

    def tick(self):
        try:
            if not self.configured():
                self.close()
                return False
            heartbeat(self.window, self.clock)
            selection = self.mailbox.take()
            if self.profile() != 'ross':
                self.close()
                return False
            if self.session.ticket is not None:
                ticket = self.session.ticket
                if self.clock() >= ticket['deadline']:
                    self.close()
                    return False
                # A count, not a latched boolean: two callbacks before a poll
                # cannot be mistaken for a single authorized AVStarted.
                starts = self.native.player.consume_starts()
                if type(starts) is not int or starts < 0 or starts > 1 or (self.started and starts):
                    self.close()
                    return False
                self.started = self.started or starts == 1
                if self.native.is_playing():
                    # Require exact source even during startup grace. Returning
                    # True only after a successful session poll owns this tick.
                    if not self.session.poll(self.native.source(), self.native.multiple()):
                        self.close()
                        return False
                    if not self.started and self.clock() >= self.start_deadline:
                        self.close()
                        return False
                    if ticket['deadline'] - self.clock() <= 10 and self.session.pending is None:
                        if not self.session.renew(self.request):
                            self.close()
                            return False
                    return True
                if self.started or self.clock() >= self.start_deadline:
                    self.close()
                    return False
                # Only this bounded, freshly granted startup window owns the
                # tick. Don't let legacy consume AVStarted during dispatch.
                return True
            if self.native.is_playing():
                self.preparation.cancel()
                return False
            prepared = self.preparation.poll()
            if prepared is not None:
                if not self.configured() or self.native.is_playing() or not self.session.arm(prepared):
                    self.close()
                    return False
                self.started = False
                self.start_deadline = min(self.clock()+10, prepared['deadline'])
                self.native.dispatch(prepared['source'])
                # Dispatch is asynchronous and not authority over a different
                # stream. Verify immediately if Kodi reports active playback.
                if self.native.is_playing():
                    if not self.session.poll(self.native.source(), self.native.multiple()):
                        self.close()
                        return False
                    return True
                return True
            if selection is not None:
                self.preparation.start(*selection, self.request, self.resolver)
            return False
        except Exception:
            self.close()
            return False
