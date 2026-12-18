"""Candidate session lifecycle; run in the same owner as player monitoring."""
import time
from youtube_playback_grant import PlaybackGrant


class Session:
    def __init__(self, profile, stop, clock=time.monotonic):
        self.profile, self.stop, self.clock = profile, stop, clock
        self.ticket = None

    def close(self):
        ticket, self.ticket = self.ticket, None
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
        if ticket is None:
            return False
        try:
            if not self.tick(ticket['source']):
                return False
            grant = PlaybackGrant(self.profile, self.clock)
            selection = grant.begin(ticket['channel'], ticket['video'])
            if selection is None:
                self.close()
                return False
            start = self.clock()
            response = request('playback-grant',
                               {'channel':ticket['channel'],'video':ticket['video']},
                               nonce=selection['nonce'])
            if self.ticket is not ticket:
                return False
            if (not grant.consume(response) or self.clock() >= ticket['deadline']
                    or response['policyVersion'] < ticket['version']):
                self.close()
                return False
            ticket['deadline'] = start + (response['expiresAt']-response['issuedAt'])/1000
            ticket['version'] = response['policyVersion']
            return True
        except Exception:
            if self.ticket is ticket:
                self.close()
            return False
