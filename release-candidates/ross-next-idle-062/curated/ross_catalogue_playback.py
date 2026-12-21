"""Parent-enabled exact catalogue selection using the existing player.

No provider configuration, credentials or resolver code is copied or changed.
A matching player report is not independent proof of the actual video.
The existing watchdog remains fail-closed outside a specific selection.
"""
import ast
import re
import ssl
import time
from threading import Thread
from queue import SimpleQueue, Empty
from urllib.parse import urlencode
from urllib.request import Request, build_opener, HTTPSHandler, ProxyHandler
import core as c
import credentials as cred
import ross_local_media as local
import ross_episode_browser as episodes
import ross_supervised_media as sm
import tmdbmovies_direct_contract as contract
import ross_tracking_handoff as tracking
import ross_next_offer as next_offer
import ross_identity_report as identity_report
import ross_series_identity as series_identity

REL='addon_data/'+c.ID+'/ross-catalogue-playback.json'
MAILBOX='TVStreaming.Ross.Media.Catalogue.Selection'
READY='TVStreaming.Ross.Media.Catalogue.Ready'
IDLE_READY='TVStreaming.Ross.Media.Catalogue.IdleReady'
STATUS='TVStreaming.Ross.Media.Catalogue.Status'
ENABLED=b'{"version":1,"profile":"ross","enabled":true}\n'
MONITOR=b'{"version":1,"profile":"ross","enabled":true,"monitor":true}\n'
DELEGATED=b'{"version":1,"profile":"ross","enabled":true,"delegated":true}\n'
REQUEST_TTL=15
# Fixed codes only. No raw exception, metadata, credential, source or URL
# is exposed in a child notification or log.
REASONS=frozenset(('CATALOGUE_PLAYBACK_HELD','SERVICE_NOT_READY','ENTRY_PARSE_FAILED',
 'ENTRY_DISPATCH_SCOPE','ENTRY_DISPATCH_AMBIGUOUS','TEMPLATE_FIELDS_CHANGED',
 'TEMPLATE_MOVIE_TYPE_CHANGED','TEMPLATE_EPISODE_TYPE_CHANGED','ENTRY_SOURCE_MISSING',
 'PLAYER_DEFINITION_LIMIT','PLAYER_DEFINITION_DEPTH','PLAYER_DEFINITION_UNREVIEWED',
 'PLAYER_DEFINITION_MISSING_OR_CONFLICT','METADATA_IDENTITY_CHANGED',
 'IMDB_ID_UNAVAILABLE','IMDB_ID_CONFLICT','METADATA_KEY_MISSING','PLAYER_UNAVAILABLE',
 'METADATA_BUSY','METADATA_TIMEOUT','METADATA_NETWORK_FAILED','METADATA_RESPONSE_INVALID',
 'SELECTION_FAILED','SELECTION_EXPIRED','SELECTION_NOT_ELIGIBLE','PROFILE_CHANGED',
 'PLAYER_CHECK_FAILED','PLAYER_ROUTE_FAILED','PLAYER_DISPATCH_FAILED',
 'PLAYBACK_BUSY','NO_PLAYBACK_START','PLAYBACK_GUARD_STOPPED','PLAYER_ITEM_UNAVAILABLE',
 'SOURCE_NOT_ALLOWED','PLAYBACK_METADATA_MISMATCH','PLAYBACK_CONTEXT_CHANGED',
 'PLAYBACK_PLAYLIST_BLOCKED','PLAYBACK_NOT_VIDEO','PLAYBACK_SESSION_CHANGED'))
def failure_code(exc,fallback):
    reason=getattr(exc,'code',None) if isinstance(exc,sm.Hold) else None
    return reason if reason in REASONS and reason!='CATALOGUE_PLAYBACK_HELD' else fallback


def need(ok,code='CATALOGUE_PLAYBACK_HELD'):
    if not ok:raise sm.Hold(code)

def mode(master):
    try:
        raw=c._read(master,REL,limit=256)
        return 'strict' if raw==ENABLED else 'monitor' if raw==MONITOR else 'delegated' if raw==DELEGATED else 'off'
    except Exception:return 'off'

def enabled(master):return mode(master)!='off' 

def parent_manage(home,master,root,guard,D):
    guard()
    if enabled(master):
        choice=D.select('Ross movie and TV playback ('+mode(master)+')',[
            'Keep current mode','Strict playback checks','Supervised monitoring test','Use normal player (parent supervised)','Disable catalogue playback'])
        if choice not in (1,2,3,4):return
        if choice==2 and not D.yesno('Supervised monitoring test',
                'Video startup and identity reporting will be monitored, not used to stop the selected video. Wrong content may play. Use only authorised media and supervise each test. Other child controls remain enabled. Continue?'):return
        if choice==3 and not D.yesno('Use normal player',
                'The existing player manages the selected movie or episode. PETFLIX reports source and metadata anomalies but does not stop playback for those reports. This does not verify the actual content or transport. Use authorised services with certificate verification and supervise each test. Continue?'):return
        guard();c.tx.write(c.path(master,REL),{1:ENABLED,2:MONITOR,3:DELEGATED,4:None}[choice]);guard()
        D.ok('Ross playback','Mode: '+mode(master)+'. Refresh Ross catalogue.')
        return
    if not cred.load(master,guard):
        D.ok('Ross playback','Save the parent TMDb metadata key in Existing setup tools first.');return
    if not D.yesno('Enable Ross movie and TV playback','Use the existing player for eligible catalogue titles only. Use authorised services with certificate verification. The player can return incorrectly labelled content; supervise initial tests. Enable until you disable it here?'):return
    guard();c.tx.write(c.path(master,REL),ENABLED);guard();need(enabled(master))
    D.ok('Ross playback','Enabled. Switch to Ross and choose a movie or TV show normally.')

def url(selection):
    return local.url(selection).replace('?local=','?catalogueplay=',1)

def route(query):
    need(type(query) is str and query.startswith('?catalogueplay=') and len(query)<=256)
    return local.route(query.replace('?catalogueplay=','?local=',1))

def select(master,root,query,guard,window):
    selection=route(query);guard();need(enabled(master))
    heartbeat=window.getProperty(READY)
    now=int(time.time());need(type(heartbeat) is str and heartbeat.isdecimal() and len(heartbeat)<=12 and 0<=now-int(heartbeat)<=3,'SERVICE_NOT_READY')
    local.current_identity(root,selection,guard,now)
    guard();need(enabled(master))
    # Only an exact catalogue selector and timestamp; no URL or metadata accepted.
    window.setProperty(MAILBOX,str(now)+'|'+query)

def _branch(raw,mode=None):
    """Find an unambiguous literal playback dispatch, not a byte/line match."""
    try:tree=ast.parse(raw)
    except (SyntaxError,ValueError,TypeError):raise sm.Hold('ENTRY_PARSE_FAILED') from None
    funcs=[n for n in ast.walk(tree) if isinstance(n,ast.FunctionDef) and n.name=='run_plugin']
    need(len(funcs)==1,'ENTRY_DISPATCH_SCOPE')
    branches=[]
    for node in ast.walk(funcs[0]):
        if not isinstance(node,ast.If):continue
        literal=sm._mode_literal(node.test)
        if literal is None or mode is not None and literal!=mode:continue
        # Only the selected branch body, not its elif/else alternatives.
        calls=[n for n in ast.walk(ast.Module(body=node.body,type_ignores=[])) if isinstance(n,ast.Call) and ((isinstance(n.func,ast.Name) and n.func.id=='list_sources') or (isinstance(n.func,ast.Attribute) and n.func.attr=='list_sources'))]
        if len(calls)==1:branches.append(literal)
    need(len(branches)==1,'ENTRY_DISPATCH_AMBIGUOUS')
    chosen=branches[0]
    # Reject another literal dispatch for the same mode, including a
    # multi-value membership branch that could shadow the playback call.
    def matches(test):
        if not isinstance(test,ast.Compare) or len(test.ops)!=1:return False
        left,right=test.left,test.comparators[0]
        return sm._mode_literal(test)==chosen or (isinstance(test.ops[0],ast.In) and isinstance(left,ast.Name) and left.id=='mode' and isinstance(right,(ast.Tuple,ast.List,ast.Set)) and any(isinstance(v,ast.Constant) and str(v.value)==chosen for v in right.elts))
    need(sum(isinstance(n,ast.If) and matches(n.test) for n in ast.walk(funcs[0]))==1,'ENTRY_DISPATCH_AMBIGUOUS')
    return chosen

def _shape(t,kind,raw):
    pairs=dict(t.pairs)
    fields={'mode','type','tmdb_id','imdb_id','title'}|({'year'} if kind=='movie' else {'season','episode','tv_show_title'})
    need(t.path in ('','/') and set(pairs)==fields and pairs['tmdb_id']=='{tmdb}' and pairs['imdb_id']=='{imdb}' and pairs['title']=='{title_url}','TEMPLATE_FIELDS_CHANGED')
    if kind=='movie':need(pairs['type']=='movie' and pairs['year']=='{year}','TEMPLATE_MOVIE_TYPE_CHANGED')
    else:need(pairs['type'] in ('tv','tvshow','episode') and pairs['season']=='{season}' and pairs['episode']=='{episode}' and pairs['tv_show_title']=='{showname_url}','TEMPLATE_EPISODE_TYPE_CHANGED')
    _branch(raw,pairs['mode']);return t

def player_template(home,master,kind):
    need(kind in ('movie','episode'))
    path=c.path(home,'addons/'+contract.ADDON+'/resources/lib/entry.py')
    need(path.is_file() and not path.is_symlink() and path.stat().st_size<=1_000_000,'ENTRY_SOURCE_MISSING')
    raw=path.read_bytes()
    places=[(master,'addon_data/'+contract.HELPER+'/players'),(master,'addon_data/'+contract.HELPER+'/reconfigured_players'),(home,'addons/'+contract.HELPER+'/resources/players')]
    candidates={};total=0
    for base,rel in places:
        folder=c.path(base,rel)
        if not folder.is_dir():continue
        paths=folder.rglob('*.json') if base==home else folder.glob('*.json')
        for path in paths:
            total+=1;need(total<=contract.MAX_DEFS,'PLAYER_DEFINITION_LIMIT')
            need(len(path.relative_to(folder).parts)<=5,'PLAYER_DEFINITION_DEPTH')
            data=c.load(c._read(base,path.relative_to(base).as_posix(),limit=contract.MAX_MEMBER));need(type(data) is dict)
            value=data.get('play_'+kind)
            if value is None or not (contract.refers_tmdb(value) or contract.refers_tmdb(data.get('plugin'))):continue
            t,_=contract.contract(value,kind);need(t is not None and not data.get('substitute'),'PLAYER_DEFINITION_UNREVIEWED')
            _shape(t,kind,raw);candidates[(t.path,tuple(sorted(t.pairs)))]=t
    if not candidates and kind=='movie':
        # Same exact movie field contract as the accepted adult route; only
        # a single literal playback branch may supply the mode.
        mode=_branch(raw)
        t,_=contract.contract('plugin://'+contract.ADDON+'/?mode='+mode+'&type=movie&tmdb_id={tmdb}&imdb_id={imdb}&title={title_url}&year={year}',kind)
        need(t is not None);return _shape(t,kind,raw)
    need(len(candidates)==1,'PLAYER_DEFINITION_MISSING_OR_CONFLICT')
    return next(iter(candidates.values()))

def metadata(token,identity):
    """Read exact TMDb metadata, never a streaming URL. Runs off service loop."""
    cred.valid(token);local.identity(identity)
    media=identity['kind'];ident=int(identity['key'].split(':')[1])
    params={'language':'en-IE','append_to_response':'external_ids'}
    headers={'Accept':'application/json','User-Agent':'PETFLIX/Metadata'}
    if re.fullmatch(r'[0-9a-fA-F]{32}',token):params['api_key']=token
    else:headers['Authorization']='Bearer '+token
    target='https://api.themoviedb.org/3/'+media+'/'+str(ident)+'?'+urlencode(params)
    ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT);ctx.load_default_certs()
    opener=build_opener(ProxyHandler({}),episodes.NoRedirect(),HTTPSHandler(context=ctx))
    with opener.open(Request(target,headers=headers),timeout=10) as response:
        need(response.status==200 and response.geturl()==target)
        raw=response.read(2_000_001)
    need(len(raw)<=2_000_000)
    return metadata_fields(c.load(raw),identity)

def metadata_fields(data,identity):
    local.identity(identity);movie=identity['kind']=='movie';ident=int(identity['key'].split(':')[1])
    need(type(data) is dict and type(data.get('id')) is int and data['id']==ident and data.get('adult') is False,'METADATA_IDENTITY_CHANGED')
    need(data.get('title' if movie else 'name')==identity['title'] and data.get('release_date' if movie else 'first_air_date')==identity['date'],'METADATA_IDENTITY_CHANGED')
    ids=data.get('external_ids');need(type(ids) is dict)
    imdb=ids.get('imdb_id');need(type(imdb) is str and re.fullmatch(r'tt[0-9]{7,12}',imdb),'IMDB_ID_UNAVAILABLE')
    if movie:
        need(data.get('imdb_id') in (None,imdb),'IMDB_ID_CONFLICT')
        return {'tmdb':ident,'imdb':imdb,'title':identity['title'],'year':int(identity['date'][:4])}
    return {'tmdb':ident,'imdb':imdb,'title':identity['episode_title'],'showname':identity['title'],'season':identity['season'],'episode':identity['episode']}

def render_episodes(handle,query,root,master,guard,gui,plugin,local_rows=()):
    """Load a selected show/season on demand using the existing TMDb key."""
    key,season,episode,ep_id=episodes.route(query);guard();need(enabled(master))
    item=episodes.eligible(root,key);need(item is not None)
    if episode is not None:
        # Normal playable rows use our own exact catalogue selector.
        return episodes.render(handle,query,root,guard,gui,plugin,local_rows=local_rows,local_url=local.url,stream_url=url)
    cache=episodes.read(root)
    cached=season is not None and episodes.matches(cache,item) and any(s['season']==season for s in cache['seasons'])
    if cached and episodes.read_display(root,cache) is not None:
        return episodes.render(handle,query,root,guard,gui,plugin,local_rows=local_rows,local_url=local.url,stream_url=url)
    if cached:
        # Existing v1 episode lists remain usable during a failed artwork
        # refresh; fetch the display sidecar once on first upgraded visit.
        try:
            token=cred.load(master,guard);need(token is not None,'METADATA_KEY_MISSING')
            details=episodes.fetch_metadata(token,key,season,guard)
            episodes.save_display(root,cache,details,guard)
        except (OSError,ValueError,TypeError,KeyError):pass
        return episodes.render(handle,query,root,guard,gui,plugin,local_rows=local_rows,local_url=local.url,stream_url=url)
    token=cred.load(master,guard);need(token is not None,'METADATA_KEY_MISSING')
    show=episodes.fetch_metadata(token,key,None,guard)
    need(type(show.get('id')) is int and show['id']==int(key.split(':')[1]) and show.get('adult') is False and show.get('name')==item['title'] and show.get('first_air_date')==item['date'])
    if season is None:
        summary=show.get('seasons');need(type(summary) is list and len(summary)<=101 and all(type(s) is dict for s in summary))
        numbers=sorted(s['season_number'] for s in summary if episodes.number(s.get('season_number'),100) and episodes.date(s.get('air_date')))
        need(numbers and len(set(numbers))==len(numbers));guard();need(enabled(master) and episodes.eligible(root,key)==item)
        plugin.setPluginCategory(handle,item['title']);plugin.setContent(handle,'seasons')
        extra=episodes.series_display(root,item)
        for n in numbers:
            li=gui.ListItem(label='Season '+str(n),offscreen=True);li.setProperty('IsPlayable','false')
            episodes.season_item(li,item,n,next(x for x in summary if x['season_number']==n),extra)
            plugin.addDirectoryItem(handle,c.URL+'?'+urlencode({'episodes':key,'season':n}),li,isFolder=True)
        return True
    details=episodes.fetch_metadata(token,key,season,guard)
    cache=episodes.normalize(item,show,season,details);guard();need(enabled(master))
    episodes.save(root,cache,guard,item)
    episodes.save_display(root,cache,details,guard)
    return episodes.render(handle,query,root,guard,gui,plugin,local_rows=local_rows,local_url=local.url,stream_url=url)

class IdentitySession(sm.Session):
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs);self.handoff=None
    def close(self):
        try:
            if self.handoff:self.handoff.close()
        except Exception:pass
        self.handoff=None
        return super().close()

class MonitorSession(IdentitySession):
    """Parent-supervised test of one eligible request; never a general player exemption."""
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs);self.events=0;self.reported=set()
    def idle(self,starts):
        if self.source is not None or not self.alive() or self.clock()-self.start>=sm.START_TTL:return self.close()
        if starts not in (0,1) or starts+self.events>1:return self.close()
        self.events+=starts
        return True
    def inspect(self,starts,playing_video,source,playlist,item):
        if not self.alive():return False,'PLAYBACK_CONTEXT_CHANGED'
        if playlist:return False,'PLAYBACK_PLAYLIST_BLOCKED'
        if starts not in (0,1) or starts+self.events>1:return False,'PLAYBACK_SESSION_CHANGED'
        self.events+=starts
        if self.source is None and self.clock()-self.start>=sm.START_TTL:return False,'NO_PLAYBACK_START'
        if not playing_video:
            # Treat startup state as an observation, within the existing start deadline.
            # Once bound, a change to another item is still outside this request.
            if self.source is not None and sm.source_digest(source)!=self.source:return False,'PLAYBACK_SESSION_CHANGED'
            return True,'PLAYBACK_NOT_VIDEO'
        digest=sm.source_digest(source)
        # Keep the existing transport boundary, one item and profile scope.
        if digest is None:return False,'SOURCE_NOT_ALLOWED'
        if self.source is not None and self.source!=digest:return False,'PLAYBACK_SESSION_CHANGED'
        if self.events==1:self.source=digest
        try:matched=sm.metadata_ok(item(source),self.record['identity'])
        except Exception:return True,'PLAYER_ITEM_UNAVAILABLE'
        if not matched:return True,'PLAYBACK_METADATA_MISMATCH'
        return True,'OBSERVED_METADATA_ONLY' if self.source is not None else 'WAITING_FOR_AVSTARTED'

class DelegatedSession(MonitorSession):
    """Observe the normal player's reports, without treating those reports as access policy.

    Only exists after a guarded catalogue request. No URL, headers, provider,
    account or transport settings are passed/modified by this observer.
    """
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs);self.diagnostics=set();self.last_report=None;self.compatibility=None
    def alive(self):
        # The existing request deadline applies before playback begins; a
        # long-running selected film is not terminated by a clock cap.
        try:return not self.closed and self.clock()>=self.start and self.current() is True
        except Exception:return False
    def idle(self,starts):
        # End the exemption as soon as the observed playback ends; do not
        # authorise a later independent selection.
        if self.source is not None or not self.alive() or self.clock()-self.start>=sm.START_TTL:return self.close()
        if starts:self.diagnostics.add('PLAYER_START_EVENT_OBSERVED')
        return True
    def inspect(self,starts,playing_video,source,playlist,item):
        self.diagnostics=set()
        if not self.alive():return False,'PLAYBACK_CONTEXT_CHANGED'
        if playlist:return False,'PLAYBACK_PLAYLIST_BLOCKED'
        if self.source is None and self.clock()-self.start>=sm.START_TTL:return False,'NO_PLAYBACK_START'
        if starts:
            self.events+=starts
            if self.events>1:self.diagnostics.add('PLAYER_START_EVENT_OBSERVED')
        if not playing_video:return True,'PLAYBACK_NOT_VIDEO'
        # Source report format is not a trusted statement of the underlying
        # connection. Do not use it to stop a selected video or alter the
        # existing player's own TLS/certificate/provider configuration.
        self.source='observed'
        digest=sm.source_digest(source)
        if digest is None:self.diagnostics.add('SOURCE_REPORT_UNRECOGNISED')
        elif self.last_report is not None and digest!=self.last_report:
            self.diagnostics.add('PLAYER_SOURCE_REPORT_CHANGED')
        if digest is not None:self.last_report=digest
        try:
            observed=item(source);identity=self.record['identity']
            matched=sm.metadata_ok(observed,identity)
            if not matched and self.compatibility and self.compatibility(observed,identity):
                matched=True
                self.diagnostics.add('SERIES_ID_REPORT_COMPATIBLE')
        except Exception:return True,'PLAYER_ITEM_UNAVAILABLE'
        if not matched:return True,'PLAYBACK_METADATA_MISMATCH'
        return True,'SOURCE_REPORT_UNRECOGNISED' if digest is None else 'OBSERVED_METADATA_ONLY'

class CatalogueRuntime(sm.Runtime):
    """One service-owned selection/session, with metadata fetched off-thread."""
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs);self.pending=None;self.worker=None;self.next_offer_checked=-100;self.identity_report_checked=-100
    def status(self,value,reason=None):
        failure=value in ('HELD','STOPPED_BY_GUARD','ENDED_OR_NO_START')
        if failure and reason not in REASONS:
            reason={'HELD':'CATALOGUE_PLAYBACK_HELD','STOPPED_BY_GUARD':'PLAYBACK_GUARD_STOPPED','ENDED_OR_NO_START':'NO_PLAYBACK_START'}[value]
        label=value+(':'+reason if failure else '')
        if self.window.getProperty(STATUS)!=label:self.window.setProperty(STATUS,label)
        if failure:
            try:
                import xbmcgui
                xbmcgui.Dialog().notification('PETFLIX','Playback unavailable ['+reason+']',time=8000)
            except Exception:pass
    def observe(self,starts,playing_video,source,playlist):
        if not self.session:return None
        if isinstance(self.session,MonitorSession):
            if isinstance(self.session,DelegatedSession):
                self.session.compatibility=lambda item,identity:series_identity.runtime_compatible(self.player,item,identity)
            observed=None
            def observed_item(source):
                nonlocal observed
                observed=self.item(source)
                return observed
            allow,reason=self.session.inspect(starts,playing_video,source,playlist,observed_item)
            if allow:
                if playing_video and reason in ('OBSERVED_METADATA_ONLY','SOURCE_REPORT_UNRECOGNISED'):next_offer.update(self,source)
                else:next_offer.clear(self.window)
                if playing_video:identity_report.record(self,observed,reason)
                label='MONITOR:'+reason
                if self.window.getProperty(STATUS)!=label:self.window.setProperty(STATUS,label)
                for code in sorted({reason}|getattr(self.session,'diagnostics',set())):
                    if code in self.session.reported:continue
                    self.session.reported.add(code)
                    try:self.xbmc.log('PETFLIX Ross MONITOR:'+code,self.xbmc.LOGINFO)
                    except Exception:pass
                    if code=='PLAYBACK_METADATA_MISMATCH' or (code=='PLAYER_ITEM_UNAVAILABLE' and not isinstance(self.session,DelegatedSession)):
                        try:
                            import xbmcgui
                            xbmcgui.Dialog().notification('PETFLIX monitor','Parent check required ['+code+']',time=8000)
                        except Exception:pass
                return True
            next_offer.clear(self.window);self.session.close();self.session=None;self.status('STOPPED_BY_GUARD',reason)
            return False
        reason='PLAYBACK_SESSION_CHANGED'
        try:
            if not self.session.alive():reason='PLAYBACK_CONTEXT_CHANGED'
            elif not playing_video:reason='PLAYBACK_NOT_VIDEO'
            elif playlist:reason='PLAYBACK_PLAYLIST_BLOCKED'
            elif sm.source_digest(source) is None:reason='SOURCE_NOT_ALLOWED'
            else:
                reason='PLAYER_ITEM_UNAVAILABLE'
                item=self.item(source)
                reason='PLAYBACK_METADATA_MISMATCH'
                if sm.metadata_ok(item,self.session.record['identity']):
                    reason='PLAYBACK_SESSION_CHANGED'
                    if self.session.observe(starts,playing_video,source,playlist,item):
                        self.status('OBSERVED_METADATA_ONLY' if self.session.source is not None else 'WAITING_FOR_AVSTARTED')
                        return True
        except Exception:pass
        next_offer.clear(self.window);self.session.close();self.session=None;self.status('STOPPED_BY_GUARD',reason)
        return False
    def addon_ready(self):
        addon=self.rpc('Addons.GetAddonDetails',{'addonid':contract.ADDON,'properties':['version','enabled']}).get('addon',{})
        need(addon.get('addonid')==contract.ADDON and addon.get('enabled') is True and isinstance(addon.get('version'),str) and bool(addon['version']),'PLAYER_UNAVAILABLE')
    def before(self):
        request=self.window.getProperty(MAILBOX)
        if request:self.window.clearProperty(MAILBOX)
        try:context=self.context();home,master,root,_=context;need(enabled(master))
        except Exception:
            self.window.clearProperty(READY);self.pending=None
            if self.session:self.session.close();self.session=None
            return
        self.window.setProperty(READY,str(int(time.time())))
        def guard():need(self.context()==context and enabled(master))
        if self.session:
            if not self.player.isPlaying():
                observed=self.session.source is not None
                if not self.session.idle(self.player.consume_start()):
                    self.session=None;self.status('ENDED' if observed else 'ENDED_OR_NO_START')
            return
        if self.pending:
            start,expected,selection,identity,queue=self.pending
            try:
                stage='METADATA_TIMEOUT'
                need(self.clock()-start<REQUEST_TTL,'METADATA_TIMEOUT')
                need(context==expected,'PROFILE_CHANGED');need(not self.player.isPlaying(),'PLAYBACK_BUSY')
                try:fields,reason=queue.get_nowait()
                except Empty:return
                self.pending=None
                if reason:raise sm.Hold(reason)
                stage='SELECTION_NOT_ELIGIBLE'
                need(fields is not None and local.current_identity(root,selection,guard)==identity,'SELECTION_NOT_ELIGIBLE')
                stage='PLAYER_CHECK_FAILED';self.addon_ready()
                stage='PLAYER_ROUTE_FAILED';t=player_template(home,master,'movie' if identity['kind']=='movie' else 'episode')
                route_value=contract.render(t,fields)
                chosen_mode=mode(master)
                def current():
                    guard();return mode(master)==chosen_mode and local.current_identity(root,selection,guard)==identity
                guard();need(current() and not self.player.isPlaying() and self.xbmc.PlayList(self.xbmc.PLAYLIST_VIDEO).size()<=1 and self.xbmc.PlayList(self.xbmc.PLAYLIST_MUSIC).size()<=1)
                self.player.consume_start()
                session_type={'monitor':MonitorSession,'delegated':DelegatedSession}.get(chosen_mode,sm.Session)
                self.session=session_type({'identity':identity},None,current,self.clock)
                self.identity_report_checked=-100
                stage='PLAYER_DISPATCH_FAILED';self.status('STARTING')
                # Only the existing delegated daily mode uses the candidate
                # handoff; strict and legacy supervised modes stay unchanged.
                def dispatch_guard():
                    return current() and not self.player.isPlaying() and self.xbmc.PlayList(self.xbmc.PLAYLIST_VIDEO).size()<=1 and self.xbmc.PlayList(self.xbmc.PLAYLIST_MUSIC).size()<=1
                if chosen_mode=='delegated' and tracking.launch(self,self.session,identity,fields,route_value,dispatch_guard):
                    pass
                else:
                    need(dispatch_guard())
                    self.xbmc.executebuiltin('PlayMedia('+route_value+')')
            except Exception as exc:
                self.pending=None
                if self.session:self.session.close();self.session=None
                self.status('HELD',failure_code(exc,stage))
            return
        if not request:return
        try:
            need(self.worker is None or not self.worker.is_alive(),'METADATA_BUSY')
            stage='SELECTION_FAILED'
            issued,query=request.split('|',1);now=int(time.time())
            need(issued.isdecimal() and len(issued)<=12 and 0<=now-int(issued)<=3,'SELECTION_EXPIRED')
            need(not self.player.isPlaying(),'PLAYBACK_BUSY')
            stage='SELECTION_NOT_ELIGIBLE';selection=route(query);identity=local.current_identity(root,selection,guard)
            stage='PLAYER_CHECK_FAILED';self.addon_ready()
            stage='METADATA_KEY_MISSING';token=cred.load(master,guard);need(token is not None,'METADATA_KEY_MISSING')
            queue=SimpleQueue();self.pending=(self.clock(),context,selection,identity,queue)
            def load():
                try:queue.put((metadata(token,identity),None))
                except Exception as exc:queue.put((None,failure_code(exc,'METADATA_NETWORK_FAILED')))
            self.worker=Thread(target=load,daemon=True);self.worker.start();self.status('LOADING')
        except Exception as exc:self.pending=None;self.status('HELD',failure_code(exc,locals().get('stage','SELECTION_FAILED')))

class Runtime:
    """Keep the old supervised diagnostic independent of the daily route."""
    def __init__(self,*args,**kwargs):
        self.daily=CatalogueRuntime(*args,**kwargs);self.legacy=sm.Runtime(*args,**kwargs)
        self.window=self.daily.window;self.session=None;self.selected=self.legacy
    def before(self):
        daily=self.daily.active()=='ross' and enabled(self.daily.roots()[1])
        target=self.daily if daily else self.legacy
        other=self.legacy if daily else self.daily
        other.window.clearProperty(sm.READY if daily else READY)
        other.window.clearProperty(sm.MAILBOX if daily else MAILBOX)
        if other.session:other.session.close();other.session=None
        if not daily:
            self.daily.pending=None;next_offer.clear(self.window);identity_report.clear(self.window)
        self.selected=target;target.before();self.session=target.session
        if not daily or not self.session:
            next_offer.clear(self.window);self.daily.next_offer_checked=-100
        # A separate idle-only heartbeat is published after service cleanup.
        # It is advisory; the existing selection and session guards remain authoritative.
        heartbeat=self.window.getProperty(READY)
        now=int(time.time())
        if (daily and self.session is None and self.daily.pending is None
                and not self.daily.player.isPlaying() and not self.window.getProperty(MAILBOX)
                and isinstance(heartbeat,str) and heartbeat.isdecimal() and len(heartbeat)<=12
                and 0<=now-int(heartbeat)<=3):
            self.window.setProperty(IDLE_READY,str(now))
        elif self.window.getProperty(IDLE_READY):self.window.clearProperty(IDLE_READY)
    def observe(self,*args):
        result=self.selected.observe(*args);self.session=self.selected.session;return result
    def clear(self):
        for rt in (self.daily,self.legacy):
            if rt.session:rt.session.close();rt.session=None
        self.daily.pending=None;self.session=None
        for key in (READY,IDLE_READY,MAILBOX,sm.READY,sm.MAILBOX,next_offer.PROPERTY,identity_report.PROPERTY,identity_report.ENTRY):self.window.clearProperty(key)
