"""Nonblocking service controller. Call tick before legacy watchdog each cycle.
True means this controller owns the current playback check, not a global bypass.
Requires explicitly configured trusted resolver and grant reader.
"""
import time
from youtube_selection import Mailbox, heartbeat, READY
from youtube_service_prepare import Preparation
from youtube_native_player import NativePlayer
from youtube_session import Session


class Controller:
    def __init__(self, window, player, kodi, profile, request, resolver, clock=time.monotonic):
        self.profile, self.request, self.resolver, self.clock = profile, request, resolver, clock
        self.window = window
        window.clearProperty(READY)
        self.mailbox = Mailbox(window, profile, clock)
        self.preparation = Preparation(profile, clock)
        self.native = NativePlayer(player, kodi, profile)
        self.session = Session(profile, self.native.stop, clock)
        self.started = False
        self.start_deadline = 0

    def close(self):
        self.window.clearProperty(READY)
        self.preparation.cancel()
        self.session.close()
        self.started = False

    def tick(self):
        try:
            selection = self.mailbox.take()
            if self.profile() != 'ross':
                self.close()
                return False
            heartbeat(self.window, self.clock)
            if self.session.ticket is not None:
                ticket = self.session.ticket
                if self.clock() >= ticket['deadline']:
                    self.close()
                    return False
                if self.native.is_playing():
                    if not self.session.poll(self.native.source(), self.native.multiple()):
                        return False
                    new_start = self.native.player.consume_start()
                    if self.started and new_start:
                        self.close()
                        return False
                    self.started = self.started or new_start
                    if not self.started and self.clock() >= self.start_deadline:
                        self.close()
                        return False
                    if ticket['deadline']-self.clock() <= 10 and self.session.pending is None:
                        if not self.session.renew(self.request):
                            return False
                    return True
                if self.started or self.clock() >= self.start_deadline:
                    self.close()
                    return False
                return True
            if self.native.is_playing():
                self.preparation.cancel()
                return False
            prepared = self.preparation.poll()
            if prepared is not None:
                if not self.session.arm(prepared):
                    return False
                self.started = False
                self.start_deadline = min(self.clock()+10, prepared['deadline'])
                self.native.dispatch(prepared['source'])
                return True
            if selection is not None:
                self.preparation.start(*selection, self.request, self.resolver)
            return False
        except Exception:
            self.close()
            return False
