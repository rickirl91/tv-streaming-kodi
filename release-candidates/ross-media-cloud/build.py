"""Build from the exact published, accepted recovery ZIP. Never publish or deploy."""
from pathlib import Path
import hashlib,zipfile,ast,xml.etree.ElementTree as ET
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
BASE=ROOT/'plugin.video.tvstreaming.curated-0.5.41~rc1.zip'
SHA='7afe8dbc8a73016c8bbb9f9b41d6e85b24f6f3b9929a50183ecf22515f7c82b4'
PREFIX='plugin.video.tvstreaming.curated/'
OUTPUT=HERE/'build'/'plugin.video.tvstreaming.curated-0.5.51~rc1.zip'

def build(base=BASE,output=OUTPUT):
    if hashlib.sha256(base.read_bytes()).hexdigest()!=SHA:raise ValueError('Wrong recovery release')
    with zipfile.ZipFile(base) as z:
        if z.testzip() is not None:raise ValueError('Corrupt recovery release')
        entries={n:z.read(n) for n in z.namelist()}
    original=dict(entries)
    path=PREFIX+'default.py';s=entries[path].decode('utf-8')
    old=" mode=D.select('Ross parent setup',['Recover expired catalogue','Existing setup tools'])\n if mode<0:return\n"
    new=""" mode=D.select('Ross parent setup',['Recover expired catalogue','Existing setup tools','Compare cloud catalogue (read-only)','Supervised local media source proof','Import full cloud catalogue (parent review)','Prepare Ross TV episodes','Manage verified local media','Arm supervised streaming test','Enable / disable Ross movie and TV playback'])
 if mode<0:return
 if mode==8:
  import ross_catalogue_playback as playback
  playback.parent_manage(roots()[0],master,r,guard,D)
  return
 if mode==7:
  import ross_supervised_media as supervised
  supervised.parent_arm(roots()[0],master,r,guard,D)
  return
 if mode==6:
  import ross_local_media
  ross_local_media.parent_manage(r,master,guard,D,xbmcvfs)
  return
 if mode==5:
  import ross_episode_browser
  ross_episode_browser.parent_prepare(r,master,guard,D,cred.load,ask_key)
  return
 if mode==4:
  if st.low_memory(memory()):D.ok('Ross cloud import','Memory pressure. Restart Kodi before importing.');return
  import ross_media_adopt
  monitor=xbmc.Monitor()
  ross_media_adopt.parent_adopt(r,guard,D,xbmcgui,lambda:monitor.abortRequested() or st.low_memory(memory()))
  return
 if mode==3:
  if st.low_memory(memory()):D.ok('Ross source proof','Memory pressure. Restart Kodi before testing.');return
  import ross_media_source_proof
  ross_media_source_proof.parent_proof(r,master,guard,D,xbmcgui)
  return
 if mode==2:
  if st.low_memory(memory()):D.ok('Ross cloud shadow','Memory pressure. Restart Kodi before comparing.');return
  import ross_media_cloud
  ross_media_cloud.parent_probe(r,master,guard,D,xbmcgui)
  return
"""
    if s.count(old)!=1:raise ValueError('Unexpected recovery setup source')
    s=s.replace(old,new)
    note=" D.textviewer(item['title'],text+'\\n\\n'+('Supervised Play pilot available.' if pilot.match(config,item) else 'Playback is not enabled for this title.'))"
    assert s.count(note)==1
    s=s.replace(note," import ross_local_media as local\n available=pilot.match(config,item) or local.eligible_movie(local.display_rows(roots()[1]),item)\n import ross_catalogue_playback as playback\n D.textviewer(item['title'],text+'\\n\\n'+('Approved playback available.' if available or playback.enabled(roots()[1]) else 'Playback is not enabled for this title.'))")
    entries[path]=s.encode('utf-8')
    # Extend only Ross directory/wall selection for an opted-in, fresh episode cache.
    def patch(name,replacements):
        path=PREFIX+name;source=entries[path].decode('utf-8')
        for before,after in replacements:
            if source.count(before)!=1:raise ValueError('Unexpected recovery selection source: '+name)
            source=source.replace(before,after)
        entries[path]=source.encode('utf-8')
    patch('directory.py',[
        (" if query.startswith('?play='):\n  resolve_pilot(handle,query);return", """ if query.startswith('?catalogueplay='):
  try:
   import ross_catalogue_playback as playback
   root=ross_context();master=roots()[1]
   def guard():
    if ross_context()!=root or roots()[1]!=master:raise ValueError('Profile changed')
   playback.select(master,root,query,guard,xbmcgui.Window(10000))
   xbmcgui.Dialog().notification('PETFLIX','Starting playback…')
  except Exception as exc:
   reason=playback.failure_code(exc,'SELECTION_FAILED') if 'playback' in locals() else 'SELECTION_FAILED'
   xbmcgui.Dialog().ok('Playback unavailable','Ask Mum or Dad for help. ['+reason+']')
  xbmcplugin.endOfDirectory(handle,succeeded=True,cacheToDisc=False);return
 if query.startswith('?supervised='):
  try:
   import ross_supervised_media as supervised
   root=ross_context();master=roots()[1]
   def guard():
    if ross_context()!=root or roots()[1]!=master:raise ValueError('Profile changed')
   supervised.select(master,root,query,guard,xbmcgui.Window(10000))
   xbmcgui.Dialog().notification('PETFLIX','Starting supervised playback…')
  except Exception:xbmcgui.Dialog().ok('Playback unavailable','Ask Mum or Dad for help.')
  xbmcplugin.endOfDirectory(handle,succeeded=False,cacheToDisc=False);return
 if query.startswith('?local='):
  import ross_local_media as local
  success=False;li=xbmcgui.ListItem(offscreen=True)
  try:
   root=ross_context();master=roots()[1]
   def guard():
    if ross_context()!=root or roots()[1]!=master:raise ValueError('Profile changed')
   row=local.permitted(root,master,local.route(query),xbmcvfs,guard)
   if row:
    i=row['identity'];li=xbmcgui.ListItem(label=local.label(i),path=row['source'],offscreen=True)
    info={'title':i.get('episode_title',i['title']),'mediatype':'episode' if i['kind']=='tv' else 'movie','year':int(i['date'][:4])}
    if i['kind']=='tv':info.update(tvshowtitle=i['title'],season=i['season'],episode=i['episode'])
    li.setInfo('video',info);li.setProperty('IsPlayable','true');guard();success=True
  except Exception:pass
  if not success:xbmcgui.Dialog().ok('Playback unavailable',local.ERROR)
  xbmcplugin.setResolvedUrl(handle,success,li);return
 if query.startswith('?play='):
  resolve_pilot(handle,query);return"""),
        ("  root=ross_context()\n  if query.startswith('?youtube='):","""  root=ross_context()
  import ross_supervised_media as supervised
  import ross_catalogue_playback as playback
  daily=playback.enabled(roots()[1])
  armed=None if daily else supervised.available(roots()[1])
  if armed and query in ('','?'):
   li=xbmcgui.ListItem(label='Supervised playback test — '+armed['identity']['title'],offscreen=True)
   li.setProperty('IsPlayable','false');xbmcplugin.addDirectoryItem(handle,supervised.selection_url(armed),li,isFolder=False)
  if not daily and query in ('','?'):
   status=xbmcgui.Window(10000).getProperty(supervised.STATUS)
   if status in ('HELD','STARTING','WAITING_FOR_AVSTARTED','OBSERVED_METADATA_ONLY','OBSERVED_THEN_ENDED','STOPPED_BY_GUARD','ENDED_OR_NO_START','BUSY_OR_ALREADY_USED'):
    li=xbmcgui.ListItem(label='Supervised test: '+status,offscreen=True)
    li.setProperty('IsPlayable','false');xbmcplugin.addDirectoryItem(handle,c.URL+'?row=preview',li,isFolder=False)
  if query.startswith('?episodes='):
   import ross_episode_browser as episodes
   def guard():
    if ross_context()!=root:raise ValueError('Profile changed')
   try:
    import ross_local_media as local
    master=roots()[1]
    if daily:
     ok=playback.render_episodes(handle,query,root,master,guard,xbmcgui,xbmcplugin,local_rows=local.display_rows(master))
    else:ok=episodes.render(handle,query,root,guard,xbmcgui,xbmcplugin,local_rows=local.display_rows(master),local_url=local.url)
   except Exception:xbmcgui.Dialog().ok('Episodes unavailable','Ask Mum or Dad to refresh this show.')
   return
  if query.startswith('?youtube='):"""),
        ('  try:config,_=pilot.read(roots()[1])\n  except Exception:config=None',"""  try:config,_=pilot.read(roots()[1])
  except Exception:config=None
  import ross_episode_browser as episodes
  episode_cache=episodes.read(root)
  import ross_local_media as local
  local_rows=local.display_rows(roots()[1])"""),
        ("   xbmcplugin.addDirectoryItem(handle,pilot.play_url(item['key']) if playable else c.URL+'?row=preview',li,isFolder=not playable)","""   if armed and armed['kind']=='movie' and armed['identity']['key']==item['key']:
    li.addContextMenuItems([('Supervised playback test','RunPlugin('+supervised.selection_url(armed)+')')])
   bound=local.eligible_movie(local_rows,item)
   if bound:li.setProperty('IsPlayable','true')
   stream=daily and item['kind']=='movie' and not (playable or bound)
   if stream:li.addContextMenuItems([('Play approved title','RunPlugin('+playback.url((item['key'],None,None,None))+')')])
   target=pilot.play_url(item['key']) if playable else (local.url((item['key'],None,None,None)) if bound else (playback.url((item['key'],None,None,None)) if stream else (episodes.url(item['key']) if (daily and item['kind']=='tv') or episodes.matches(episode_cache,item) else c.URL+'?row=preview')))
   xbmcplugin.addDirectoryItem(handle,target,li,isFolder=not (playable or bound or stream))""")
    ])
    patch('wall.py',[
        ("""   if self.grid.getSelectedPosition()!=index:self.grid.selectItem(index)""","""   self.restore_focus(index)"""),
        (""" def advance(self,pos,direction):""",""" def restore_focus(self,index):
  # Kodi can report the old position while its GUI queue still contains a
  # panel mutation. Always queue selection after the mutation, even when
  # the immediate read happens to equal the desired index.
  self.grid.selectItem(index)
  xbmc.sleep(50)
  if self.grid.getSelectedPosition()!=index:
   self.grid.selectItem(index)
 def advance(self,pos,direction):"""),
        ("""   if keys!=[x['key'] for x in self.items]:self.load(0);return""","""   if keys!=[x['key'] for x in self.items]:
    # If policy/ordering changes, keep the selected title if still eligible.
    selected=self.grid.getSelectedPosition()
    selected_key=self.items[selected]['key'] if 0<=selected<len(self.items) else None
    index=next((i for i,x in enumerate(items) if x['key']==selected_key),None)
    if index is None:self.load(0)
    else:
     offset=max(0,index-b.PAGE//2)
     self.load(offset,index-offset);self.restore_focus(index-offset)
    return"""),
        ("   title_information(x['key'])", """   import ross_supervised_media as supervised
   import ross_catalogue_playback as playback
   daily=playback.enabled(roots()[1])
   armed=None if daily else supervised.available(roots()[1])
   if armed and armed['kind']=='movie' and armed['identity']['key']==x['key']:
    self.close();xbmc.executebuiltin('RunPlugin('+supervised.selection_url(armed)+')');return
   import ross_local_media as local
   if local.eligible_movie(local.display_rows(roots()[1]),current[x['key']]):
    self.close();xbmc.executebuiltin('PlayMedia('+local.url((x['key'],None,None,None))+')');return
   import ross_episode_browser as episodes
   if daily and current[x['key']]['kind']=='movie':
    self.close();xbmc.executebuiltin('RunPlugin('+playback.url((x['key'],None,None,None))+')');return
   if (daily and current[x['key']]['kind']=='tv') or episodes.matches(episodes.read(self.root),current[x['key']]):
    self.close();xbmc.executebuiltin('ActivateWindow(Videos,'+episodes.url(x['key'])+',return)');return
   title_information(x['key'])""")
    ])
    # Preserve the old local pilot and the existing lease watchdog. Extend
    # only the source predicate for explicitly parent-bound local files.
    patch('ross_watchdog.py',[
        ('''        return bool(config and config['source'] == source
                    and pilot.match(config, pilot.eligible(ross, config['key'])))''','''        if config and config['source'] == source and pilot.match(config, pilot.eligible(ross, config['key'])):
            return True
        import ross_local_media as local
        def guard():
            if (active() != 'ross' or roots()[1] != master or core.registry(master)[0] != registered
                    or Path(xbmcvfs.translatePath('special://profile/')).resolve() != ross
                    or Path(xbmcvfs.translatePath('special://database/')).resolve() != ross / 'Database'
                    or core.read(ross, stability.JOURNAL) is not None):
                raise ValueError('Profile changed')
        return local.playing_allowed(ross, master, source, xbmcvfs, guard)'''),
        ('''        new_start = player.consume_start()
        watchdog.tick(True, True, source, is_playlist=playlist, local_allowed=safe_local, new_start=new_start)''','''        new_start = player.consume_start()
        if active() != 'ross':
            watchdog.clear()
            return
        watchdog.tick(True, True, source, is_playlist=playlist, local_allowed=safe_local, new_start=new_start)'''),
        ('''        watchdog.clear()
        player.stop()''','''        watchdog.clear()
        if active() == 'ross':
            player.stop()'''),
        ('''    watchdog = PlaybackWatchdog(player.stop, request_async or (lambda _request, reply: reply(503, {})))''','''    def stop_ross():
        if active() == 'ross':
            player.stop()
    watchdog = PlaybackWatchdog(stop_ross, request_async or (lambda _request, reply: reply(503, {})))''')
    ])
    # One explicit compatibility session only. No opaque HTTP authorization
    # outside the one-use supervised controller; legacy watchdog remains.
    patch('ross_watchdog.py',[
        ('''        self.started = False

    def onAVStarted''','''        self.started = 0

    def onAVStarted'''),
        ('self.started = True','self.started += 1'),
        ('''            self.started = False
            return result''','''            self.started = 0
            return result'''),
        ('def active_status(player, watchdog):','def active_status(player, watchdog, supervised=None):'),
        ('''        new_start = player.consume_start()
        if active() != 'ross':''','''        new_start = player.consume_start()
        if supervised is not None:
            decision = supervised.observe(new_start,player.isPlayingVideo(),source,playlist)
            if decision is not None:
                safe_local = decision
        if active() != 'ross':'''),
        ('''    import youtube_dynamic
    stop = Event()''','''    import youtube_dynamic
    import ross_catalogue_playback
    import xbmcgui
    supervised = ross_catalogue_playback.Runtime(player,xbmcgui.Window(10000),active,roots,xbmc,xbmcvfs)
    stop = Event()'''),
        ('''    finally:
        stop.set()''','''    finally:
        try:supervised.clear()
        except Exception:pass
        stop.set()'''),
        ('''            active_status(player, watchdog)''','''            try:
                supervised.before()
            except Exception:
                supervised.clear()
            active_status(player, watchdog, supervised)''')
    ])
    path=PREFIX+'addon.xml';root=ET.fromstring(entries[path]);assert root.get('version')=='0.5.41~rc1';root.set('version','0.5.51~rc1');entries[path]=ET.tostring(root,encoding='utf-8',xml_declaration=True)
    for name in ('ross_media_cloud.py','ross_media_sync.py','ross_media_source_proof.py','ross_media_adopt.py','ross_episode_browser.py','ross_local_media.py','ross_supervised_media.py','ross_catalogue_playback.py'):
        entries[PREFIX+name]=(HERE/'overlay'/name).read_bytes()
    entries[PREFIX+'tmdbmovies_direct_contract.py']=(HERE/'proof'/'tmdbmovies_direct_contract.py').read_bytes()
    fixture=(HERE/'fixture'/'source-test.mp4').read_bytes()
    if hashlib.sha256(fixture).hexdigest()!='284ec90559702de734e8c72620350e1d0003bc44c5ae215f341188827570e736':raise ValueError('Wrong synthetic test fixture')
    entries[PREFIX+'resources/media/source-test.mp4']=fixture
    # Preserve all original safeguards and recovery; only the explicit UI route/menu and version change.
    assert {k for k in original if original[k]!=entries[k]}=={PREFIX+'default.py',PREFIX+'addon.xml',PREFIX+'directory.py',PREFIX+'wall.py',PREFIX+'ross_watchdog.py'}
    assert set(entries)-set(original)=={PREFIX+'ross_media_cloud.py',PREFIX+'ross_media_sync.py',PREFIX+'ross_media_source_proof.py',PREFIX+'ross_media_adopt.py',PREFIX+'ross_episode_browser.py',PREFIX+'ross_local_media.py',PREFIX+'ross_supervised_media.py',PREFIX+'ross_catalogue_playback.py',PREFIX+'tmdbmovies_direct_contract.py',PREFIX+'resources/media/source-test.mp4'}
    for name,value in entries.items():
        if name.endswith('.py'):ast.parse(value,filename=name)
        if name.endswith('.xml'):ET.fromstring(value)
    output.parent.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(output,'w',zipfile.ZIP_DEFLATED) as z:
        for n,v in sorted(entries.items()):
            info=zipfile.ZipInfo(n,date_time=(2026,12,19,0,0,0));info.compress_type=zipfile.ZIP_DEFLATED;z.writestr(info,v)
    with zipfile.ZipFile(output) as z:assert z.testzip() is None
    print(output.name,hashlib.sha256(output.read_bytes()).hexdigest())
    return output
if __name__=='__main__':build()
