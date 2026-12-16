"""Cooperative scheduler; host supplies idle and cancellation guards.
No Kodi service is registered by this module.
"""
import time

def run(monitor, idle, step, report, clock=time.monotonic):
    # Small steps keep the host responsive; idle must include profile and playback guards.
    ready_since=None
    next_run=0
    failures=0
    while not monitor.abortRequested():
        now=clock()
        if not idle():
            ready_since=None
        elif ready_since is None:
            ready_since=now
        elif now-ready_since>=60 and now>=next_run:
            def cancel():
                return monitor.abortRequested() or not idle()
            try:
                if not cancel():
                    step(cancel,limit=10)
                failures=0
                next_run=clock()+20
            except Exception as exc:
                failures=min(failures+1,6)
                next_run=clock()+min(1800,30*2**failures)
                report(type(exc).__name__)
        if monitor.waitForAbort(2):return
