import xbmc
import scheduler
if __name__=='__main__':
    monitor=xbmc.Monitor()
    if monitor.waitForAbort(300):raise SystemExit
    while not monitor.waitForAbort(30):
        try:scheduler.tick(monitor.abortRequested)
        except Exception:pass # fail closed; no secret-bearing logs or popup
