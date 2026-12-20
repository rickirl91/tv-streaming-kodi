"""Profile-local presentation adapter for the existing native progress feed."""
import json, math, time
from urllib.parse import urlsplit,parse_qs,urlencode
import core as c
import catalogue as cat
import ross_catalogue_playback as playback
import ross_episode_browser as episodes
import ross_local_media as local
import credentials as cred

SOURCE='plugin://plugin.video.themoviedb.helper/?info=sync_currentlywatching&tmdb_type=both&widget=true&reload='
PROPERTIES=['title','showtitle','season','episode','year','uniqueid','resume','file']
REL='addon_data/'+c.ID+'/ross-continue-watching.json'
HIDDEN='addon_data/'+c.ID+'/ross-continue-hidden.json'
STATUS='TVStreaming.Ross.ContinueWatching.Status'
MAX=100
FRESH=15
TTL=7*86400
FIELDS={'key','season','episode','position','total'}

def need(ok):
    if not ok:raise ValueError('Continue Watching unavailable')

def amount(value):
    return type(value) in (int,float) and 0<=value<=604800 and math.isfinite(value)

def valid(row):
    if type(row) is not dict or set(row)!=FIELDS or not cat.valid_key(row['key']):return False
    if row['key'].startswith('movie:'):
        if row['season'] is not None or row['episode'] is not None:return False
    elif not (row['key'].startswith('tv:') and episodes.number(row['season'],100) and episodes.number(row['episode'],1000)):return False
    return amount(row['position']) and amount(row['total']) and row['position']<=row['total']

def signature(row):
    return (row['key'],row['season'],row['episode'])

def allowed(snapshot,rows):
    items={x['key']:x for x in cat._visible_validated(snapshot)}
    return [(row,items[row['key']]) for row in rows if valid(row) and row['key'] in items]

def extract(snapshot,records):
    items={x['key']:x for x in cat._visible_validated(snapshot)}
    out=[];seen=set()
    if type(records) is not list:return out
    for raw in records[:500]:
        try:
            path=raw.get('file');need(type(path) is str and len(path)<=3072)
            p=urlsplit(path)
            need(p.scheme=='plugin' and p.netloc=='plugin.video.themoviedb.helper' and p.path in ('','/') and not p.fragment)
            q=parse_qs(p.query,max_num_fields=40);ids=q.get('tmdb_id',[]);kind=q.get('tmdb_type',[])
            need(len(ids)==1 and ids[0].isascii() and ids[0].isdigit() and len(ids[0])<=9 and kind in (['movie'],['tv']))
            key=kind[0]+':'+str(int(ids[0]));need(key in items)
            unique=raw.get('uniqueid');need(type(unique) is dict)
            need(str(unique.get('tmdb' if kind==['movie'] else 'tvshow.tmdb'))==key.split(':')[1])
            season=raw.get('season') if kind==['tv'] else None;episode=raw.get('episode') if kind==['tv'] else None
            if kind==['tv']:need(raw.get('showtitle','').strip().casefold()==items[key]['title'].strip().casefold())
            resume=raw.get('resume') or {};need(type(resume) is dict)
            pos,total=resume.get('position',0),resume.get('total',0)
            if not (amount(pos) and amount(total) and pos<=total):pos=total=0
            row={'key':key,'season':season,'episode':episode,'position':pos,'total':total}
            need(valid(row))
            if signature(row) in seen:continue
            seen.add(signature(row));out.append(row)
            if len(out)>=MAX:break
        except (ValueError,TypeError,KeyError,AttributeError):continue
    return out

def read(root,rel=REL,now=None):
    now=int(time.time()) if now is None else now
    try:
        raw=c._read(root,rel,limit=128000)
        if raw is None:return None
        data=c.load(raw)
        need(type(data) is dict and set(data)=={'version','saved','rows'} and type(data['version']) is int and data['version']==1 and type(data['saved']) is int and 0<=now-data['saved']<=TTL)
        need(type(data['rows']) is list and len(data['rows'])<=MAX and all(valid(r) for r in data['rows']))
        return data
    except (OSError,ValueError,TypeError,KeyError):return None

def write(root,rel,rows,guard,now):
    need(len(rows)<=MAX and all(valid(r) for r in rows))
    guard();c.tx.write(c.path(root,rel),c.dump({'version':1,'saved':now,'rows':rows}));guard()

def visible(root,snapshot,rows):
    hidden=read(root,HIDDEN)
    # Dismissal is local only. A changed native progress record can reappear.
    blocked=hidden['rows'] if hidden else []
    return [(r,item) for r,item in allowed(snapshot,rows) if r not in blocked]

def refresh(root,snapshot,guard,xbmc,window,playing=False):
    now=int(time.time());saved=read(root,now=now)
    rows=saved['rows'] if saved else []
    if not playing and (saved is None or now-saved['saved']>=FRESH):
        try:
            guard()
            raw=xbmc.executeJSONRPC(json.dumps({'jsonrpc':'2.0','id':1,'method':'Files.GetDirectory','params':{'directory':SOURCE,'media':'video','properties':PROPERTIES}}))
            need(type(raw) is str and len(raw)<=2_000_000)
            data=json.loads(raw);need(data.get('id')==1 and 'error' not in data and type(data.get('result',{}).get('files')) is list)
            rows=extract(snapshot,data['result']['files'])
            guard();write(root,REL,rows,guard,now)
            window.setProperty(STATUS,'READY:'+str(len(data['result']['files']))+':'+str(len(rows)))
        except (ValueError,OSError,TypeError,KeyError,RuntimeError,AttributeError):
            window.setProperty(STATUS,'FEED_UNAVAILABLE')
    return visible(root,snapshot,rows)

def query(action,row):
    q={action:row['key']}
    if row['season'] is not None:q.update(season=row['season'],episode=row['episode'])
    return '?'+urlencode(q)

def route(action,value):
    q=parse_qs(value.lstrip('?'),keep_blank_values=True,strict_parsing=True,max_num_fields=3)
    need(set(q) in ({action},{action,'season','episode'}) and all(len(v)==1 for v in q.values()))
    key=q[action][0];need(cat.valid_key(key))
    season=episode=None
    if 'season' in q:
        need(all(q[k][0].isascii() and q[k][0].isdigit() and len(q[k][0])<=4 for k in ('season','episode')))
        season=int(q['season'][0]);episode=int(q['episode'][0])
    row={'key':key,'season':season,'episode':episode,'position':0,'total':0};need(valid(row))
    return signature(row)

def selected(root,value,action,guard):
    guard();snapshot=c.read_snapshot(root);need(snapshot is not None)
    saved=read(root);need(saved is not None)
    wanted=route(action,value)
    result=next(((r,item) for r,item in visible(root,snapshot,saved['rows']) if signature(r)==wanted),None)
    need(result is not None);guard()
    return result

def render(handle,root,guard,xbmc,gui,plugin):
    guard();snapshot=c.read_snapshot(root);need(snapshot is not None)
    rows=refresh(root,snapshot,guard,xbmc,gui.Window(10000),xbmc.Player().isPlaying())
    plugin.setPluginCategory(handle,'Continue Watching');plugin.setContent(handle,'videos')
    batch=[]
    for r,item in rows:
        label=item['title']
        info={'title':label,'year':int(item['date'][:4]),'mediatype':'movie'}
        if r['season'] is not None:
            label+=' · S%02d E%02d'%(r['season'],r['episode'])
            info.update(mediatype='episode',tvshowtitle=item['title'],season=r['season'],episode=r['episode'])
        li=gui.ListItem(label=label,offscreen=True);li.setInfo('video',info)
        li.setArt(episodes.series_art(item,{}))
        if r['total']>0:
            try:li.getVideoInfoTag().setResumePoint(float(r['position']),float(r['total']))
            except (AttributeError,RuntimeError,TypeError):pass
            li.setProperty('ResumeTime',str(r['position']));li.setProperty('TotalTime',str(r['total']))
        li.setProperty('IsPlayable','false')
        li.addContextMenuItems([('Remove from Continue Watching','RunPlugin('+c.URL+query('cwdismiss',r)+')')])
        batch.append((c.URL+query('cwplay',r),li,False))
    guard()
    return not batch or plugin.addDirectoryItems(handle,batch,len(batch))

def dismiss(root,value,guard,gui):
    r,_=selected(root,value,'cwdismiss',guard)
    hidden=read(root,HIDDEN);rows=hidden['rows'] if hidden else []
    rows=[x for x in rows if signature(x)!=signature(r)]+[r]
    write(root,HIDDEN,rows[-MAX:],guard,int(time.time()))
    gui.Dialog().notification('PETFLIX','Removed from Continue Watching')

def play(root,master,value,guard,gui):
    r,item=selected(root,value,'cwplay',guard);need(playback.enabled(master))
    key,season,episode=signature(r);eid=None
    if season is not None:
        cache=episodes.read(root)
        if not (episodes.matches(cache,item) and any(x['season']==season for x in cache['seasons'])):
            token=cred.load(master,guard);need(token is not None)
            show=episodes.fetch_metadata(token,key,None,guard);details=episodes.fetch_metadata(token,key,season,guard)
            cache=episodes.normalize(item,show,season,details)
            episodes.save(root,cache,guard,item);episodes.save_display(root,cache,details,guard)
        e=next((x for s in cache['seasons'] if s['season']==season for x in s['episodes'] if x['episode']==episode),None)
        need(e is not None);eid=e['id']
    target=playback.url((key,season,episode,eid))
    playback.select(master,root,'?'+urlsplit(target).query,guard,gui.Window(10000))
    gui.Dialog().notification('PETFLIX','Starting playback…')
