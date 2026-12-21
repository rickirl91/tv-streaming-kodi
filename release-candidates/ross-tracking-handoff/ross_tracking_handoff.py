"""One exact selected identity, supplied to the existing Kodi player.

Matches TMDb Helper 6.22.9's PlayerStringMovie/Episode contract. No Trakt
request, credential, provider setting, stream resolution or policy changes.
The ListItem describes the requested title; it is not content verification.
"""
import json,re,uuid

HELPER='plugin.video.themoviedb.helper'
VERSION='6.22.9'
PROPERTY='TMDbHelper.PlayerInfoString'
OWNER='TVStreaming.Ross.Media.NativeIdentityOwner'
STATUS='TVStreaming.Ross.Media.NativeIdentityStatus'

def require(ok):
    if not ok:raise ValueError('Unverified playback identity')

def positive(v,limit=999999999):
    return type(v) is int and 0<v<=limit

def prepare(identity,fields,gui,path):
    require(type(identity) is dict and type(fields) is dict)
    kind=identity['kind'];require(kind in ('movie','tv'))
    ident=fields['tmdb'];require(positive(ident) and identity['key']==kind+':'+str(ident))
    imdb=fields['imdb'];require(type(imdb) is str and bool(re.fullmatch(r'tt[0-9]{7,12}',imdb)))
    if kind=='movie':
        require(set(fields)=={'tmdb','imdb','title','year'} and fields['title']==identity['title'] and fields['year']==int(identity['date'][:4]))
        info={'mediatype':'movie','title':identity['title'],'year':fields['year']}
        ids={'tmdb':str(ident),'imdb':imdb}
        payload={'tmdb_type':'movie','tmdb_id':str(ident),'imdb_id':imdb}
    else:
        s,e,epid=identity['season'],identity['episode'],identity['episode_id']
        require(positive(s,100) and positive(e,1000) and positive(epid))
        require(set(fields)=={'tmdb','imdb','title','showname','season','episode'} and fields['title']==identity['episode_title'] and fields['showname']==identity['title'] and fields['season']==s and fields['episode']==e)
        info={'mediatype':'episode','title':identity['episode_title'],'tvshowtitle':identity['title'],'season':s,'episode':e,'year':int(identity['episode_date'][:4]),'premiered':identity['episode_date']}
        ids={'tmdb':str(epid),'tvshow.tmdb':str(ident),'tvshow.imdb':imdb}
        payload={'tmdb_type':'episode','tmdb_id':str(ident),'imdb_id':imdb,'season':s,'episode':e}
    li=gui.ListItem(label=info['title'],path=path,offscreen=True)
    li.setInfo('video',info)
    li.getVideoInfoTag().setUniqueIDs(ids,'tmdb')
    li.setProperty('tmdb_type',payload['tmdb_type'])
    li.setProperty('tmdb_id',str(ident))
    li.setProperty('IsPlayable','true')
    return li,json.dumps(payload,separators=(',',':'),sort_keys=True)

class Lease:
    def __init__(self,window,payload):
        self.window=window;self.payload=payload;self.owner=uuid.uuid4().hex;self.armed=False
    def arm(self,guard):
        require(guard() is True)
        # Native Helper replaces the previous player identity for a new
        # playback. Never take over another PETFLIX lease.
        require(not self.window.getProperty(OWNER))
        self.armed=True
        try:
            self.window.setProperty(OWNER,self.owner)
            self.window.setProperty(PROPERTY,self.payload)
            require(self.window.getProperty(OWNER)==self.owner and self.window.getProperty(PROPERTY)==self.payload)
            require(guard() is True)
        except Exception:
            self.close()
            raise
    def close(self):
        if not self.armed:return
        try:
            if self.window.getProperty(OWNER)==self.owner:
                if self.window.getProperty(PROPERTY)==self.payload:self.window.clearProperty(PROPERTY)
                self.window.clearProperty(OWNER)
        finally:self.armed=False

def launch(runtime,session,identity,fields,path,guard):
    """True means dispatch attempted. False means unsupported, not dispatched."""
    try:
        details=runtime.rpc('Addons.GetAddonDetails',{'addonid':HELPER,'properties':['enabled','version']}).get('addon',{})
        if details.get('addonid')!=HELPER or details.get('version')!=VERSION or details.get('enabled') is not True:
            runtime.window.setProperty(STATUS,'HELPER_VERSION_NOT_REVIEWED');return False
        import xbmcgui
        li,payload=prepare(identity,fields,xbmcgui,path)
        lease=Lease(runtime.window,payload)
        require(not runtime.player.isPlaying() and guard() is True)
        session.handoff=lease
        lease.arm(lambda: not runtime.player.isPlaying() and guard() is True)
    except Exception:
        if session.handoff:session.handoff.close();session.handoff=None
        runtime.window.setProperty(STATUS,'METADATA_HANDOFF_NOT_PREPARED')
        # A failed guard must not dispatch the existing path either.
        require(guard() is True and not runtime.player.isPlaying() and not runtime.window.getProperty(OWNER))
        return False
    # Same exact already-rendered route; only ListItem metadata is different.
    # No automatic retry after this call; the resolver owns actual playback.
    runtime.window.setProperty(STATUS,'NATIVE_IDENTITY_PREPARED')
    runtime.player.play(path,li)
    return True
