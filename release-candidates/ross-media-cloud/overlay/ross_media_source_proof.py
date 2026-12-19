"""Supervised parent-only exact-source playback proof.
No child routes, credentials persisted, external add-on delegation, playback grants
or watchdog changes. The packaged synthetic clip is not a catalogue title.
"""
import hashlib,json,re,ssl,time
from pathlib import Path
from queue import SimpleQueue,Empty
from urllib.request import Request,build_opener,HTTPSHandler,HTTPRedirectHandler,ProxyHandler
from urllib.parse import urlencode
from urllib.error import HTTPError
import catalogue as cat
import playback_pilot as pilot

FIXTURE='source-test.mp4'
FIXTURE_SHA256='284ec90559702de734e8c72620350e1d0003bc44c5ae215f341188827570e736'

class ProofError(ValueError):pass

def require(ok,reason):
    if not ok:raise ProofError(reason)

def number(v,limit):return type(v) is int and 1<=v<=limit

def identity(item,season=None,episode=None,season_data=None):
    """The movie/show comes from the current eligible snapshot. An episode must
    additionally be exact in a trusted TMDb season response. Neither implies
    episode-level age suitability or source identity.
    """
    require(isinstance(item,dict) and cat.valid_key(item.get('key')) and item.get('kind')==item['key'].split(':')[0] and cat.clean_text(item.get('title'),220) and cat.date_ok(item.get('date')),'Exact catalogue identity required')
    result={k:item[k] for k in ('key','kind','title','date')}
    if item['kind']=='movie':
        require(season is None and episode is None and season_data is None,'Unexpected episode fields')
        return result
    require(number(season,100) and number(episode,1000),'Enter a valid season and episode')
    show=int(item['key'].split(':')[1])
    require(isinstance(season_data,dict) and type(season_data.get('season_number')) is int and season_data['season_number']==season and isinstance(season_data.get('episodes'),list) and 0<len(season_data['episodes'])<=1000,'Season identity unavailable')
    seen=set();ids=set();selected=None
    for ep in season_data['episodes']:
        require(isinstance(ep,dict) and type(ep.get('show_id')) is int and ep['show_id']==show and type(ep.get('season_number')) is int and ep['season_number']==season and number(ep.get('episode_number'),1000) and cat.valid_id(ep.get('id')) and ep['episode_number'] not in seen and ep['id'] not in ids,'Ambiguous or mismatched episode identity')
        seen.add(ep['episode_number']);ids.add(ep['id'])
        if ep['episode_number']==episode:selected=ep
    require(selected is not None and cat.clean_text(selected.get('name'),220) and cat.date_ok(selected.get('air_date')),'Exact aired episode unavailable')
    return dict(result,season=season,episode=episode,episode_id=selected['id'],episode_title=selected['name'],episode_date=selected['air_date'])

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*a,**kw):return None

def season_details(token,show,season,guard):
    require(isinstance(token,str) and re.fullmatch(r'[A-Za-z0-9_.-]{24,2048}',token) and cat.valid_id(show) and number(season,100),'Valid TMDb metadata credential and identity required')
    guard()
    params={'language':'en-IE'};headers={'Accept':'application/json','User-Agent':'PETFLIX/SourceProof'}
    if re.fullmatch(r'[0-9a-fA-F]{32}',token):params['api_key']=token
    else:headers['Authorization']='Bearer '+token
    url='https://api.themoviedb.org/3/tv/'+str(show)+'/season/'+str(season)+'?'+urlencode(params)
    try:
        opener=build_opener(ProxyHandler({}),NoRedirect(),HTTPSHandler(context=ssl.create_default_context()))
        with opener.open(Request(url,headers=headers),timeout=10) as res:
            require(res.status==200 and res.geturl()==url,'Unexpected season response')
            raw=res.read(2_000_001)
        require(len(raw)<=2_000_000,'Season response too large')
        data=json.loads(raw)
    except HTTPError as exc:
        status=exc.code;exc.close()
        raise ProofError('TMDb season metadata unavailable (HTTP '+str(status)+')') from None
    except Exception:raise ProofError('TMDb season metadata unavailable') from None
    guard();return data

def source_stamp(vfs,source):
    require(pilot.valid_source(source) and vfs.exists(source),'Choose an accessible local or SMB video file')
    try:
        stat=vfs.Stat(source);size=stat.st_size();modified=stat.st_mtime()
    except Exception:raise ProofError('File source unavailable') from None
    require(type(size) is int and size>0 and type(modified) in (int,float) and modified>0,'File identity unavailable')
    return (size,modified)

def fingerprint_fixture(path):
    require(path.is_file() and path.stat().st_size<=200000,'Test clip unavailable')
    require(hashlib.sha256(path.read_bytes()).hexdigest()==FIXTURE_SHA256,'Test clip fingerprint mismatch')

def run_session(*,source,guard,current,context,stamp,initial_stamp,player,events,monitor,playlist_size,launch,clock=time.monotonic,stable_seconds=6,start_timeout=15,stop_timeout=5):
    """One exact native source, observed only inside the same parent context.
    Failures do not stop a different source or playback that the probe did not
    launch. No protected child playback is activated by this test.
    """
    require(pilot.valid_source(source),'Invalid local source')
    require(current() and not player.isPlaying() and playlist_size()<=1 and stamp()==initial_stamp,'Parent context, idle player and no multi-item playlists required')
    guard();require(current() and not player.isPlaying() and playlist_size()<=1 and stamp()==initial_stamp,'Preflight changed')
    count=0;reason='START_TIMEOUT';matched=False;stop_confirmed=False;stop_event=False;launched=False;started_at=None
    def owned():
        try:return launched and context() and player.isPlaying() and player.isPlayingVideo() and player.getPlayingFile()==source
        except Exception:return False
    def stop_owned():
        if owned():
            player.stop();return True
        return False
    def drain():
        nonlocal count,stop_event
        terminal=None
        while True:
            try:event=events.get_nowait()
            except Empty:break
            if event=='start':count+=1
            elif event=='stopped':stop_event=True;terminal='STOPPED'
            elif event=='ended':terminal='ENDED'
            elif event=='error':terminal='PLAYER_ERROR'
        return terminal
    # Drain any queued callback before issuing the only dispatch.
    drain();count=0;stop_event=False
    try:
        launched=True;launch();until=clock()+start_timeout
        while True:
            terminal=drain()
            if monitor.abortRequested() or not current():reason='CONTEXT_CHANGED';break
            if count>1:reason='MULTIPLE_STARTS';break
            if playlist_size()>1:reason='UNEXPECTED_PLAYLIST';break
            if stamp()!=initial_stamp:reason='FILE_CHANGED';break
            if terminal:reason=terminal;break
            if player.isPlaying():
                playing_file=player.getPlayingFile()
                # Kodi can report isPlaying before AVStarted/video readiness.
                # A nonempty different path is still an immediate mismatch.
                if playing_file and playing_file!=source:
                    reason='SOURCE_MISMATCH';break
                if count==1:
                    if not player.isPlayingVideo() or playing_file!=source:
                        reason='SOURCE_MISMATCH';break
                    if started_at is None:started_at=clock();matched=True
                    if clock()-started_at>=stable_seconds:
                        reason='OBSERVED'
                        if not stop_owned():reason='STOP_NOT_OWNED';break
                        deadline=clock()+stop_timeout
                        while clock()<deadline:
                            drain()
                            if count!=1 or monitor.abortRequested() or not current():break
                            if not player.isPlaying():
                                stop_confirmed=True
                                break
                            if not owned():break
                            if monitor.waitForAbort(.1):break
                        if not stop_confirmed:reason='STOP_NOT_CONFIRMED'
                        break
            if started_at is not None and not player.isPlaying():reason='PLAYBACK_ENDED_EARLY';break
            if started_at is None and clock()>=until:reason='START_TIMEOUT';break
            if monitor.waitForAbort(.1):reason='ABORTED';break
    except Exception:reason='PROBE_ERROR'
    finally:
        if launched and not stop_confirmed:
            try:stop_owned()
            except Exception:pass
    passed=reason=='OBSERVED' and matched and count==1 and stop_confirmed
    return {'passed':passed,'result':reason,'av_started':count,'exact_source_observed':matched,'stop_confirmed':stop_confirmed,'stop_event':stop_event}

def parent_proof(root,master,guard,dialog,gui):
    import xbmc,xbmcvfs,core as c,credentials as cred
    from default import active,roots,ask_key
    guard()
    registry=c.registry(master)
    def same_parent():
        try:return active()=='cricky' and roots()[1]==master and Path(xbmcvfs.translatePath('special://profile/')).resolve()==master and c.registry(master)==registry
        except Exception:return False
    choice=dialog.select('Supervised source proof',['Play the bundled test clip','Verify one eligible movie file','Verify one exact TV episode file'])
    if choice<0:return
    guard()
    snapshot_raw=None;selected=None;display_identity=None
    if choice==0:
        fixture=roots()[0]/'addons'/c.ID/'resources'/'media'/FIXTURE
        fingerprint_fixture(fixture);source=str(fixture)
        label='PETFLIX test clip';description='Original synthetic diagnostic clip; no title or child permission is associated with it.'
    elif choice in (1,2):
        query=dialog.input('Find eligible '+('movie' if choice==1 else 'TV show')).strip().casefold()
        if not query:return
        guard();snapshot_raw=c.read(root,c.SNAP);snapshot=c.read_snapshot(root)
        items=[x for x in cat.visible(snapshot) if x['kind']==('movie' if choice==1 else 'tv') and query in x['title'].casefold()][:100] if snapshot else []
        if not items:dialog.ok('Source proof','No fresh eligible title.');return
        idx=dialog.select('Choose exact eligible title',[x['title']+' ('+x['date'][:4]+') ['+x['key']+']' for x in items])
        if not 0<=idx<len(items):return
        selected=items[idx];guard()
        if choice==1:display_identity=identity(selected)
        else:
            s=dialog.input('Season number (1–100)').strip();e=dialog.input('Episode number (1–1000)').strip()
            require(bool(re.fullmatch(r'[1-9][0-9]{0,2}',s) and re.fullmatch(r'[1-9][0-9]{0,3}',e)),'Invalid season or episode')
            token=cred.load(master,guard) or ask_key(master,guard,False)
            if not token:return
            try:display_identity=identity(selected,int(s),int(e),season_details(token,int(selected['key'].split(':')[1]),int(s),guard))
            finally:token=None
        label=selected['title'] if choice==1 else selected['title']+' — S'+str(display_identity['season'])+' E'+str(display_identity['episode'])+' — '+display_identity['episode_title']
        description='Choose only a lawfully accessible local or SMB file you have verified is this exact '+('movie' if choice==1 else 'episode')+' and appropriate for Ross. Metadata does not establish source identity or episode suitability.'
        guard();source=dialog.browseSingle(1,'Choose exact verified video file','files',pilot.MASK)
        if not source:return
    else:return
    guard();initial_stamp=source_stamp(xbmcvfs,source)
    if not dialog.yesno('Parent-only playback test',description+'\nStay in Cricky. This plays for around six seconds, stops the exact source, and saves no binding or permission. Continue?'):return
    guard()
    if choice==0:fingerprint_fixture(fixture)
    def current():
        if not same_parent():return False
        if selected is None:return True
        try:
            if c.read(root,c.SNAP)!=snapshot_raw:return False
            now=int(time.time())
            return 0<=now-snapshot['checked'][selected['key']]<=cat.TTL and 0<=now-snapshot['updated']<=cat.TTL
        except Exception:return False
    events=SimpleQueue()
    class Listener(xbmc.Player):
        def onAVStarted(self):events.put('start')
        def onPlayBackStopped(self):events.put('stopped')
        def onPlayBackEnded(self):events.put('ended')
        def onPlayBackError(self):events.put('error')
    player=Listener();monitor=xbmc.Monitor()
    def playlists():return xbmc.PlayList(xbmc.PLAYLIST_VIDEO).size()+xbmc.PlayList(xbmc.PLAYLIST_MUSIC).size()
    def launch():
        # No plugin URL, playlist, inherited playback resolver or fallback.
        li=gui.ListItem(label=label,path=source,offscreen=True)
        li.setInfo('video',{'title':label})
        player.play(source,li)
    report=run_session(source=source,guard=guard,current=current,context=same_parent,stamp=lambda:source_stamp(xbmcvfs,source),initial_stamp=initial_stamp,player=player,events=events,monitor=monitor,playlist_size=playlists,launch=launch)
    if same_parent() and not monitor.abortRequested():
        report['mode']='synthetic fixture (known SHA-256)' if choice==0 else 'parent-attested exact file'
        dialog.textviewer('PETFLIX source proof','\n'.join(k.replace('_',' ')+': '+str(v) for k,v in report.items())+'\n\nNo child permission or configuration changed. The actual content of a parent-attested file is not determined by its filename or TMDb metadata.')
