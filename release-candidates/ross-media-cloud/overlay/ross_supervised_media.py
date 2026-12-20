"""One-use, parent-supervised compatibility session for an existing player.

This is deliberately *not* independent content provenance. It does not scrape,
choose providers, install sources, bypass provider restrictions, change TLS,
copy profile credentials, or change the adult add-on configuration. Any real
use must be limited to services the parent is authorised to use. The pilot is
off by default and covers a single exact test selection, never an unrestricted
player directory. The native watchdog remains the default outside this session.
"""
import ast
import hashlib
import re
import secrets
import time
from pathlib import Path
from urllib.parse import urlsplit
import core as c
import ross_local_media as local
import ross_episode_browser as episodes
import tmdbmovies_direct_contract as contract

REL='addon_data/'+c.ID+'/ross-supervised-media.json'
MAILBOX='TVStreaming.Ross.Media.Supervised.Selection'
STATUS='TVStreaming.Ross.Media.Supervised.Status'
READY='TVStreaming.Ross.Media.Supervised.Ready'
ARM_TTL=900
START_TTL=60
SESSION_TTL=3*3600
VERSION='1.1.382'
PLAYER_SHA='bd28b8b053f69264'
SCRAPER_SHA='0b9bb5ef03451900'
FIXTURES={
 'movie':{'key':'movie:920','title':'Cars','date_year':'2006','tmdb':920,'imdb':'tt0317219','year':2006},
 'episode':{'key':'tv:82728','title':'Magic Xylophone','showname':'Bluey','tmdb':82728,'imdb':'tt7678620','season':1,'episode':1}
}
class Hold(ValueError):pass
def need(ok):
    if not ok:raise Hold('Supervised playback unavailable. Ask Mum or Dad for help.')

def verify_entry(source,template):
    # Match the same reviewed literal mode and list_sources branch as the
    # actual supervised adult request proof, rather than a guessed mode.
    tree=ast.parse(source);mode=dict(template.pairs).get('mode')
    need(bool(mode))
    funcs=[n for n in ast.walk(tree) if isinstance(n,ast.FunctionDef) and n.name=='run_plugin']
    need(len(funcs)==1)
    def matches(n):
        if not isinstance(n,ast.Compare) or len(n.ops)!=1:return False
        a,b=n.left,n.comparators[0];op=n.ops[0]
        def name(x):return isinstance(x,ast.Name) and x.id=='mode'
        def lit(x):return isinstance(x,ast.Constant) and type(x.value) in (str,int) and str(x.value)==mode
        if isinstance(op,ast.Eq):return name(a) and lit(b) or name(b) and lit(a)
        return isinstance(op,ast.In) and name(a) and isinstance(b,(ast.Tuple,ast.List,ast.Set)) and any(lit(x) for x in b.elts)
    branches=[n for n in ast.walk(funcs[0]) if isinstance(n,ast.If) and matches(n.test)]
    need(len(branches)==1 and branches[0].lineno==1806)
    body=ast.Module(body=branches[0].body,type_ignores=[])
    need(any(isinstance(n,ast.Call) and ((isinstance(n.func,ast.Name) and n.func.id=='list_sources') or (isinstance(n.func,ast.Attribute) and n.func.attr=='list_sources')) and n.lineno==1808 for n in ast.walk(body)))

def reviewed_template(home,master,kind):
    need(kind in FIXTURES)
    # Strictly read only known source files and saved player definitions,
    # never adult add-on settings, cookies or account storage.
    directory=home/'addons'/contract.ADDON
    raw=None
    for name,prefix in [('entry.py',contract.EXPECTED_ENTRY),('playback/player.py',PLAYER_SHA),('playback/scraper.py',SCRAPER_SHA)]:
        path=directory/'resources'/'lib'/name
        need(path.is_file() and not path.is_symlink() and path.stat().st_size<=1_000_000)
        data=path.read_bytes();need(hashlib.sha256(data).hexdigest().startswith(prefix))
        if name=='entry.py':raw=data
    places=[(master,'addon_data/'+contract.HELPER+'/players'),(master,'addon_data/'+contract.HELPER+'/reconfigured_players'),(home,'addons/'+contract.HELPER+'/resources/players')]
    candidates=set();total=0
    for base,rel in places:
        folder=c.path(base,rel)
        if not folder.is_dir():continue
        for path in folder.glob('*.json'):
            total+=1;need(total<=contract.MAX_DEFS)
            d=c.load(c._read(base,rel+'/'+path.name,limit=contract.MAX_MEMBER));need(type(d) is dict)
            value=d.get('play_'+kind)
            if value is None or not (contract.refers_tmdb(value) or contract.refers_tmdb(d.get('plugin'))):continue
            t,_=contract.contract(value,kind)
            need(t is not None and not d.get('substitute'))
            candidates.add(t)
    need(len(candidates)==1);t=next(iter(candidates));pairs=dict(t.pairs)
    fields={'mode','type','tmdb_id','imdb_id','title'}|({'year'} if kind=='movie' else {'season','episode','tv_show_title'})
    need(t.path in ('','/') and set(pairs)==fields and pairs['tmdb_id']=='{tmdb}' and pairs['imdb_id']=='{imdb}' and pairs['title']=='{title_url}')
    if kind=='movie':need(pairs['type']=='movie' and pairs['year']=='{year}')
    else:need(pairs['type'] in ('tv','tvshow','episode') and pairs['season']=='{season}' and pairs['episode']=='{episode}' and pairs['tv_show_title']=='{showname_url}')
    verify_entry(raw,t)
    return t

def fixture_identity(root,kind,guard,now=None):
    f=FIXTURES[kind]
    if kind=='movie':
        i=local.current_identity(root,(f['key'],None,None,None),guard,now)
        need(i['title']==f['title'] and i['date'][:4]==f['date_year']);return i
    cache=episodes.read(root,now);need(cache is not None and cache['show']['key']==f['key'])
    hits=[e for s in cache['seasons'] if s['season']==f['season'] for e in s['episodes'] if e['episode']==f['episode']]
    need(len(hits)==1)
    i=local.current_identity(root,(f['key'],f['season'],f['episode'],hits[0]['id']),guard,now)
    need(i['title']==f['showname'] and i['episode_title']==f['title']);return i

def route_for(home,master,kind):
    t=reviewed_template(home,master,kind)
    f=FIXTURES[kind]
    fields={'tmdb','imdb','title','year'} if kind=='movie' else {'tmdb','imdb','title','showname','season','episode'}
    return contract.render(t,{k:f[k] for k in fields})

def arm_record(kind,identity,now=None):
    now=int(time.time()) if now is None else now
    return {'version':1,'profile':'ross','kind':kind,'identity':identity,'nonce':secrets.token_hex(16),'issued':now,'expires':now+ARM_TTL,'used':False}

def read(master):
    raw=c._read(master,REL,limit=8192)
    if raw is None:return None,None
    d=c.load(raw)
    need(type(d) is dict and set(d)=={'version','profile','kind','identity','nonce','issued','expires','used'})
    need(type(d['version']) is int and d['version']==1 and d['profile']=='ross' and d['kind'] in FIXTURES and type(d['used']) is bool and type(d['nonce']) is str and re.fullmatch(r'[a-f0-9]{32}',d['nonce']))
    need(type(d['issued']) is int and type(d['expires']) is int and d['expires']-d['issued']==ARM_TTL)
    local.identity(d['identity']);return d,raw

def available(master,now=None):
    try:
        now=int(time.time()) if now is None else now
        d,_=read(master)
        return d if d and not d['used'] and d['issued']<=now<d['expires'] else None
    except Exception:return None

def parent_arm(home,master,root,guard,D):
    guard()
    choice=D.select('Supervised streaming compatibility test',['Arm Cars (2006)','Arm Bluey S1E1','Disarm test'])
    if choice<0:return
    if choice==2:
        guard();c.tx.write(c.path(master,REL),None);D.ok('Supervised test','Disarmed.');return
    if choice not in (0,1):return
    kind=('movie','episode')[choice]
    current=fixture_identity(root,kind,guard)
    route_for(home,master,kind)
    if not D.yesno('Supervised streaming only','Keep a parent in the room. Use only services you are authorised to access, with certificate verification enabled. The existing player may mislabel the actual video or return a source dialog. The test only checks selected identity and reported playback metadata, not content. Arm one exact playback for 15 minutes?'):return
    guard();need(fixture_identity(root,kind,guard)==current)
    payload=c.dump(arm_record(kind,current));c.tx.write(c.path(master,REL),payload)
    guard();need(c._read(master,REL,limit=8192)==payload)
    D.ok('Supervised test armed','Switch to Ross. Open PETFLIX child setup video add-on, select Supervised playback test. Keep watching. The permission is one-use and expires after 15 minutes.')

def claim(home,master,root,nonce,guard,clock=time.time):
    """Durably consume exactly one arm before a playback call. No retry."""
    guard();record,raw=read(master);now=int(clock())
    need(record is not None and not record['used'] and record['nonce']==nonce and record['issued']<=now<record['expires'])
    need(fixture_identity(root,record['kind'],guard,now)==record['identity'])
    route=route_for(home,master,record['kind'])
    guard();need(read(master)==(record,raw) and int(clock())<record['expires'])
    used=dict(record,used=True);payload=c.dump(used)
    c.tx.write(c.path(master,REL),payload);guard();need(read(master)==(used,payload))
    return used,payload,route

def metadata_ok(item,identity):
    if type(item) is not dict:return False
    if identity['kind']=='movie':
        required={'title':identity['title'],'year':int(identity['date'][:4])}
    else:required={'title':identity['episode_title'],'showtitle':identity['title'],'season':identity['season'],'episode':identity['episode']}
    for field,want in required.items():
        got=item.get(field)
        if type(want) is str:
            if type(got) is not str or got.strip().casefold()!=want.casefold():return False
        elif type(got) is not int or got!=want:return False
    # If the player supplies a recognised TMDb ID, known mismatches must deny.
    unique=item.get('uniqueid',{})
    if isinstance(unique,dict) and 'tmdb' in unique:
        expected=identity.get('episode_id') if identity['kind']=='tv' else int(identity['key'].split(':')[1])
        if str(unique['tmdb'])!=str(expected):return False
    return True

def source_digest(source):
    try:
        need(type(source) is str and 0<len(source)<=8192 and not any(ord(ch)<=32 or ord(ch)>=127 or ch in '|\\' for ch in source))
        p=urlsplit(source)
        # Native HTTPS only. No injected headers, auth, plugin redirects,
        # playlists or unencrypted fallback. This does not certify the
        # upstream resolver's transport or the content.
        need(p.scheme=='https' and p.hostname and p.username is None and p.password is None and p.port in (None,443) and not p.fragment and p.path and not p.path.lower().endswith(('.m3u','.pls','.strm')))
        return hashlib.sha256(source.encode()).hexdigest()
    except Exception:return None

class Session:
    def __init__(self,record,payload,current,clock=time.monotonic):
        self.record=record;self.payload=payload;self.current=current;self.clock=clock;self.start=clock()
        self.source=None;self.pending=None;self.closed=False
    def close(self):
        self.closed=True;self.source=None;self.pending=None;return False
    def alive(self):
        try:return not self.closed and 0<=self.clock()-self.start<SESSION_TTL and self.current() is True
        except Exception:return False
    def idle(self,starts):
        if self.source is not None or self.pending is not None or starts or not self.alive() or self.clock()-self.start>=START_TTL:return self.close()
        return True
    def observe(self,starts,playing_video,source,playlist,item):
        if not self.alive() or not playing_video or playlist or not metadata_ok(item,self.record['identity']):return self.close()
        digest=source_digest(source)
        if digest is None:return self.close()
        if self.source is None:
            if self.clock()-self.start>=START_TTL or starts not in (0,1):return self.close()
            # Kodi can expose valid playing metadata shortly before AVStarted.
            # In this explicitly supervised test only, hold the same exact
            # HTTPS digest for at most 750ms while awaiting that event.
            if self.pending is not None and (digest!=self.pending[0] or self.clock()-self.pending[1]>=.75):return self.close()
            if starts==0:
                if self.pending is None:self.pending=(digest,self.clock())
                return True
            self.source=digest;self.pending=None
        elif starts or self.source!=digest:return self.close()
        return True

def selection_url(record):
    need(type(record) is dict and type(record.get('nonce')) is str and re.fullmatch(r'[a-f0-9]{32}',record['nonce']))
    return c.URL+'?supervised='+record['nonce']

def select(master,root,query,guard,window):
    nonce=query[len('?supervised='):] if query.startswith('?supervised=') else ''
    need(query=='?supervised='+nonce and re.fullmatch(r'[a-f0-9]{32}',nonce))
    guard();record=available(master)
    heartbeat=window.getProperty(READY)
    need(type(heartbeat) is str and heartbeat.isdecimal() and len(heartbeat)<=12 and 0<=int(time.time())-int(heartbeat)<=3)
    need(record is not None and record['nonce']==nonce and fixture_identity(root,record['kind'],guard)==record['identity'])
    guard();window.setProperty(MAILBOX,nonce)

class Runtime:
    """Service-owned launch and one observed playback. No provider API calls."""
    def __init__(self,player,window,active,roots,xbmc,xbmcvfs,clock=time.monotonic):
        self.player=player;self.window=window;self.active=active;self.roots=roots
        self.xbmc=xbmc;self.vfs=xbmcvfs;self.clock=clock;self.session=None
    def status(self,value):
        if self.window.getProperty(STATUS)==value:return
        self.window.setProperty(STATUS,value)
        if value in ('HELD','STOPPED_BY_GUARD','ENDED_OR_NO_START'):
            try:
                import xbmcgui
                xbmcgui.Dialog().notification('PETFLIX supervised test',{'HELD':'Could not start the approved title.','STOPPED_BY_GUARD':'Test stopped: playback could not be matched.','ENDED_OR_NO_START':'Test ended or did not start.'}[value])
            except Exception:pass
    def context(self):
        import stability
        home,master=self.roots();reg,raw=c.registry(master);root=reg['ross']
        need(self.active()=='ross' and Path(self.vfs.translatePath('special://profile/')).resolve()==root and Path(self.vfs.translatePath('special://database/')).resolve()==root/'Database' and c.read(root,stability.JOURNAL) is None)
        return home,master,root,raw
    def rpc(self,method,params=None):
        import json
        result=json.loads(self.xbmc.executeJSONRPC(json.dumps({'jsonrpc':'2.0','id':1,'method':method,'params':params or {}})))
        need(type(result) is dict and result.get('id')==1 and 'error' not in result and 'result' in result)
        return result['result']
    def addon_ready(self):
        result=self.rpc('Addons.GetAddonDetails',{'addonid':contract.ADDON,'properties':['version','enabled']})
        addon=result.get('addon',{})
        need(addon.get('addonid')==contract.ADDON and addon.get('version')==VERSION and addon.get('enabled') is True)
    def item(self,source):
        active=self.rpc('Player.GetActivePlayers')
        need(type(active) is list and len(active)==1 and active[0].get('type')=='video' and type(active[0].get('playerid')) is int)
        # These fields were observed by the previous adult proof. Optional
        # unique IDs cannot be required if the reviewed player omits them.
        out=self.rpc('Player.GetItem',{'playerid':active[0]['playerid'],'properties':['title','year','showtitle','season','episode','file','uniqueid']})
        item=out.get('item')
        need(type(item) is dict and item.get('file')==source)
        return item
    def before(self):
        nonce=self.window.getProperty(MAILBOX)
        if nonce:self.window.clearProperty(MAILBOX)
        if self.active()!='ross':
            self.window.clearProperty(READY)
            if self.session:self.session.close();self.session=None
            return
        self.window.setProperty(READY,str(int(time.time())))
        if self.session:
            if not self.player.isPlaying():
                observed=self.session.source is not None
                if not self.session.idle(self.player.consume_start()):
                    self.session=None;self.status('OBSERVED_THEN_ENDED' if observed else 'ENDED_OR_NO_START')
            if nonce:self.status('BUSY_OR_ALREADY_USED')
            return
        if not nonce:return
        try:
            need(re.fullmatch(r'[a-f0-9]{32}',nonce) and not self.player.isPlaying())
            need(self.xbmc.PlayList(self.xbmc.PLAYLIST_VIDEO).size()<=1 and self.xbmc.PlayList(self.xbmc.PLAYLIST_MUSIC).size()<=1)
            context=self.context();home,master,root,_=context
            def guard():need(self.context()==context)
            self.addon_ready()
            record,payload,route=claim(home,master,root,nonce,guard)
            def current():
                guard()
                return read(master)==(record,payload) and fixture_identity(root,record['kind'],guard)==record['identity']
            guard();need(current() and not self.player.isPlaying())
            self.player.consume_start()
            self.session=Session(record,payload,current,self.clock)
            # One existing reviewed plugin request. No raw HTTP source is
            # passed or printed by PETFLIX; the authorised player resolves it.
            self.status('STARTING')
            self.xbmc.executebuiltin('PlayMedia('+route+')')
        except Exception:
            if self.session:self.session.close()
            self.session=None;self.status('HELD')
    def observe(self,starts,playing_video,source,playlist):
        if not self.session:return None
        try:
            # At first AVStarted the reported item must already match;
            # otherwise fail closed rather than granting opaque startup grace.
            item=self.item(source)
            if self.session.observe(starts,playing_video,source,playlist,item):
                self.status('OBSERVED_METADATA_ONLY' if self.session.source is not None else 'WAITING_FOR_AVSTARTED');return True
        except Exception:pass
        self.session.close();self.session=None;self.status('STOPPED_BY_GUARD')
        return False
