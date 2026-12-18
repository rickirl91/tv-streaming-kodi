"""Untrusted selection mailbox. A selection is never playback authority."""
import re
import json
import time
import secrets

PROPERTY = 'TVStreaming.Ross.YouTube.Selection'
CHANNEL = re.compile(r'UC[A-Za-z0-9_-]{22}')
VIDEO = re.compile(r'[A-Za-z0-9_-]{11}')
NONCE = re.compile(r'[A-Za-z0-9_-]{43}')


def encode(channel, video, clock=time.monotonic):
    if not CHANNEL.fullmatch(channel) or not VIDEO.fullmatch(video):
        raise ValueError('Invalid selection')
    return json.dumps(dict(channel=channel, video=video,
                           nonce=secrets.token_urlsafe(32), at=clock()),
                      separators=(',', ':'))


class Mailbox:
    def __init__(self, window, profile, clock=time.monotonic):
        self.window, self.profile, self.clock = window, profile, clock
        self.seen = {}
        self.window.clearProperty(PROPERTY)

    def take(self):
        raw = self.window.getProperty(PROPERTY)
        self.window.clearProperty(PROPERTY)
        now = self.clock()
        self.seen = {k:v for k,v in self.seen.items() if now-v <= 10}
        if self.profile() != 'ross' or not raw or len(raw)>512:
            return None
        try:
            item = json.loads(raw)
            if set(item) != {'channel','video','nonce','at'}:
                return None
            if not (CHANNEL.fullmatch(item['channel']) and VIDEO.fullmatch(item['video'])
                    and NONCE.fullmatch(item['nonce'])
                    and type(item['at']) in (int,float)
                    and 0 <= now-item['at'] <= 5):
                return None
            if item['nonce'] in self.seen or len(self.seen)>=64:
                return None
            self.seen[item['nonce']] = now
            return item['channel'], item['video']
        except (ValueError, TypeError, KeyError):
            return None
