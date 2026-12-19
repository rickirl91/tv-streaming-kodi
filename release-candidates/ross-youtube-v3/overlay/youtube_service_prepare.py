"""Service-thread coordinator. Worker results never dispatch playback."""
from queue import SimpleQueue, Empty
from threading import Thread, Event
import time
from youtube_protected_prepare import prepare


class Preparation:
    def __init__(self, profile, clock=time.monotonic):
        self.profile, self.clock = profile, clock
        self.pending = None
        self.worker = None
        self.replies = SimpleQueue()

    def cancel(self):
        pending, self.pending = self.pending, None
        if pending is not None:
            pending[2].set()

    def start(self, channel, video, request, resolver):
        if self.profile() != 'ross' or self.pending is not None:
            return False
        if self.worker is not None and self.worker.is_alive():
            return False
        marker, cancelled = object(), Event()
        deadline = self.clock()+45
        self.pending = (marker, deadline, cancelled)

        def guarded_profile():
            if cancelled.is_set() or self.clock() >= deadline:
                return None
            return self.profile()

        def guard():
            if guarded_profile() != 'ross':
                raise RuntimeError('Preparation cancelled')

        def guarded_request(*args, **kwargs):
            guard()
            result = request(*args, **kwargs)
            guard()
            return result
        guarded_request.schema_version = getattr(request, 'schema_version', None)

        def guarded_resolver(*args, **kwargs):
            guard()
            result = resolver(*args, **kwargs)
            guard()
            return result

        def work():
            result = None
            try:
                result = prepare(channel, video, guarded_profile, guarded_request,
                                 guarded_resolver, self.clock)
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
