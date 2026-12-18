"""Candidate service-owned playback lifecycle.

Platform adapter must supply exclusive dispatch, actual player observations,
a profile guard, and a verified resolver. Not registered as a Kodi route.
"""
import time
from youtube_protected_prepare import prepare
from youtube_session import Session


def play_one(channel, video, profile, request, resolve_verified, player,
             monitor, clock=time.monotonic):
    dispatched = False
    def stop_owned():
        if dispatched and profile() == 'ross':
            player.stop()
    session = Session(profile, stop_owned, clock)
    try:
        if profile() != 'ross' or player.is_playing() or monitor.abortRequested():
            return False
        prepared = prepare(channel, video, profile, request, resolve_verified, clock)
        if prepared is None or player.is_playing() or monitor.abortRequested():
            return False
        if not session.arm(prepared):
            return False
        if not session.tick(prepared['source']):
            return False
        if profile() != 'ross' or player.is_playing() or monitor.abortRequested():
            return False
        dispatched = True
        player.dispatch(prepared['source'])
        started = False
        start_deadline = min(clock()+10, prepared['deadline'])
        while not monitor.abortRequested():
            if profile() != 'ross' or clock() >= session.ticket['deadline']:
                return False
            if player.is_playing():
                if not session.poll(player.source(), player.multiple()):
                    return False
                started = True
                if session.ticket['deadline']-clock() <= 10 and session.pending is None:
                    if not session.renew(request):
                        return False
            elif started:
                return True
            elif clock() >= start_deadline:
                return False
            if monitor.waitForAbort(0.25):
                return False
        return False
    except Exception:
        return False
    finally:
        session.close()
