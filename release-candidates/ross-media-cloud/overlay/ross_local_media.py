"""Parent-attested, local-file playback for Ross; never delegates to a scraper.

The parent binds an exact catalogue movie or prepared episode to a local
file they have verified and may lawfully watch. The legacy movie/SMB pilot
remains independent. No credential, HTTP URL, playlist or external add-on
is accepted here. The native watchdog rechecks the local binding throughout
playback. File size/mtime checks detect ordinary replacement, not a malicious
writer with access to the parent-controlled file system.
"""
import math
from pathlib import Path
from urllib.parse import parse_qs, urlencode
import core as c
import catalogue as cat
import playback_pilot as pilot
import stability as st
import ross_episode_browser as episodes
from ross_media_source_proof import source_stamp

REL='addon_data/'+c.ID+'/ross-local-media.json'
MAX_BYTES=128_000
MAX_BINDINGS=64
ERROR='Approved local media is unavailable. Ask Mum or Dad for help.'

def need(ok):
    if not ok: raise ValueError(ERROR)

def local(source):
    # SMB may block the service loop on a network failure. Keep the existing
    # SMB pilot unchanged, but never add network paths to this new route.
    return pilot.valid_source(source) and not source.startswith('smb://')

def container_ok(source):
    # Local native path only. Do not hand a renamed playlist, script or
    # internet shortcut to Kodi just because the suffix looks like a video.
    try:
        path=Path(source)
        if not path.is_file() or path.is_symlink():return False
        with path.open('rb') as f:header=f.read(16)
        suffix=path.suffix.lower()
        if suffix in ('.mp4','.m4v','.mov'):
            return len(header)>=12 and header[4:8]==b'ftyp'
        if suffix in ('.mkv','.webm'):return header.startswith(bytes.fromhex('1a45dfa3'))
        if suffix=='.avi':return header[:4]==b'RIFF' and header[8:12]==b'AVI '
    except (OSError,ValueError):pass
    return False

def identity(row):
    need(type(row) is dict and cat.valid_key(row.get('key')) and row.get('kind')==row['key'].split(':')[0])
    fields={'key','kind','title','date'}
    if row['kind']=='tv':
        fields|={'season','episode','episode_id','episode_title','episode_date'}
        need(episodes.number(row.get('season'),100) and episodes.number(row.get('episode'),1000) and cat.valid_id(row.get('episode_id')) and episodes.text(row.get('episode_title')) and episodes.date(row.get('episode_date')))
    need(set(row)==fields and episodes.text(row.get('title')) and episodes.date(row.get('date')))
    return row

def selector(row):
    return (row['key'],row.get('season'),row.get('episode'),row.get('episode_id'))

def validate(data):
    need(type(data) is dict and set(data)=={'version','profile','bindings'} and type(data['version']) is int and data['version']==1 and data['profile']=='ross')
    rows=data['bindings'];need(type(rows) is list and len(rows)<=MAX_BINDINGS)
    ids=set();paths=set()
    for row in rows:
        need(type(row) is dict and set(row)=={'identity','source','stamp'})
        i=identity(row['identity']);source=row['source'];stamp=row['stamp']
        need(local(source) and type(stamp) is list and len(stamp)==2 and type(stamp[0]) is int and stamp[0]>0 and type(stamp[1]) in (int,float) and math.isfinite(stamp[1]) and stamp[1]>0)
        # Prevent a path alias or two titles being bound to the same file.
        normalized=source.replace(chr(92),'/').casefold()
        need(selector(i) not in ids and normalized not in paths)
        ids.add(selector(i));paths.add(normalized)
    return data

def read(master):
    raw=c._read(master,REL,limit=MAX_BYTES)
    return (validate(c.load(raw)) if raw is not None else {'version':1,'profile':'ross','bindings':[]}),raw

def display_rows(master):
    try:return read(master)[0]['bindings']
    except (OSError,ValueError,TypeError,KeyError,OverflowError):return []

def current_identity(root,selection,guard,now=None):
    key,season,episode,ep_id=selection
    guard();need(c.read(root,st.JOURNAL) is None)
    if key.startswith('tv:'):
        return identity(episodes.selection(root,key,season,episode,ep_id,guard,now))
    need(season is episode is ep_id is None and key.startswith('movie:') and cat.valid_key(key))
    s=c.read_snapshot(root)
    item=next((x for x in cat._visible_validated(s,now=now) if x['key']==key),None) if s else None
    need(item is not None)
    return identity({k:item[k] for k in ('key','kind','title','date')})

def matching(rows,selection):
    return next((r for r in rows if selector(r['identity'])==selection),None)

def eligible_movie(rows,item):
    return item.get('kind')=='movie' and any(r['identity']=={k:item[k] for k in ('key','kind','title','date')} for r in rows)

def url(selection):
    key,season,episode,ep_id=selection
    q={'local':key}
    if season is not None:q.update(season=season,episode=episode,id=ep_id)
    path='?'+urlencode(q)
    need(route(path)==selection)
    return c.URL+path

def route(query):
    q=parse_qs(query.lstrip('?'),keep_blank_values=True,strict_parsing=True,max_num_fields=4)
    need(all(len(v)==1 for v in q.values()) and set(q) in ({'local'},{'local','season','episode','id'}))
    key=q['local'][0];need(cat.valid_key(key))
    if key.startswith('movie:'):
        need(set(q)=={'local'});return key,None,None,None
    need(key.startswith('tv:') and set(q)=={'local','season','episode','id'})
    return episodes.route('?'+urlencode({'episodes':key,'season':q['season'][0],'episode':q['episode'][0],'id':q['id'][0]}))

def permitted(root,master,selection,vfs,guard,now=None):
    """Use exactly one stored source, never discover a replacement."""
    try:
        guard();data,raw=read(master);row=matching(data['bindings'],selection)
        need(row is not None)
        need(current_identity(root,selection,guard,now)==row['identity'])
        need(list(source_stamp(vfs,row['source']))==row['stamp'] and container_ok(row['source']))
        guard();need(read(master)==(data,raw) and current_identity(root,selection,guard,now)==row['identity'] and list(source_stamp(vfs,row['source']))==row['stamp'])
        return row
    except Exception:return None

def playing_allowed(root,master,source,vfs,guard,now=None):
    """No playback by source label alone: recheck the full current binding."""
    if not local(source):return False
    try:
        guard();data,raw=read(master)
        row=next((r for r in data['bindings'] if r['source']==source),None)
        need(row is not None)
        need(current_identity(root,selector(row['identity']),guard,now)==row['identity'])
        need(list(source_stamp(vfs,source))==row['stamp'] and container_ok(source))
        guard();need(read(master)==(data,raw))
        return True
    except Exception:return False

def save(master,root,expected,replacement,vfs,guard):
    guard();need(read(master)==expected)
    validate(replacement)
    # Newly selected bindings are validated before saving. Existing bindings
    # may remain saved but are held whenever their catalogue/cache expires.
    old=expected[0]['bindings']
    for row in replacement['bindings']:
        if row not in old:
            need(current_identity(root,selector(row['identity']),guard)==row['identity'])
            need(list(source_stamp(vfs,row['source']))==row['stamp'] and container_ok(row['source']))
    payload=c.dump(replacement);need(len(payload)<=MAX_BYTES)
    guard();need(read(master)==expected)
    c.tx.write(c.path(master,REL),payload)
    guard();need(c._read(master,REL,limit=MAX_BYTES)==payload)

def label(i):
    return i['title']+(' — S%d E%d — %s'%(i['season'],i['episode'],i['episode_title']) if i['kind']=='tv' else ' ('+i['date'][:4]+')')

def parent_manage(root,master,guard,D,vfs):
    guard();old=read(master);rows=old[0]['bindings']
    choice=D.select('Verified local media',['Bind an approved movie','Bind an exact prepared episode','Remove a binding'])
    if choice<0:return
    if choice==2:
        if not rows:D.ok('Verified local media','No bindings saved.');return
        idx=D.select('Remove permission',[label(r['identity']) for r in rows])
        if not 0<=idx<len(rows) or not D.yesno('Remove permission','Remove '+label(rows[idx]['identity'])+'?'):return
        replacement=dict(old[0],bindings=rows[:idx]+rows[idx+1:])
    elif choice in (0,1):
        snapshot=c.read_snapshot(root);q=D.input('Find an approved title').strip().casefold()
        if not q:return
        items=[x for x in cat.visible(snapshot) if x['kind']==('movie' if choice==0 else 'tv') and q in x['title'].casefold()][:100] if snapshot else []
        if not items:D.ok('Verified local media','No current approved titles match.');return
        idx=D.select('Choose exact title',[x['title']+' ('+x['date'][:4]+')' for x in items])
        if not 0<=idx<len(items):return
        item=items[idx];key=item['key']
        selection=(key,None,None,None)
        if choice==1:
            cache=episodes.read(root)
            if not episodes.matches(cache,item):D.ok('Verified local media','Prepare this show’s episodes first in parent setup.');return
            choices=[(s['season'],e) for s in cache['seasons'] for e in s['episodes']]
            idx=D.select('Choose exact episode',['S%d E%d — %s'%(s,e['episode'],e['title']) for s,e in choices])
            if not 0<=idx<len(choices):return
            s,e=choices[idx];selection=(key,s,e['episode'],e['id'])
        i=current_identity(root,selection,guard)
        guard();source=D.browseSingle(1,'Choose exact authorised local movie or episode file','files',pilot.MASK)
        if not source:return
        need(local(source) and container_ok(source));stamp=list(source_stamp(vfs,source))
        if not D.yesno('Confirm exact verified file','Confirm you have checked that the selected file is the exact '+label(i)+', is appropriate for Ross and is lawfully available. Keep the media file parent-controlled.'):return
        # The old pilot must not be used to bind a second identity to the
        # same path. Existing pilot rules otherwise remain unchanged.
        legacy,_=pilot.read(master)
        need(not legacy or legacy['source'].replace(chr(92),'/').casefold()!=source.replace(chr(92),'/').casefold())
        replacement=dict(old[0],bindings=[r for r in rows if selector(r['identity'])!=selection]+[{'identity':i,'source':source,'stamp':stamp}])
    else:return
    save(master,root,old,replacement,vfs,guard)
    D.ok('Verified local media','Permission updated. Only exact current local files may play. Refresh the catalogue view.')
