"""Ross-only generated native hub and refresh coordinator. No playback authority."""
import re
import time
import core as c
from urllib.parse import urlencode

MAX_CHANNELS = 100
REVISION_PROPERTY = 'TVStreaming.Ross.YouTube.Revision'
REVISION_EXPR = '$INFO[Window(Home).Property('+REVISION_PROPERTY+')]'
NODE = c.node('1104widgets')
ENABLED = 'addon_data/'+c.ID+'/youtube-dynamic-enabled.json'
BUILD_ATTEMPT = 'addon_data/'+c.ID+'/youtube-dynamic-build-attempt.txt'
POLL = 60
BUILD_COOLDOWN = 300
BUILD_TIME = 'addon_data/'+c.ID+'/youtube-dynamic-build-time.txt'
UPLOAD_REFRESH = 300
CHANNEL_ID = re.compile(r'UC[A-Za-z0-9_-]{22}')


def label(value):
    import youtube_miami as y
    # Labels are consumed by the skin template engine, not just ListItem rendering.
    return y.clean_text(re.sub(r'[\[\]{}$<>]', ' ', value if isinstance(value,str) else ''),150) or 'Approved channel'


def home_row(name, section, channel=None, style='Landscape'):
    if style not in ('Landscape','Board'):raise ValueError('Invalid widget style')
    params={'youtube':section,'view':'home'}
    if channel is not None:params['channel']=channel
    return dict(c.row(name,c.URL+'?'+urlencode(params)+'&rev='+REVISION_EXPR),widget_style=style)


def rows(channels, has_favourites=False, recent=(), schema=2):
    if not isinstance(channels,dict) or len(channels)>(MAX_CHANNELS if schema==3 else 32):raise ValueError('Invalid channel count')
    style='Board' if schema==3 else 'Landscape'
    result=[home_row('Your Channels','channels',style=style),home_row('Latest Videos','latest',style=style)]
    if schema==3:result.extend([home_row('Discover','discover',style=style),home_row('Shorts & short videos','shorts',style=style),home_row('Other uploads','unknown',style=style)])
    if has_favourites:result.append(home_row('Favourites','favourites',style=style))
    from youtube_order import ordered as order_channels
    ordered=order_channels(channels,recent)
    for key,value in ordered:
        if not isinstance(key,str) or not CHANNEL_ID.fullmatch(key) or not isinstance(value,dict) or value.get('channelId')!=key:raise ValueError('Invalid channel identity')
        if schema==3 and value.get('placement')!='subscribed':raise ValueError('Unexpected Home placement')
        result.append(home_row(label(value.get('title')),'wall',key,style))
    return result


def valid_rows(value):
    """Only exact generated paths, fixed revision expression, and safe labels."""
    if not isinstance(value,list) or not 2<=len(value)<=MAX_CHANNELS+6:return False
    style=value[0].get('widget_style') if isinstance(value[0],dict) else None
    if style not in ('Landscape','Board'):return False
    if value[:2]!=[home_row('Your Channels','channels',style=style),home_row('Latest Videos','latest',style=style)]:return False
    tail=value[2:];seen=set()
    next_mode=bool(tail and tail[0]==home_row('Discover','discover',style=style))
    if next_mode:
        tail=tail[1:]
        formats=[home_row('Shorts & short videos','shorts',style=style),home_row('Other uploads','unknown',style=style)]
        if tail[:2]==formats:tail=tail[2:]
    if style=='Board' and not next_mode:return False
    if len(value)>(MAX_CHANNELS+6 if next_mode else 35):return False
    if tail and tail[0]==home_row('Favourites','favourites',style=style):tail=tail[1:]
    for item in tail:
        if not isinstance(item,dict) or not isinstance(item.get('label'),str) or not isinstance(item.get('path'),str):return False
        title=item['label'];path=item['path']
        m=re.fullmatch(re.escape(c.URL+'?youtube=wall&view=home&channel=')+r'(UC[A-Za-z0-9_-]{22})'+re.escape('&rev='+REVISION_EXPR),path)
        if not m or m[1] in seen or label(title)!=title or item!=home_row(title,'wall',m[1],style):return False
        seen.add(m[1])
    return True


def enabled(root):
    return c.read(root,ENABLED)==b'{"enabled":true}\n'


def read_rows(root):
    raw=c.read(root,NODE);value=c.load(raw) if raw is not None else []
    c.check_hub_node('1104widgets',value,'personal')
    return raw,value


def policy_snapshot(request,root,guard):
    import youtube_miami as y
    response=request('channels')
    schema=getattr(request,'schema_version',2)
    channels=y.validate_channels(response,root,guard,schema,'home')
    # The reader's deployed response shape may not expose a version. If absent,
    # invalidate at the bounded polling cadence rather than invent a version.
    version=response.get('policyVersion')
    if type(version) is not int or not 1<=version<2**53:version=None
    has_favourites=False
    if y.favourites(root):
        eligible,_,_,_=y.fetch_page(request,root,guard,'favourites',channels=channels)
        has_favourites=bool(eligible)
    from youtube_order import preference
    return rows(channels,has_favourites,preference(root),schema),version


class Refresh:
    """Pure coordinator: revision updates are cheap; structural rebuilds are deferred."""
    def __init__(self):
        self.due=0;self.last_refresh=None;self.signature=None;self.desired=None
        self.applied=None;self.serial=0;self.was_hub=False;self.available=False
    def poll_due(self,now,hub):
        # Entering the hub triggers a fresh check, but rapid toggling cannot hammer the Worker.
        enter=hub and not self.was_hub;self.was_hub=hub
        return now>=self.due or (enter and now>=self.due-POLL+10)
    def accept(self,now,desired,version,available=True):
        self.due=now+POLL
        signature=(available,version,repr(desired))
        refresh=(self.signature!=signature or self.last_refresh is None
                 or (available and (version is None or now-self.last_refresh>=UPLOAD_REFRESH)))
        self.signature=signature;self.available=available
        # Outages hide catalogue contents via revision, not structural skin rebuilds.
        if available:self.desired=desired
        if refresh:self.last_refresh=now;self.serial+=1
        return refresh
    def needs_build(self):
        return self.available and self.desired is not None and self.applied!=self.desired


def service(stop):
    # Separate from the playback watchdog; HTTPS timeouts must never block it.
    import xbmc,xbmcgui
    from default import active,ross_context,roots,memory
    import stability
    import youtube_miami as y
    import youtube_order
    import youtube_cache
    state=None;identity=None;pending_revision=False
    boot=time.monotonic();last_build=-BUILD_COOLDOWN
    def clear():
        xbmcgui.Window(10000).clearProperty(REVISION_PROPERTY)
        youtube_cache.invalidate()
    try:
        while not stop.wait(2):
            try:
                if active()!='ross' or xbmc.getSkinDir()!='skin.arctic.fuse.3':
                    if identity is not None:clear();youtube_order.clear()
                    state=None;identity=None;pending_revision=False;continue
                if xbmc.Player().isPlaying():continue
                root=ross_context();master=roots()[1]
                if c.home_stage(root)!='personal' or not enabled(root):
                    if identity is not None:clear();youtube_order.clear()
                    state=None;identity=None;pending_revision=False;continue
                if identity!=(root,master):
                    identity=(root,master);state=Refresh();last_build=-BUILD_COOLDOWN;pending_revision=False
                wid=xbmcgui.getCurrentWindowId();hub=wid in (1104,11104)
                now=time.monotonic()
                if (hub or wid==10000 or state.signature is None) and state.poll_due(now,hub):
                    try:
                        desired,version=policy_snapshot(y.request_for(master),root,ross_context)
                        available=True
                    except Exception:
                        desired,version=rows({}),None;available=False
                    if stop.is_set() or ross_context()!=root or roots()[1]!=master or not enabled(root):continue
                    changed=state.accept(time.monotonic(),desired,version,available)
                    if changed:youtube_cache.invalidate()
                    pending_revision=changed or pending_revision
                elif not hub:state.was_hub=False
                # Fresh plugin calls are always independently authenticated. A revision only
                # invalidates YouTube widget paths, never a playback grant or cached policy.
                if pending_revision and hub:
                    if ross_context()!=root or not enabled(root):continue
                    xbmcgui.Window(10000).setProperty(REVISION_PROPERTY,str(int(time.time()*1000))+'-'+str(state.serial))
                    pending_revision=False
                # Do not rebuild on every poll. Only change the native structure when needed,
                # and avoid reloading the skin over a dialog, active navigation or low memory.
                if not state.needs_build() or now-last_build<BUILD_COOLDOWN or now-boot<30:continue
                # Never reload the active YouTube hub or other tabs.
                if xbmcgui.getCurrentWindowId()!=10000:continue
                try:prior=float(c.read(root,BUILD_TIME) or 0)
                except ValueError:prior=0
                if 0<=time.time()-prior<BUILD_COOLDOWN:continue
                if xbmcgui.getCurrentWindowId() not in (10000,1104,11104) or xbmcgui.getCurrentWindowDialogId() not in (0,9999):continue
                if xbmc.getGlobalIdleTime()<20 or stability.low_memory(memory()):continue
                if not xbmc.getCondVisibility('System.AddonIsEnabled(script.skinvariables)') or xbmc.getInfoLabel('Skin.String(SkinVariables.SkinUser)'):continue
                raw,existing=read_rows(root)
                if ross_context()!=root or roots()[1]!=master or not enabled(root) or stop.is_set():continue
                desired_raw=c.dump(state.desired)
                # Persist the attempted digest to avoid ReloadSkin -> service restart loops.
                # This is NOT a successful-render marker; manual rebuild is the fallback.
                build_key=(c.tx.digest(desired_raw)+'\n').encode('ascii')
                if existing==state.desired and c.read(root,BUILD_ATTEMPT)==build_key:
                    state.applied=state.desired;continue
                if existing!=state.desired:
                    # Single atomic replacement of our own strictly validated node. The fixed
                    # layout can be restored by Cricky; no other hub or profile is touched.
                    if c.read(root,NODE)!=raw:continue
                    c.tx.write(c.path(root,NODE),desired_raw)
                    if c.read(root,NODE)!=desired_raw:raise OSError('Row save failed')
                if ross_context()!=root or not enabled(root) or stop.is_set():continue
                if xbmc.getGlobalIdleTime()<20 or xbmcgui.getCurrentWindowId()!=10000 or xbmcgui.getCurrentWindowDialogId() not in (0,9999):continue
                last_build=now
                c.tx.write(c.path(root,BUILD_ATTEMPT),build_key)
                c.tx.write(c.path(root,BUILD_TIME),str(time.time()).encode("ascii"))
                if ross_context()!=root or not enabled(root) or stop.is_set():continue
                xbmc.executebuiltin('RunScript(script.skinvariables,action=buildtemplate,force=true,background=true)',True)
                # Dispatch is not evidence that AF3 rendered the generated rows.
                state.applied=state.desired
            except Exception:
                # No credential-bearing exception strings or traceback in logs.
                if stop.wait(8):break
    finally:
        try:clear();youtube_order.clear()
        except Exception:pass
