"""Bound the wait for the existing curated service; never dispatch or retry."""
import time

IDLE_READY='TVStreaming.Ross.Media.Catalogue.IdleReady'
READY='TVStreaming.Ross.Media.Catalogue.Ready'
MAILBOX='TVStreaming.Ross.Media.Catalogue.Selection'

def fresh(value,now):
    return type(value) is str and value.isdecimal() and len(value)<=12 and 0<=now-int(value)<=2

def ready(window,now=None):
    now=int(time.time()) if now is None else now
    return (fresh(window.getProperty(IDLE_READY),now) and fresh(window.getProperty(READY),now)
            and not window.getProperty(MAILBOX))

def wait(window,guard,monitor,clock=time.monotonic,timeout=12):
    until=clock()+timeout
    # Bound number of checks as well as elapsed time.
    for _ in range(49):
        if monitor.abortRequested() or not guard():return 'CANCELLED'
        if ready(window):return 'READY'
        if clock()>=until:break
        if monitor.waitForAbort(0.25):return 'CANCELLED'
    return 'TIMEOUT'
