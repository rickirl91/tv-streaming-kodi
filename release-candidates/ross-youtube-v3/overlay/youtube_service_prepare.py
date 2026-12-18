"""Service-thread coordinator. Worker results never dispatch playback."""
from queue import SimpleQueue, Empty
from threading import Thread
import time
from youtube_protected_prepare import prepare


class Preparation:
    def __init__(self, profile, clock=time.monotonic):
        self.profile, self.clock = profile, clock
        self.pending = None
        self.worker = None
        self.replies = SimpleQueue()

    def cancel(self):
        self.pending = None

    def start(self, channel, video, request, resolver):
        if self.profile() != 'ross' or self.pending is not None:
            return False
        if self.worker is not None and self.worker.is_alive():
            return False
        marker = object()
        self.pending = (marker, self.clock()+45)
        def work():
            result = None
            try:
                result = prepare(channel, video, self.profile, request,
                                 resolver, self.clock)
            except Exception:
                pass
            finally:
                self.replies.put((marker, result))
        self.worker = Thread(target=work, daemon=True)
        try:
            self.worker.start()
            return True
        except Exception:
            self.cancel()
            return False

    def poll(self):
        if self.pending is not None and (self.profile() != 'ross'
                or self.clock() >= self.pending[1]):
            self.cancel()
        while True:
            try:
                marker, result = self.replies.get_nowait()
            except Empty:
                return None
            if self.pending is None or marker is not self.pending[0]:
                continue
            self.cancel()
            if (isinstance(result, dict) and self.profile() == 'ross'
                    and self.clock() < result.get('deadline', 0)):
                return result
            return None
