"""Candidate grant validator only. No player dispatch or probe promotion."""
import re
import secrets
import time

CID = re.compile(r'UC[A-Za-z0-9_-]{22}')
VID = re.compile(r'[A-Za-z0-9_-]{11}')

class PlaybackGrant:
    def __init__(self, profile, clock=time.monotonic):
        self.profile = profile
        self.clock = clock
        self.pending = None

    def begin(self, channel, video):
        self.pending = None
        if self.profile() != 'ross' or not isinstance(channel,str) or not CID.fullmatch(channel) or not isinstance(video,str) or not VID.fullmatch(video):
            return None
        nonce = secrets.token_urlsafe(32)
        self.pending = (channel, video, nonce, self.clock())
        return {'channel':channel,'video':video,'nonce':nonce}

    def consume(self, response):
        pending, self.pending = self.pending, None
        try:
            if pending is None or self.profile() != 'ross' or not isinstance(response,dict):
                return False
            channel, video, nonce, start = pending
            issued, expires, version = (response.get(k) for k in ('issuedAt','expiresAt','policyVersion'))
            return (response.get('probeOnly') is False and response.get('authorized') is True
                    and response.get('channelId') == channel and response.get('videoId') == video
                    and response.get('nonce') == nonce and type(version) is int and 1 <= version < 2**53
                    and type(issued) is int and type(expires) is int
                    and 0 < expires-issued <= 15000
                    and 0 <= self.clock()-start < (expires-issued)/1000)
        except Exception:
            return False

    def cancel(self):
        self.pending = None
