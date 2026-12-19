"""Non-dispatching, non-authorizing native player observation for a parent test."""
from dataclasses import dataclass
from urllib.parse import urlsplit, parse_qsl
import ipaddress,re

# Fixed labels only. Host matching is a heuristic, not origin authentication.
FAMILIES = {
    'Real-Debrid': ('real-debrid.com',),
    'TorBox': ('torbox.app',),
    'Premiumize': ('premiumize.me',),
    'Offcloud': ('offcloud.com',),
    'AllDebrid': ('alldebrid.com','alldebrid.net'),
    'Debrid-Link': ('debrid-link.com','debrid-link.fr','debrid.link'),
    'YouTube': ('googlevideo.com','youtube.com','youtu.be'),
}
KNOWN_ADDONS = {'plugin.video.tmdbmovies':'TMDb Movies','plugin.video.youtube':'YouTube'}
ID_FIELDS = frozenset(('tmdb','tmdb_id','tmdbid','imdb','imdb_id','tvdb','tvdb_id','movie_id','show_id','episode_id','season','season_number','episode','episode_number'))

def host_match(host,root):
    return host==root or host.endswith('.'+root)

def source_kind(raw):
    """Never emit the host, path, query, credentials, or a reversible fingerprint."""
    if not isinstance(raw,str) or not raw or len(raw)>16384:return 'Unavailable'
    value=raw.split('|',1)[0]
    try:
        p=urlsplit(value);scheme=p.scheme.lower();host=(p.hostname or '').lower().rstrip('.')
        if scheme in ('http','https'):
            if not host:return 'Opaque HTTP'
            if host=='localhost':return 'Loopback HTTP ('+scheme.upper()+')'
            try:
                addr=ipaddress.ip_address(host)
                if addr.is_loopback:return 'Loopback HTTP ('+scheme.upper()+')'
                if addr.is_private or addr.is_link_local:return 'Private network HTTP ('+scheme.upper()+')'
                return 'Opaque HTTP ('+scheme.upper()+')'
            except ValueError:pass
            for name,domains in FAMILIES.items():
                if any(host_match(host,domain) for domain in domains):return name+' CDN/host ('+scheme.upper()+')'
            return 'Opaque HTTP ('+scheme.upper()+')'
        if scheme=='plugin':return KNOWN_ADDONS.get(host,'Other add-on')+' plugin route'
        if scheme in ('smb','nfs'):return 'Network file'
        if scheme in ('file','special') or re.match(r'^[A-Za-z]:[\\/]',value) or value.startswith(('/','\\\\')):return 'Local file'
        if scheme in ('rtmp','rtsp','udp','tcp'):return 'Other network stream'
    except (ValueError,TypeError,UnicodeError):pass
    return 'Unclassified source'

def identity_fields(raw):
    """Count recognised query *names only*, never values; presence is not proof."""
    try:
        if not isinstance(raw,str) or len(raw)>16384:return 0
        query=urlsplit(raw.split('|',1)[0]).query
        pairs=parse_qsl(query,keep_blank_values=True,max_num_fields=100)
        return len({k.lower() for k,v in pairs if k.lower() in ID_FIELDS})
    except (ValueError,TypeError,UnicodeError):return 0

def valid_id(value,kind):
    if not isinstance(value,str):return False
    return bool(re.fullmatch(r'tt[0-9]{5,12}' if kind=='imdb' else r'[1-9][0-9]{0,8}',value))

@dataclass(frozen=True)
class Sample:
    playing: bool
    video: bool
    source: str
    starts: int
    playlist: int
    media_type: str='unknown'
    tmdb: bool=False
    imdb: bool=False
    tvdb: bool=False
    episode_numbers: bool=False

class Observer:
    """One bounded observation, never a playback permit. No raw fields in report."""
    def __init__(self,now,baseline):
        self.started_at=now
        self.base_starts=baseline.starts
        self.phase='waiting'
        self.first_source=None
        self.first_kind='Unavailable'
        self.first_fields=0
        self.metadata=None
        self.first_at=None
        self.result=None
        self.max_starts=0
        self.max_playlist=max(0,baseline.playlist)
        if baseline.playing or baseline.video or baseline.playlist>1:self.finish('NOT_IDLE')

    def finish(self,reason):
        self.result=reason;self.phase='done'
        # Source comparison is in memory only, and the raw reference is released.
        self.first_source=None

    def tick(self,now,sample,allowed=True):
        if self.phase=='done':return self.result
        if not allowed:self.finish('PROFILE_CHANGED');return self.result
        delta=sample.starts-self.base_starts
        self.max_starts=max(self.max_starts,delta)
        self.max_playlist=max(self.max_playlist,sample.playlist)
        if delta<0 or delta>1:self.finish('MULTIPLE_OR_INVALID_AVSTARTS');return self.result
        if sample.playlist>1:self.finish('MULTIPLE_PLAYLIST_ITEMS');return self.result
        if self.phase=='waiting':
            if sample.playing and sample.video and sample.source:
                self.phase='observing'
                self.first_source=sample.source
                self.first_kind=source_kind(sample.source)
                self.first_fields=identity_fields(sample.source)
                self.metadata=(sample.media_type,sample.tmdb,sample.imdb,sample.tvdb,sample.episode_numbers)
                self.first_at=now
            elif now-self.started_at>=90:self.finish('NO_VIDEO_OBSERVED')
        else:
            if not sample.playing or not sample.video:self.finish('ENDED_BEFORE_OBSERVATION')
            elif sample.source!=self.first_source:self.finish('SOURCE_CHANGED')
            elif now-self.first_at>=8:
                self.finish('STABLE_SOURCE_OBSERVED' if delta==1 else 'STABLE_SOURCE_NO_AVSTART_CALLBACK')
        return self.result

    def report(self):
        media,tmdb,imdb,tvdb,ep=self.metadata or ('unknown',False,False,False,False)
        return {
            'Result':self.result or 'NOT_COMPLETE',
            'Source family':self.first_kind,
            'AVStarted events':self.max_starts,
            'Maximum video playlist items':self.max_playlist,
            'Native media label':media if media in ('movie','episode','tvshow') else 'unknown',
            'Native TMDb ID present':bool(tmdb),
            'Native IMDb ID present':bool(imdb),
            'Native TVDb ID present':bool(tvdb),
            'Native season/episode numbers present':bool(ep),
            'Recognised source query field names':self.first_fields,
            'Provider identity verified':False,
            'Child authorization granted':False,
        }
