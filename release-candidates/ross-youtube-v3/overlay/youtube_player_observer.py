"""Read-only, parent-supervised playback observations; never a playback grant."""
import re
from urllib.parse import urlsplit, parse_qs

VIDEO=re.compile(r'[A-Za-z0-9_-]{11}')
def classify_source(source,expected):
    # Return fixed categories only; signed URLs, tokens and local paths never leave memory.
    if not isinstance(source,str) or len(source)>8192 or not VIDEO.fullmatch(expected):
        return 'unavailable'
    try:
        u=urlsplit(source)
        if u.scheme=='plugin' and u.netloc=='plugin.video.youtube' and u.path.rstrip('/')=='/play':
            ids=parse_qs(u.query,max_num_fields=16).get('video_id',[])
            if len(ids)==1 and VIDEO.fullmatch(ids[0]):
                return 'plugin_id_match' if ids[0]==expected else 'plugin_id_mismatch'
        if u.scheme in ('http','https') and u.hostname in ('127.0.0.1','localhost','::1'):
            m=re.fullmatch(r'/mpd/([A-Za-z0-9_-]{11})\.mpd',u.path)
            if m:return 'loopback_manifest_match' if m[1]==expected else 'loopback_manifest_mismatch'
        if u.scheme in ('http','https'):return 'opaque_http'
        return 'other_source'
    except (ValueError,TypeError):return 'unavailable'

class Observation:
    def __init__(self,expected):
        if not isinstance(expected,str) or not VIDEO.fullmatch(expected):raise ValueError('Invalid video')
        self.expected=expected
        self.events=[]
        self.sources=set()
        self.playlist=False
        self.transitions=0
        self.terminal=None
        self.started=False
    def event(self,event,source=None,playlist=False):
        if self.terminal is not None:return
        if event not in ('av_started','sample','ended','stopped','error','timeout','profile_changed','aborted'):raise ValueError('Invalid event')
        if event=='av_started':
            self.started=True;self.transitions+=1
        if event in ('av_started','sample'):
            self.sources.add(classify_source(source,self.expected))
            self.playlist=self.playlist or bool(playlist)
        if event not in ('sample',) and len(self.events)<12:self.events.append(event)
        if event in ('ended','stopped','error','timeout','profile_changed','aborted'):self.terminal=event
    def report(self):
        return {'started':self.started,'start_events':self.transitions,
                'source_categories':sorted(self.sources),'playlist_multiple':self.playlist,
                'events':list(self.events),'terminal':self.terminal or 'none',
                'identity_proven':False,'child_playback_enabled':False}
