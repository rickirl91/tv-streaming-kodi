"""Approved show -> exact aired episode metadata, without playback or child credentials.

One parent-prepared show at a time for initial Xbox acceptance. The cache is
metadata, not episode age certification, source provenance or permission.
The local catalogue is checked at every selection; no external add-on route.
"""
import re,ssl,time
from urllib.parse import urlencode,parse_qs
from urllib.request import Request,build_opener,HTTPSHandler,HTTPRedirectHandler,ProxyHandler
import core as c
import catalogue as cat
import stability as st

REL='addon_data/'+c.ID+'/ross-episode-browser.json'
TTL=7*86400
MAX_BYTES=400_000
MAX_SEASONS=20
MAX_EPISODES=1000

def need(ok):
    if not ok:raise ValueError('Episode information unavailable or no longer approved')

def text(value):
    return cat.clean_text(value,220) and not any(ch in value for ch in ('[',']','<','>'))

def number(value,max_value):
    return type(value) is int and 1<=value<=max_value

def show_identity(item):
    need(isinstance(item,dict) and cat.valid_key(item.get('key')) and item['key'].startswith('tv:') and item.get('kind')=='tv' and text(item.get('title')) and cat.date_ok(item.get('date')))
    return {k:item[k] for k in ('key','title','date')}

def date(value):
    return isinstance(value,str) and bool(re.fullmatch(r'\d{4}-\d{2}-\d{2}',value)) and cat.date_ok(value)

def eligible(root,key,now=None):
    if not cat.valid_key(key) or not key.startswith('tv:') or c.read(root,st.JOURNAL) is not None:return None
    snapshot=c.read_snapshot(root)
    return next((x for x in cat.visible(snapshot,now=now) if x['key']==key),None) if snapshot else None

def validate(data,now=None):
    now=int(time.time()) if now is None else now
    need(isinstance(data,dict) and set(data)=={'version','profile','show','generated_at','seasons'} and type(data['version']) is int and data['version']==1 and data['profile']=='ross')
    show=data['show']
    need(isinstance(show,dict) and set(show)=={'key','title','date'} and show_identity(dict(show,kind='tv'))==show)
    need(type(data['generated_at']) is int and 0<=now-data['generated_at']<TTL)
    seasons=data['seasons'];need(isinstance(seasons,list) and 0<len(seasons)<=MAX_SEASONS)
    seen=set();ids=set();total=0
    for season in seasons:
        need(isinstance(season,dict) and set(season)=={'season','episodes'} and number(season['season'],100) and season['season'] not in seen)
        seen.add(season['season']);episodes=season['episodes'];numbers=set()
        need(isinstance(episodes,list) and 0<len(episodes)<=MAX_EPISODES)
        total+=len(episodes);need(total<=MAX_EPISODES)
        for ep in episodes:
            need(isinstance(ep,dict) and set(ep)=={'episode','id','title','air_date'} and number(ep['episode'],1000) and cat.valid_id(ep['id']) and ep['episode'] not in numbers and ep['id'] not in ids and text(ep['title']) and date(ep['air_date']))
            numbers.add(ep['episode']);ids.add(ep['id'])
        need([x['episode'] for x in episodes]==sorted(numbers))
    need([x['season'] for x in seasons]==sorted(seen))
    return data

def normalize(item,show,season,details,now=None):
    identity=show_identity(item);ident=int(identity['key'].split(':')[1])
    need(isinstance(show,dict) and type(show.get('id')) is int and show['id']==ident and show.get('adult') is False and show.get('name')==identity['title'] and show.get('first_air_date')==identity['date'])
    need(number(season,100) and isinstance(details,dict) and type(details.get('season_number')) is int and details['season_number']==season and isinstance(details.get('episodes'),list) and 0<len(details['episodes'])<=MAX_EPISODES)
    seen=set();ids=set();episodes=[]
    for ep in details['episodes']:
        need(isinstance(ep,dict) and type(ep.get('show_id')) is int and ep['show_id']==ident and type(ep.get('season_number')) is int and ep['season_number']==season and number(ep.get('episode_number'),1000) and cat.valid_id(ep.get('id')) and ep['id'] not in ids and ep['episode_number'] not in seen)
        seen.add(ep['episode_number']);ids.add(ep['id'])
        # Ignore unaired or undated episodes rather than making them selectable.
        if not date(ep.get('air_date')):continue
        need(text(ep.get('name')))
        episodes.append({'episode':ep['episode_number'],'id':ep['id'],'title':ep['name'],'air_date':ep['air_date']})
    data={'version':1,'profile':'ross','show':identity,'generated_at':int(time.time()) if now is None else now,
          'seasons':[{'season':season,'episodes':sorted(episodes,key=lambda e:e['episode'])}]}
    return validate(data,now)

def read(root,now=None):
    try:
        raw=c._read(root,REL,limit=MAX_BYTES)
        return validate(c.load(raw),now) if raw is not None else None
    except (OSError,ValueError,TypeError,KeyError):return None

def matches(cache,item):
    try:return bool(cache and item and cache['show']==show_identity(item))
    except (ValueError,TypeError,KeyError):return False

def selection(root,key,season,episode,episode_id,guard,now=None):
    """Exact immutable input for a future supported playback adapter. Not a grant."""
    need(number(season,100) and number(episode,1000) and cat.valid_id(episode_id))
    guard();item=eligible(root,key,now);cache=read(root,now)
    need(matches(cache,item))
    chosen=next((x for s in cache['seasons'] if s['season']==season for x in s['episodes'] if x['episode']==episode and x['id']==episode_id),None)
    need(chosen is not None)
    guard();need(item==eligible(root,key,now) and cache==read(root,now))
    return dict(cache['show'],kind='tv',season=season,episode=episode,episode_id=episode_id,episode_title=chosen['title'],episode_date=chosen['air_date'])

def url(key):
    need(cat.valid_key(key) and key.startswith('tv:'))
    return c.URL+'?'+urlencode({'episodes':key})

def route(query):
    q=parse_qs(query.lstrip('?'),keep_blank_values=True,strict_parsing=True,max_num_fields=4)
    need(all(len(v)==1 for v in q.values()) and set(q) in ({'episodes'},{'episodes','season'},{'episodes','season','episode','id'}))
    key=q['episodes'][0];need(cat.valid_key(key) and key.startswith('tv:'))
    values=[]
    for field,max_value in [('season',100),('episode',1000),('id',999999999)]:
        if field not in q:values.append(None);continue
        v=q[field][0];need(re.fullmatch(r'[1-9][0-9]{0,8}',v) and number(int(v),max_value));values.append(int(v))
    return key,*values

def render(handle,query,root,guard,gui,plugin,local_rows=(),local_url=None,stream_url=None):
    key,season,episode,episode_id=route(query)
    guard();item=eligible(root,key);cache=read(root)
    need(matches(cache,item))
    plugin.setPluginCategory(handle,item['title'])
    plugin.setContent(handle,'episodes' if season else 'seasons')
    if episode is not None:
        selected=selection(root,key,season,episode,episode_id,guard)
        gui.Dialog().ok(selected['episode_title'],'Season %d · Episode %d\n%s\nPlayback is not enabled yet.'%(season,episode,selected['episode_date']))
        return True
    if season is None:
        rows=[('Season '+str(s['season']),{'episodes':key,'season':s['season']},True) for s in cache['seasons']]
    else:
        selected=next((s for s in cache['seasons'] if s['season']==season),None);need(selected is not None)
        rows=[('%d. %s'%(e['episode'],e['title']),{'episodes':key,'season':season,'episode':e['episode'],'id':e['id']},False) for e in selected['episodes']]
    # Revalidate once before dispatching display-only directory items. Each
    # later selection revalidates the current live catalogue and cache again.
    guard();need(eligible(root,key)==item and read(root)==cache)
    for label,q,folder in rows:
        guard();li=gui.ListItem(label=label,offscreen=True)
        target=c.URL+'?'+urlencode(q);playable=False
        if not folder and callable(local_url):
            selected=(key,season,q['episode'],q['id'])
            details=next(e for s in cache['seasons'] if s['season']==season for e in s['episodes'] if e['id']==q['id'])
            expected=dict(cache['show'],kind='tv',season=season,episode=q['episode'],episode_id=q['id'],episode_title=details['title'],episode_date=details['air_date'])
            if any(row['identity']==expected for row in local_rows):
                target=local_url(selected);playable=True
            elif callable(stream_url):
                target=stream_url(selected)
        li.setProperty('IsPlayable','true' if playable else 'false')
        if item['poster']:li.setArt({'poster':'https://image.tmdb.org/t/p/w342'+item['poster']})
        plugin.addDirectoryItem(handle,target,li,isFolder=folder)
    return True

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*a,**kw):return None

def fetch_metadata(token,key,season,guard):
    need(isinstance(token,str) and re.fullmatch(r'[A-Za-z0-9_.-]{24,2048}',token) and cat.valid_key(key) and key.startswith('tv:') and (season is None or number(season,100)))
    ident=key.split(':')[1];path='tv/'+ident+('/season/'+str(season) if season else '')
    params={'language':'en-IE'};headers={'Accept':'application/json','User-Agent':'PETFLIX/Episodes'}
    if re.fullmatch(r'[0-9a-fA-F]{32}',token):params['api_key']=token
    else:headers['Authorization']='Bearer '+token
    target='https://api.themoviedb.org/3/'+path+'?'+urlencode(params)
    guard()
    try:
        ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT);ctx.load_default_certs()
        opener=build_opener(ProxyHandler({}),NoRedirect(),HTTPSHandler(context=ctx))
        with opener.open(Request(target,headers=headers),timeout=10) as response:
            need(response.status==200 and response.geturl()==target)
            raw=response.read(2_000_001)
        need(len(raw)<=2_000_000)
        data=c.load(raw)
        need(isinstance(data,dict))
    except Exception:raise ValueError('Episode metadata could not be loaded') from None
    guard();return data

def save(root,data,guard,expected_item):
    validate(data)
    guard();need(eligible(root,data['show']['key'])==expected_item and matches(data,expected_item))
    # Replace only the explicitly parent-selected preview cache; this is not
    # a policy or catalogue write. A complete valid payload is atomic.
    payload=c.dump(data);need(len(payload)<=MAX_BYTES)
    c.tx.write(c.path(root,REL),payload)
    guard();need(c._read(root,REL,limit=MAX_BYTES)==payload)

def parent_prepare(root,master,guard,D,token_reader,token_prompt):
    guard();choice=D.select('Ross episode browser',['Prepare a season for an approved TV show','Remove episode preview'])
    if choice<0:return
    if choice==1:
        if D.yesno('Ross episodes','Remove the cached episode preview?'):
            guard();c.tx.write(c.path(root,REL),None)
        return
    query=D.input('Find an approved television show').strip().casefold()
    if not query:return
    snapshot=c.read_snapshot(root)
    items=[x for x in cat.visible(snapshot) if x['kind']=='tv' and query in x['title'].casefold()][:100] if snapshot else []
    if not items:D.ok('Ross episodes','No current approved shows match.');return
    i=D.select('Choose exact show',[x['title']+' ('+x['date'][:4]+')' for x in items])
    if not 0<=i<len(items):return
    item=items[i];guard();need(eligible(root,item['key'])==item)
    token=token_reader(master,guard) or token_prompt(master,guard,False)
    if not token:return
    try:
        show=fetch_metadata(token,item['key'],None,guard)
        need(type(show.get('id')) is int and show['id']==int(item['key'].split(':')[1]) and show.get('adult') is False and show.get('name')==item['title'] and show.get('first_air_date')==item['date'])
        summary=show.get('seasons');need(isinstance(summary,list) and len(summary)<=101 and all(isinstance(s,dict) for s in summary))
        seasons=sorted(s['season_number'] for s in summary if number(s.get('season_number'),100) and date(s.get('air_date')))
        need(bool(seasons) and len(set(seasons))==len(seasons))
        idx=D.select('Choose season',['Season '+str(s) for s in seasons])
        if not 0<=idx<len(seasons):return
        season=seasons[idx]
        details=fetch_metadata(token,item['key'],season,guard)
        cache=normalize(item,show,season,details)
        # Replace the entire pilot cache to avoid extending the age of old
        # metadata. Initial acceptance deliberately prepares one season.
        if not D.yesno('Prepare Ross episodes','Save '+str(len(cache['seasons'][0]['episodes']))+' aired episode titles for '+item['title']+'? Replaces the previous episode preview. This is metadata only; no playback permission.'):return
        save(root,cache,guard,item)
        D.ok('Ross episodes','Episode list saved. Open the show in Ross. Playback is not enabled.')
    finally:token=None
