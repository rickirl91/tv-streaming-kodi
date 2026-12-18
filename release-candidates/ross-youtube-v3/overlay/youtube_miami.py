"""Ross catalogue-only view. Only the dedicated reader can populate rows."""
import json
from urllib.parse import parse_qs, urlencode

import core
from youtube_channel_pilot import CHANNEL_ID, VIDEO_ID, ReaderDiagnostic, client, verify_selection
from youtube_scope import ChannelSnapshot, scope_for, check_scope, next_cursor, format_for, validate_format, CHANNEL_SECTIONS, NEW_SECTIONS
import youtube_visuals as visual

CONFIG = 'addon_data/' + core.ID + '/youtube-catalogue-reader.json'
FAVOURITES = 'addon_data/' + core.ID + '/youtube-favourites.json'
SECTIONS = (
    ('Continue Watching', 'continue'),
    ('Your Channels', 'channels'),
    ('Latest Videos', 'latest'),
    ('Favourites', 'favourites'),
)


def url(section, **params):
    return core.URL + '?' + urlencode({'youtube': section, **params})


def configure(dialog, gui, master, guard):
    guard()
    origin = dialog.input('Offline test Worker HTTPS origin').strip()
    if not origin:
        return
    token = dialog.input('Dedicated test reader credential', option=gui.ALPHANUM_HIDE_INPUT)
    if not token:
        return
    request = client(origin, token)
    response = request('channels')
    if not isinstance(response.get('channels'), list):
        raise ReaderDiagnostic('Worker response did not contain a channel list.')
    try:
        guard()
    except Exception:
        raise ReaderDiagnostic('Worker accepted the reader, but Cricky was no longer ready to save.') from None
    data = json.dumps({'origin':origin,'reader':token}).encode('ascii')
    try:
        path = core.path(master, CONFIG)
        core.tx.write(path, data)
        if core.read(master, CONFIG) != data:
            raise ReaderDiagnostic('Worker accepted the reader, but the saved settings could not be read back.')
    except OSError as exc:
        known_operations = {
            'create parent', 'mkstemp', 'open/write/flush', 'fsync',
            'close', 'read-back', 'atomic replace', 'cleanup',
        }
        operation = getattr(exc, 'tvstreaming_operation', None)
        step = ' at ' + operation if operation in known_operations else ''
        raise ReaderDiagnostic('Worker accepted the reader, but the local save failed' + step + '.') from None
    except ValueError as exc:
        if isinstance(exc, ReaderDiagnostic):
            raise
        raise ReaderDiagnostic('Worker accepted the reader, but the local settings path was refused.') from None
    dialog.ok('YouTube catalogue', 'The test catalogue reader is configured. Playback stays disabled.')


def configured(master):
    return core.read(master, CONFIG) is not None


def request_for(master):
    data = json.loads(core.read(master, CONFIG))
    return client(data['origin'], data['reader'], schema_version=data.get('schemaVersion',2))


def protected_request_for(master):
    """Service-only grant transport; never fall back to the preview protocol."""
    data = json.loads(core.read(master, CONFIG))
    if type(data.get('schemaVersion')) is not int or data['schemaVersion'] != 3:
        raise ValueError('Protected playback requires schema 3')
    return client(data['origin'], data['reader'], schema_version=3, allow_grant=True)


def favourites(root):
    raw = core.read(root, FAVOURITES)
    if raw is None:
        return []
    values = json.loads(raw)
    if not isinstance(values, list) or len(values)>50 or any(not isinstance(value,str) or not VIDEO_ID.fullmatch(value) for value in values):
        raise ValueError('Invalid favourites')
    return values


def toggle_favourite(dialog, root, master, channel, video, guard):
    request=request_for(master)
    if channel not in current_channels(request,root,guard) or not verify_selection(request,channel,video):
        return
    if guard() != root:
        return
    values = favourites(root)
    if video in values:
        values.remove(video)
    elif len(values) < 50:
        values.append(video)
    else:
        dialog.ok('YouTube Favourites','Favourites is full.')
        return
    core.tx.write(core.path(root,FAVOURITES),json.dumps(values).encode('ascii'))


# Display-only transformation; authoritative IDs and server metadata are untouched.
import re
import unicodedata
from urllib.parse import urlsplit
from pathlib import Path

HOME_LIMIT = 12
SECTIONS_MAP = dict((key,label) for label,key in SECTIONS)
SECTIONS_MAP.update({'discover':'Discover','shorts':'Shorts & short videos','unknown':'Other uploads','all':'All uploads','wall':'Videos','wallshorts':'Shorts & short videos','wallunknown':'Other uploads','wallall':'All uploads'})


def clean_text(value, limit=500):
    if not isinstance(value,str):
        return ''
    value = re.sub(r'[0-9#*]\ufe0f?\u20e3', '', value)
    value = re.sub(r'\[(?:/?(?:COLOR|B|I|UPPERCASE|LOWERCASE|CAPITALIZE)(?: [^\]]*)?|CR|TAB)\]', ' ', value, flags=re.I)
    value = unicodedata.normalize('NFC',value[:limit*4])
    # Drop emoji, variation selectors, keycap marks, ZWJ and unsupported pictographs.
    out = []
    for ch in value:
        n=ord(ch); cat=unicodedata.category(ch)
        if (n>=0x1F000 or 0xFE00<=n<=0xFE0F or 0x2600<=n<=0x27BF
                or n in (0x20E3,0x200D,0x200C,0x203C,0x2049,0x3030,0x303D) or cat in ('So','Cs','Co','Cn','Cf','Cc')):
            if ch in '\n\t\r':out.append(' ')
            continue
        out.append(ch)
    return ' '.join(''.join(out).split())[:limit]


def artwork(value, channel=False):
    if not isinstance(value,str) or len(value)>2048 or any(ord(ch)<=32 for ch in value):return None
    try:
        u=urlsplit(value)
        hosts={'i.ytimg.com'} | ({'yt3.ggpht.com','yt3.googleusercontent.com'} if channel else set())
        if u.scheme=='https' and u.hostname in hosts and u.username is None and u.password is None and u.port is None and not u.fragment:
            return value
    except ValueError:pass
    return None


def parse_route(query):
    values=parse_qs(query.lstrip('?'),keep_blank_values=True,strict_parsing=True,max_num_fields=6)
    if any(len(v)!=1 for v in values.values()):raise ValueError('Duplicate route')
    return {k:v[0] for k,v in values.items()}


def grid_route(query):
    q=parse_route(query)
    if q.get('view')!='grid':return None
    section=q.get('youtube')
    if section in ('latest','favourites','discover','channels','shorts','unknown','all') and set(q)=={'youtube','view'}:return (section,)
    if section in CHANNEL_SECTIONS and set(q)=={'youtube','view','channel'} and CHANNEL_ID.fullmatch(q['channel']):return (section,q['channel'])
    raise ValueError('Invalid grid route')


def current_channels(request,root,guard,scope='home'):
    schema=getattr(request,'schema_version',2)
    response=request('channels',{'scope':scope}) if schema==3 else request('channels')
    return validate_channels(response,root,guard,schema,scope)


def validate_channels(response,root,guard,schema=2,scope='home'):
    if not isinstance(response,dict) or ('paused' in response and response['paused'] is not False):raise ValueError('Catalogue unavailable')
    values=response.get('channels')
    if not isinstance(values,list) or len(values)>(100 if schema==3 else 32) or guard()!=root:raise ValueError('Catalogue unavailable')
    version=check_scope(response,schema,scope)
    result=ChannelSnapshot(schema,scope,version)
    for x in values:
        if not isinstance(x,dict) or not isinstance(x.get('channelId'),str) or not CHANNEL_ID.fullmatch(x['channelId']) or x['channelId'] in result:raise ValueError('Invalid channels')
        if schema==3 and (x.get('placement') not in ('subscribed','discover') or (scope=='home' and x['placement']!='subscribed')):raise ValueError('Unexpected channel placement')
        result[x['channelId']]=x
    return result


def cursor_value(cursor):
    if cursor is None or cursor is False or cursor=={}:return None
    if not isinstance(cursor,dict) or set(cursor) not in ({'before','after'},{'before','after','version'},{'before','after','version','format'}):raise ValueError('Invalid cursor')
    # The prior client URL-encoded integer cursors too; normalize without inventing a cursor.
    normalized={k:str(v) if type(v) is int else v for k,v in cursor.items()}
    if any(not isinstance(v,str) or not v or len(v)>256 or any(ord(c)<32 for c in v) for v in normalized.values()):raise ValueError('Invalid cursor')
    return normalized


def fetch_page(request,root,guard,section,channel=None,cursor=None,channels=None,force_refresh=False):
    schema=getattr(request,'schema_version',2);scope=scope_for(section,schema);fmt=format_for(section,schema)
    if channels is None or (schema==3 and (force_refresh or not isinstance(channels,ChannelSnapshot) or channels.scope!=scope or channels.schema!=3)):
        try:channels=current_channels(request,root,guard,scope)
        except Exception:
            if schema==3 and guard()==root:
                import youtube_page_cache as pc
                pc.purge(root)
            raise
    if section in CHANNEL_SECTIONS and channel not in channels:raise ValueError('Channel unavailable')
    if section not in {'wall','latest','favourites','discover'}|NEW_SECTIONS:raise ValueError('Invalid section')
    args={'channel':channel} if channel else {}
    if cursor:args.update(cursor_value(cursor))
    if schema==3:
        if cursor and (args.get('version')!=str(channels.version) or args.get('format')!=fmt):raise ValueError('Policy or format changed')
        args.update(scope=scope,version=str(channels.version),format=fmt)
    elif 'version' in args:raise ValueError('Invalid legacy cursor')
    selected=None
    if section=='favourites':
        selected=favourites(root)
        if not selected:return [],None,True,channels
        args['favourites']=','.join(selected)
    cache=None;identity=getattr(request,'cache_identity',None);hit=None
    if schema==3:
        import youtube_page_cache as pc
        try:cache=pc.available(root,guard,request)
        except (OSError,ValueError):cache=None
        if not force_refresh:hit=pc.load(cache,identity,channels.version,args)
    if guard()!=root:raise ValueError('Profile changed')
    if hit is None:
        try:response=request('wall',args)
        except Exception:
            if schema==3 and guard()==root:pc.purge(root)
            raise
    else:response=hit
    if schema==3 and check_scope(response,schema,scope)!=channels.version:raise ValueError('Policy changed')
    values=response.get('videos')
    if not isinstance(values,list) or len(values)>24 or guard()!=root:raise ValueError('Invalid wall')
    if schema==3:validate_format(response,fmt)
    rows=[];seen=set()
    for v in values:
        if not isinstance(v,dict) or not isinstance(v.get('id'),str) or not VIDEO_ID.fullmatch(v['id']) or v.get('channel') not in channels or (channel and v['channel']!=channel) or (selected is not None and v['id'] not in selected) or v['id'] in seen:raise ValueError('Unexpected video identity')
        seen.add(v['id']);rows.append(v)
    nxt=next_cursor(response.get('next'),schema,channels.version if schema==3 else None,cursor_value,fmt)
    if nxt and nxt==cursor:raise ValueError('Repeated cursor')
    if guard()!=root:raise ValueError('Profile changed')
    if schema==3 and hit is None:pc.save(cache,identity,channels.version,args,response)
    return rows,nxt,response.get('complete') is True,channels


def refresh_visible_pages(request,root,guard,section,channel,cursors):
    # Revalidate policy once per batch; unexpired cached pages need no wall request.
    schema=getattr(request,'schema_version',2)
    if schema!=3 or not cursors or len(cursors)>4:raise ValueError('Invalid refresh')
    try:
        channels=current_channels(request,root,guard,scope_for(section,schema))
        pages=[]
        for cursor in cursors:
            rows,nxt,complete,_=fetch_page(request,root,guard,section,channel,cursor,channels)
            pages.append((rows,nxt,complete))
        if guard()!=root:raise ValueError('Profile changed')
        return pages,channels
    except Exception:
        if guard()==root:
            import youtube_page_cache as pc
            pc.purge(root)
        raise


def channel_art(channel):
    # Accept only validated official URLs, including nested Data API thumbnail shapes.
    if not isinstance(channel,dict):return None
    for obj in (channel,channel.get('snippet'),channel.get('brandingSettings')):
        if not isinstance(obj,dict):continue
        for field in ('logo','logoUrl','channelLogo','channelThumbnail','thumb','thumbnailUrl','thumbnail','art','icon'):
            value=obj.get(field)
            if isinstance(value,dict):value=value.get('url')
            if artwork(value,True):return value
        thumbs=obj.get('thumbnails')
        if isinstance(thumbs,dict):
            for size in ('high','medium','default'):
                value=thumbs.get(size)
                if isinstance(value,dict) and artwork(value.get('url'),True):return value['url']
    return None


def channel_banner(channel):
    branding=channel.get('brandingSettings')
    image=branding.get('image',{}) if isinstance(branding,dict) else {}
    for value in (channel.get('bannerUrl'),channel.get('banner'),image.get('bannerExternalUrl') if isinstance(image,dict) else None):
        if artwork(value,True):return value
    return None


def hero_art(v,channel,modern=False):
    thumbs=v.get('thumbnails')
    if isinstance(thumbs,dict):
        for size in ('maxres','standard','high'):
            value=thumbs.get(size)
            if not isinstance(value,dict):continue
            w,h=value.get('width'),value.get('height')
            if type(w) is int and type(h) is int and h>0 and w>=640 and 1.5<=w/h<=2.1 and artwork(value.get('url')):
                return value['url']
    if modern:
        return artwork(v.get('thumb')) or artwork(v.get('thumbnailUrl')) or channel_banner(channel) or local_art('youtube_v3_background.png')
    return channel_banner(channel) or local_art('youtube_hero_neutral.png')


def video_item(gui,v,channels):
    title=clean_text(v.get('title'),250) or 'YouTube video'
    li=gui.ListItem(label=title,offscreen=True)
    li.setProperty('IsPlayable','false')
    thumb=artwork(v.get('thumb'))
    modern=getattr(channels,'schema',2)==3
    art={'fanart':hero_art(v,channels[v['channel']],modern)}
    if thumb:art.update({'thumb':thumb,'poster':thumb,'landscape':thumb,'icon':thumb})
    if modern:
        li.setProperty('RossYouTubeArtwork','video')
        duration=visual.duration_label(v.get('durationSeconds',v.get('duration')))
        if duration:li.setProperty('RossYouTubeDuration',duration)
    li.setArt(art)
    name=clean_text(channels[v['channel']].get('title'),120)
    info={'title':title,'plot':clean_text(v.get('description') or v.get('plot'),1500) or name}
    published=v.get('publishedAt') or v.get('published') or v.get('date')
    if isinstance(published,str) and re.match(r'^\d{4}-\d{2}-\d{2}',published):info['premiered']=published[:10]
    duration=v.get('durationSeconds',v.get('duration'))
    if isinstance(duration,str):
        m=re.fullmatch(r'PT(?:(\d{1,3})H)?(?:(\d{1,2})M)?(?:(\d{1,2})S)?',duration)
        if m:duration=sum(int(x or 0)*y for x,y in zip(m.groups(),(3600,60,1)))
    if type(duration) is int and 0<duration<=86400:info['duration']=duration
    li.setInfo('video',info)
    li.addContextMenuItems([('Toggle favourite','RunScript('+core.ID+',youtube-favourite,'+v['channel']+','+v['id']+')')],replaceItems=True)
    return li


def channel_tile_art(channel,featured=None):
    """Native row artwork: landscape and icon are deliberately separate."""
    logo=channel_art(channel)
    banner=channel_banner(channel)
    thumb=artwork((featured or {}).get('thumb'))
    neutral=local_art(visual.card_asset(channel.get('channelId')))
    landscape=banner or thumb or neutral
    return {'landscape':landscape,'thumb':landscape,'poster':landscape,
            'icon':logo or local_art('youtube_channel.png'),
            'fanart':banner or thumb or local_art('youtube_v3_background.png'),
            'channelcard':neutral,'channellogo':logo or local_art('youtube_channel.png')}


def channel_item(gui,channel):
    name=clean_text(channel.get('title'),150) or 'Approved channel'
    li=gui.ListItem(label=name,offscreen=True)
    li.setProperty('IsPlayable','false')
    li.setProperty('RossYouTubeArtwork','channel')
    li.setArt(channel_tile_art(channel))
    li.setInfo('video',{'title':name,'plot':'Subscribed channel'})
    return li


def list_view(handle,query,root,master,guard,gui,plugin):
    args=parse_route(query);section=args.pop('youtube','');view=args.pop('view','browse')
    revision=''
    if 'rev' in args:
        revision=args.pop('rev')
        if view!='home' or not re.fullmatch(r'(?:[0-9]{1,16}-[0-9]{1,9})?',revision):return False
    if view not in ('browse','home') or section not in ({'home','continue','channels','latest','favourites','wall','info','discover'}|NEW_SECTIONS):return False
    request=request_for(master)
    schema=getattr(request,'schema_version',2);scope=scope_for(section,schema)
    if view=='home' and scope=='home':
        import youtube_cache
        channels=youtube_cache.channels(request,root,master,guard,revision)
    else:channels=current_channels(request,root,guard,scope)
    plugin.setContent(handle,'videos')
    plugin.setPluginCategory(handle,SECTIONS_MAP.get(section,'YouTube'))
    def add(label,target,folder=True,art=None,top=False,meta=None,featured=None):
        li=gui.ListItem(label=label,offscreen=True);li.setProperty('IsPlayable','false')
        if top:li.setProperty('SpecialSort','top')
        images={k:art for k in ('thumb','poster','landscape','icon')} if art else {}
        if schema==3:
            if meta:
                images=channel_tile_art(meta,featured)
                li.setProperty('RossYouTubeArtwork','channel')
            else:
                images['fanart']=hero_art(featured or {},{},True)
        if meta:
            if schema!=3:images['fanart']=channel_banner(meta) or local_art('youtube_hero_neutral.png')
            snippet=meta.get('snippet');description=meta.get('description') or (snippet.get('description') if isinstance(snippet,dict) else '')
            li.setInfo('video',{'title':clean_text(meta.get('title'),150),'plot':clean_text(description,1000)})
        if images:li.setArt(images)
        plugin.addDirectoryItem(handle,target,li,isFolder=folder)
    if section=='home' and not args and view=='browse':
        for label,target in SECTIONS:add(label,url(target))
        if schema==3:
            for key in ('discover','shorts','unknown','all'):add(SECTIONS_MAP[key],url(key,view='grid'),False,local_art('youtube_v3_card_index.png'))
        return True
    if section=='continue' and not args:return True
    if section=='info' and view=='browse' and set(args)=={'channel','video'}:
        if args['channel'] not in channels or not VIDEO_ID.fullmatch(args['video']):return False
        if schema==3:
            from youtube_selection import submit
            if not submit(gui.Window(10000),args['channel'],args['video'],guard,root):
                gui.Dialog().ok('YouTube','Protected playback is unavailable.')
        elif verify_selection(request,args['channel'],args['video']) and guard()==root:gui.Dialog().ok('YouTube','Playback stays disabled. Use the context menu to manage favourites.')
        return True
    if section=='channels' and not args:
        if schema==3 and view=='home' and channels:
            add('See all channels',url('channels',view='grid'),False,local_art('youtube_v3_card_index.png'),True)
        import youtube_order
        for key,x in youtube_order.ordered(channels,youtube_order.configured_order(root)):
            if guard()!=root:return False
            art=channel_art(x)
            add(clean_text(x.get('title'),150) or 'Approved channel',url('wall',channel=key,view='grid'),False,art or local_art('youtube_channel.png'),meta=x)
        return True
    if section not in ({'wall','latest','favourites','discover'}|NEW_SECTIONS) or set(args)-{'channel','before','after','version','format'}:return False
    channel=args.get('channel')
    if (section in CHANNEL_SECTIONS) != bool(channel) or bool(args.get('before'))!=bool(args.get('after')):return False
    if view=='home' and 'before' in args:return False
    if ('version' in args or 'format' in args) and (schema!=3 or 'before' not in args):return False
    cursor={k:args[k] for k in ('before','after','version','format') if k in args} if 'before' in args else None
    videos,nxt,complete,channels=fetch_page(request,root,guard,section,channel,cursor,channels)
    if channel:plugin.setPluginCategory(handle,clean_text(channels[channel].get('title'),150) or 'YouTube')
    scope={'channel':channel} if channel else {}
    if videos and (view=='home' or not cursor):
        meta=channels.get(channel) if channel else None
        logo=channel_art(meta) if meta else None
        label='See All' if schema==3 else (clean_text(meta.get('title'),150) if logo else 'See All')
        add(label,url(section,view='grid',**scope),False,logo or local_art('youtube_see_all.png'),True,meta=meta,featured=videos[0] if schema==3 else None)
    for v in videos[:(8 if channel else HOME_LIMIT)] if view=='home' else videos:
        if guard()!=root:return False
        plugin.addDirectoryItem(handle,url('info',channel=v['channel'],video=v['id']),video_item(gui,v,channels),isFolder=False)
    # Retain manual directory pagination only as a rollback/fallback path.
    if view=='browse' and nxt:add('Next page',url(section,**scope,**nxt))
    if view=='browse' and not complete:add('Load more uploads and refresh',url(section,**scope))
    return True


def local_art(name):
    import xbmcaddon
    return str(Path(xbmcaddon.Addon(core.ID).getAddonInfo('path'))/'resources'/'media'/name)
