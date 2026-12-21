"""Observe the native Helper identity handoff; do not write any Helper property."""
import json,re,time
PROP='TMDbHelper.PlayerInfoString'
MODULE='script.module.tmdbhelper.sync.trakt'
VALID_ID=re.compile(r'^[1-9][0-9]{0,9}$')
def ident(value):
    s=str(value)
    return s if VALID_ID.fullmatch(s) else None

def identity(raw):
    if not raw:return None
    if not isinstance(raw,str) or len(raw)>4096:return None
    try:
        value=json.loads(raw)
        kind=value.get('tmdb_type')
        tmdb=ident(value.get('tmdb_id'))
        if not tmdb:return None
        if kind=='movie':return ('movie',tmdb,None,None)
        if kind in ('episode','season','tv'):
            s=ident(value.get('season'));e=ident(value.get('episode'))
            if s and e:return ('tv',tmdb,s,e)
    except (ValueError,TypeError,AttributeError):pass
    return None

def item_identity(tag):
    kind=tag.getMediaType()
    if kind=='movie':
        tmdb=ident(tag.getUniqueID('tmdb'))
        if tmdb:return ('movie',tmdb,None,None)
    elif kind=='episode':
        tmdb=ident(tag.getUniqueID('tvshow.tmdb'))
        s=ident(tag.getSeason());e=ident(tag.getEpisode())
        if tmdb and s and e:return ('tv',tmdb,s,e)
    return None

def classify(raw,actual):
    expected=identity(raw)
    if not raw:return 'missing'
    if expected is None:return 'present but incomplete'
    if actual is None:return 'present; actual Kodi identity incomplete'
    return 'matches exact Kodi identity' if expected==actual else 'does not match exact Kodi identity'

def module_status(xbmc,xbmcaddon):
    if not xbmc.getCondVisibility('System.AddonIsEnabled('+MODULE+')'):
        return 'not enabled or not installed'
    try:
        return 'enabled; saved token present' if bool(xbmcaddon.Addon(MODULE).getSetting('token').strip()) else 'enabled; saved token empty'
    except Exception:return 'enabled; saved token status unavailable'

def run(xbmc,xbmcgui,xbmcaddon,active,guard):
    d=xbmcgui.Dialog();w=xbmcgui.Window(10000);key='TVStreaming.TraktAudit.Playback.'+active
    if not d.yesno('PETFLIX playback audit','Start a 90-second observation? Return Home, play an approved movie or episode for at least 20 seconds, then stop. No viewing activity is sent by this audit.'):return
    guard()
    if xbmc.Player().isPlaying():d.ok('PETFLIX playback audit','Stop playback before starting.');return
    if w.getProperty(key+'.Busy'):d.ok('PETFLIX playback audit','An observation is already running.');return
    w.setProperty(key+'.Busy','1')
    try:
        w.clearProperty(key)
        before='present' if w.getProperty(PROP) else 'missing'
        mod=module_status(xbmc,xbmcaddon)
        player=xbmc.Player();monitor=xbmc.Monitor();deadline=time.monotonic()+90
        started=None;samples=0;states=set();actual_states=set();duration_seen=False
        d.notification('PETFLIX audit','Return Home and start playback now.')
        while time.monotonic()<deadline and not monitor.abortRequested():
            guard()
            if player.isPlayingVideo():
                if started is None:started=time.monotonic()
                try:
                    actual=item_identity(player.getVideoInfoTag())
                    actual_states.add('complete' if actual else 'incomplete')
                    states.add(classify(w.getProperty(PROP),actual))
                    duration_seen=duration_seen or player.getTotalTime()>0
                    samples+=1
                except (RuntimeError,AttributeError,ValueError,TypeError):states.add('sample unavailable')
                if time.monotonic()-started>=15:break
            elif started is not None:break
            if monitor.waitForAbort(1):return
        guard()
        report='\n'.join([active+' playback observation','Trakt provider module: '+mod,
            'Native identity before playback: '+before,'Playback video samples: '+str(samples),
            'Kodi item identity: '+(', '.join(sorted(actual_states)) or 'not observed'),
            'Helper scrobble identity during playback: '+(', '.join(sorted(states)) or 'not observed'),
            'Positive duration observed: '+('yes' if duration_seen else 'no'),
            'No raw title, IDs, stream URLs, credentials or account data displayed. No scrobble submitted.'])
        w.setProperty(key,report)
        d.notification('PETFLIX audit','Observation complete. Open audit to view report.')
    finally:w.clearProperty(key+'.Busy')

def report(xbmcgui,active,guard):
    guard()
    d=xbmcgui.Dialog();w=xbmcgui.Window(10000)
    value=w.getProperty('TVStreaming.TraktAudit.Playback.'+active)
    d.textviewer('PETFLIX playback audit',value or 'No completed observation in this profile yet.')
