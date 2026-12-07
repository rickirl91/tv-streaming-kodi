"""Next-video prompt model only; deliberately no player calls or autoplay dispatch."""
import re
CID=re.compile(r'UC[A-Za-z0-9_-]{22}')
VID=re.compile(r'[A-Za-z0-9_-]{11}')
def valid(item):
    return isinstance(item,dict) and isinstance(item.get('channel'),str) and CID.fullmatch(item['channel']) and isinstance(item.get('id'),str) and VID.fullmatch(item['id'])
def suggestion(current,candidates,allowed_channels,seen=()):
    if not valid(current):return None
    seen=set(seen)|{current['id']}
    kind=current.get('format')
    if kind not in ('long','short_candidate'):return None
    # Prefer same creator; never cross format or repeat the current session.
    choices=[x for x in candidates if valid(x) and x['channel'] in allowed_channels and x['id'] not in seen and x.get('format')==kind]
    return next((x for x in choices if x['channel']==current['channel']),choices[0] if choices else None)

class NextPrompt:
    """Consumes a confirmed completion event from a future verified player adapter."""
    def __init__(self):
        self.session=None
        self.pending=None
    def begin(self,session,video):
        if not isinstance(session,str) or not session or not valid(video):raise ValueError('Invalid playback session')
        self.session=(session,dict(video));self.pending=None
    def end(self,session,event,profile,candidates,allowed_channels,seen=()):
        if self.session is None or self.session[0]!=session:return None
        current=self.session[1];self.session=None;self.pending=None
        if event!='natural_end' or profile!='ross':return None
        self.pending=suggestion(current,candidates,allowed_channels,seen)
        return self.pending
    def choose(self,decision,profile):
        # Even Play next only returns an identity for a future fresh authorization.
        item=self.pending;self.pending=None
        if decision!='play_next' or profile!='ross' or item is None:return None
        return {'channel':item['channel'],'video':item['id'],'requires_fresh_authorization':True}
    def cancel(self):
        self.session=None;self.pending=None
