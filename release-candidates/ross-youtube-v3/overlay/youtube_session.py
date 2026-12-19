"""Candidate session lifecycle; run in the same owner as player monitoring."""
import time
from queue import SimpleQueue
from threading import Thread
from youtube_playback_grant import PlaybackGrant


class Session:
    def __init__(self, profile, stop, clock=time.monotonic):
        self.profile, self.stop, self.clock = profile, stop, clock
        self.ticket = None
        self.pending = None
        self.replies = SimpleQueue()
        self.worker = None

    def close(self):
        ticket, self.ticket = self.ticket, None
        self.pending = None
        if ticket is not None:
            self.stop()

    def arm(self, prepared):
        if self.ticket is not None:
            self.close()
            return False
        try:
            if self.profile() != 'ross' or not self.clock() < prepared['deadline'] <= self.clock()+15:
                return False
            self.ticket = dict(prepared)
            return True
        except Exception:
            return False

    def tick(self, source, multiple=False):
        if self.ticket is None:
            return False
        if (self.profile() != 'ross' or multiple
                or self.clock() >= self.ticket['deadline']
                or source != self.ticket['source']):
            self.close()
            return False
        return True

    def renew(self, request):
        ticket = self.ticket
        if ticket is None or self.pending is not None:
            return False
        if self.worker is not None and self.worker.is_alive():
            self.close()
            return False
        if not self.tick(ticket['source']):
            return False
        grant = PlaybackGrant(self.profile, self.clock)
        selection = grant.begin(ticket['channel'], ticket['video'])
        if selection is None:
            self.close()
            return False
        start = grant.pending[3]
        marker = object()
        self.pending = (marker, ticket, grant, start)
        def work():
            try:
                if self.pending is None or self.pending[0] is not marker or self.profile() != 'ross':
                    return
                response = request('playback-grant',
                                   {'channel':selection['channel'],'video':selection['video']},
                                   nonce=selection['nonce'])
            except Exception:
                response = None
            self.replies.put((marker, response))
        try:
            self.worker = Thread(target=work, daemon=True)
            self.worker.start()
            return True
        except Exception:
            self.close()
            return False

    def poll(self, source, multiple=False):
        if not self.tick(source, multiple):
            return False
        while not self.replies.empty():
            marker, response = self.replies.get_nowait()
            if self.pending is None or self.pending[0] is not marker:
                continue
            _, ticket, grant, start = self.pending
            self.pending = None
            if (self.ticket is not ticket or not grant.consume(response)
                    or self.clock() >= ticket['deadline']
                    or response['policyVersion'] < ticket['version']):
                self.close()
                return False
            ticket['deadline'] = start + (response['expiresAt']-response['issuedAt'])/1000
            ticket['version'] = response['policyVersion']
        return self.tick(source, multiple)

