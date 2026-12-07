"""Manual parent-only observer. Does not launch videos or modify any configuration."""
import time
from pathlib import Path
from queue import SimpleQueue, Empty
import xbmc, xbmcgui, xbmcaddon, xbmcvfs
import core as c
from default import active, roots, parent
from youtube_player_observer import Observation, VIDEO

def main():
    _,guard=parent()
    guard()
    dialog=xbmcgui.Dialog()
    if not xbmc.getCondVisibility('System.AddonIsEnabled(plugin.video.youtube)'):
        dialog.ok('YouTube observation','The YouTube add-on is unavailable.');return
    expected=dialog.input('Approved video ID for observation (11 characters)').strip()
    if not VIDEO.fullmatch(expected):return
    if not dialog.yesno('Parent observation only','Stay in Cricky. Disable YouTube autoplay manually. Start the selected approved video using the existing supervised test in the next 90 seconds. Observe it until it ends, or stop it manually. No settings or child permissions will change. Continue?'):return
    observe(expected,guard,dialog)

def observe(expected,guard,dialog,launch_one=None):
    """Observe one existing, freshly authorised parent handoff. No Ross dispatch."""
    if not isinstance(expected,str) or not VIDEO.fullmatch(expected):raise ValueError('Invalid video')
    guard()
    master=roots()[1]
    registry=c.registry(master)
    def same_parent():
        try:
            return active()=='cricky' and roots()[1]==master and Path(xbmcvfs.translatePath('special://profile/')).resolve()==master and c.registry(master)==registry
        except Exception:return False
    events=SimpleQueue()
    class Listener(xbmc.Player):
        def onAVStarted(self):events.put('av_started')
        def onPlayBackEnded(self):events.put('ended')
        def onPlayBackStopped(self):events.put('stopped')
        def onPlayBackError(self):events.put('error')
    player=Listener()
    monitor=xbmc.Monitor()
    data=Observation(expected)
    version=xbmcaddon.Addon('plugin.video.youtube').getAddonInfo('version')
    if not isinstance(version,str) or len(version)>50 or any(x not in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789.+~-_' for x in version):version='unknown'
    boot=time.monotonic();end=boot+90
    if launch_one is not None:
        guard()
        if not same_parent():return False
        launch_one()
    else:dialog.notification('YouTube observation','Ready. Start one approved video in Cricky.',xbmcgui.NOTIFICATION_INFO,4000)
    while data.terminal is None:
        if not same_parent():data.event('profile_changed');break
        if monitor.abortRequested():data.event('aborted');break
        if time.monotonic()>=end:data.event('timeout');break
        try:
            while True:
                event=events.get_nowait()
                if event=='av_started':
                    # Observe the playing source in memory only, never log it.
                    try:source=player.getPlayingFile()
                    except RuntimeError:source=None
                    playlist=xbmc.PlayList(xbmc.PLAYLIST_VIDEO).size()>1 or xbmc.PlayList(xbmc.PLAYLIST_MUSIC).size()>1
                    data.event(event,source,playlist)
                    if data.transitions==1:end=time.monotonic()+3600
                else:data.event(event)
        except Empty:pass
        if data.started and data.terminal is None and player.isPlaying():
            try:data.event('sample',player.getPlayingFile(),xbmc.PlayList(xbmc.PLAYLIST_VIDEO).size()>1 or xbmc.PlayList(xbmc.PLAYLIST_MUSIC).size()>1)
            except RuntimeError:pass
        if data.terminal is None and monitor.waitForAbort(.25):data.event('aborted')
    # Never present a parent diagnostic in a child profile; no playback dispatch.
    if same_parent() and not monitor.abortRequested():
        report=data.report()
        dialog.textviewer('YouTube observation — parent only','Add-on version: '+version+'\n'+'\n'.join(k+': '+str(v) for k,v in report.items())+'\n\nA matching ID is a diagnostic signal, not proof of decoded video identity. No child playback is enabled.')
    return data.started

if __name__=='__main__':
    try:main()
    except Exception:pass
