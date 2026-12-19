"""Passive parent-only Xbox observation. No resolver/source execution or stop calls."""
import hashlib,json,time
from pathlib import Path
import xbmc,xbmcaddon,xbmcgui,xbmcvfs
from observation import Observer,Sample,valid_id

NAME='PETFLIX Stream Source Proof'
EXPECTED={
    'resources/lib/entry.py':'bcf6ea1b40656c03',
    'resources/lib/cloud/debrid.py':'a7826504a5fac3b0',
    'resources/lib/cloud/detonate.py':'f0efc7d4d57442ff',
}

def parent_active():
    try:
        r=json.loads(xbmc.executeJSONRPC(json.dumps({'jsonrpc':'2.0','id':1,'method':'Profiles.GetCurrentProfile'})))
        return r.get('result',{}).get('label')=='Cricky' and xbmc.getInfoLabel('System.ProfileName')=='Cricky' and all(xbmc.getCondVisibility(c) for c in ('System.HasLocks','System.HasLoginScreen')) and not xbmc.getCondVisibility('System.IsMaster')
    except Exception:return False

def installed_source():
    """Only print fixed status. Read three exact code members, not add-on settings."""
    try:
        addon=xbmcaddon.Addon('plugin.video.tmdbmovies')
        if addon.getAddonInfo('version')!='1.1.382':return 'Version differs from reviewed 1.1.382'
        root=Path(xbmcvfs.translatePath(addon.getAddonInfo('path'))).resolve()
        for rel,prefix in EXPECTED.items():
            p=root.joinpath(*rel.split('/'))
            if root not in p.resolve().parents or not p.is_file() or p.is_symlink() or p.stat().st_size>1000000:return 'Code source unavailable'
            with p.open('rb') as f:raw=f.read(1000001)
            if len(raw)>1000000 or not hashlib.sha256(raw).hexdigest().startswith(prefix):return 'Reviewed source fingerprints differ'
        return '1.1.382; three reviewed source fingerprints match'
    except Exception:return 'TMDb Movies unavailable'

class NativeObserver(xbmc.Player):
    def __init__(self):
        super().__init__();self.starts=0
    def onAVStarted(self):self.starts+=1
    def sample(self):
        playing=self.isPlaying();video=self.isPlayingVideo()
        src='';media='unknown';ids={};episode_numbers=False
        if playing and video:
            try:src=self.getPlayingFile()
            except Exception:pass
            try:
                tag=self.getVideoInfoTag()
                typ=tag.getMediaType()
                media=typ if typ in ('movie','episode','tvshow') else 'unknown'
                for kind in ('tmdb','imdb','tvdb'):
                    try:ids[kind]=valid_id(tag.getUniqueID(kind),kind)
                    except Exception:ids[kind]=False
                try:episode_numbers=type(tag.getSeason()) is int and tag.getSeason()>=0 and type(tag.getEpisode()) is int and tag.getEpisode()>0
                except Exception:pass
            except Exception:pass
        return Sample(bool(playing),bool(video),src if isinstance(src,str) else '',self.starts,xbmc.PlayList(xbmc.PLAYLIST_VIDEO).size(),media,ids.get('tmdb',False),ids.get('imdb',False),ids.get('tvdb',False),episode_numbers)

def main():
    dialog=xbmcgui.Dialog()
    if not parent_active():return
    if not dialog.yesno(NAME,'Observe one ordinary movie or TV episode in Cricky? The tool never starts or stops playback, reads no credentials and prints no playable URLs. After confirming, start a normal TMDb Movies episode within 90 seconds.'):
        return
    if not parent_active():return
    # Global window flag is a best-effort duplicate-run guard only, never authorization.
    window=xbmcgui.Window(10000);key='PETFLIX.StreamSourceProof.Running'
    if window.getProperty(key):
        dialog.ok(NAME,'Observation already running. If stale, fully restart Kodi.');return
    window.setProperty(key,'1')
    try:
        source_status=installed_source()
        player=NativeObserver();monitor=xbmc.Monitor()
        observation=Observer(time.monotonic(),player.sample())
        if not observation.result:dialog.notification(NAME,'Ready. Start one normal TMDb Movies episode.',time=5000)
        while not observation.result and not monitor.abortRequested():
            if not parent_active():
                observation.finish('PROFILE_CHANGED');break
            observation.tick(time.monotonic(),player.sample(),True)
            if not observation.result:monitor.waitForAbort(.25)
        if not observation.result:observation.finish('KODI_SHUTDOWN')
        if not parent_active() or monitor.abortRequested():return
        report=observation.report()
        dialog.textviewer(NAME,'Installed source: '+source_status+'\n\n'+'\n'.join(k+': '+str(v) for k,v in report.items())+'\n\nOnly an observed source category and native metadata are reported. This does not prove which content is playing. Stop the stream normally when finished.')
    except Exception:
        if parent_active():dialog.ok(NAME,'Observation unavailable. No playback or settings were changed by this tool.')
    finally:window.clearProperty(key)

if __name__=='__main__':main()
