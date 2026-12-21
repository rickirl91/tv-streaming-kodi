"""Read-only Ross catalogue; no playable items, external actions or arbitrary URL routing."""
import sys
from urllib.parse import parse_qs,urlencode
import xbmc,xbmcgui,xbmcplugin
import core as c
import browsing as browse
import xbmcaddon,xbmcvfs
import playback_pilot as pilot
from pathlib import Path
import catalogue as cat
import synopses as syn
import parity as parity
import native_info as native
import safe_search as safe
from default import active,parent,ross_context,roots

GENRES={12:'Adventure',14:'Fantasy',16:'Animation',28:'Action',35:'Comedy',36:'History',37:'Western',99:'Documentary',10402:'Music',10751:'Family',10759:'Action & Adventure',10762:'Kids',10765:'Sci-Fi & Fantasy',878:'Science Fiction'}
ART_BASE='https://image.tmdb.org/t/p/'

def title_info(item,rich,descriptions=None,extra=None,native_type=False):
 info={'title':item['title'],'plot':'Supervised catalogue preview. Playback not enabled.','year':int(item['date'][:4])}
 if rich:
  genres=[GENRES[g] for g in item['genres'] if g in GENRES]
  info['plot']=syn.plot(descriptions or {},item)
  if genres:info['genre']=genres
  e=extra or {}
  if native_type:info['mediatype']='movie' if item['kind']=='movie' else 'tvshow'
  info['premiered']=item['date']
  certification=parity.certification(item)
  if certification:info['mpaa']=certification
  if e.get('plot'):info['plot']=e['plot']
  if e.get('tagline'):info['tagline']=e['tagline']
  if e.get('runtime'):info['duration']=e['runtime']*60
  if e.get('votes'):info.update(rating=e['score'],votes=str(e['votes']))
 return info

def title_art(item,allow_backdrop,extra=None):
 art={}
 if item['poster']:art['poster']=art['thumb']=ART_BASE+'w342'+item['poster']
 if allow_backdrop and item['backdrop']:art['fanart']=ART_BASE+'w780'+item['backdrop']
 if allow_backdrop and (extra or {}).get('logo'):art['clearlogo']=ART_BASE+'w500'+extra['logo']
 return art

def category_art(icon,items,rich):
 art={'poster':icon,'thumb':icon,'icon':icon}
 if rich:
  art.update(landscape=icon,override_landscape=icon)
  backdrop=next((x['backdrop'] for x in items[:browse.HOME_LIMIT] if x['backdrop']),'')
  if backdrop:art['fanart']=ART_BASE+'w780'+backdrop
 return art

def resolve_pilot(handle,query):
 success=False;li=xbmcgui.ListItem(offscreen=True)
 try:
  root=ross_context();master=roots()[1];key=pilot.route(query)
  def guard():
   if ross_context()!=root or roots()[1]!=master:raise ValueError('Profile changed')
  result=pilot.allowed_source(root,master,key,xbmcvfs.exists,guard)
  if result:
   source,item=result
   li=xbmcgui.ListItem(label=item['title'],path=source,offscreen=True)
   li.setInfo('video',{'title':item['title'],'mediatype':'movie','year':int(item['date'][:4])})
   li.setProperty('IsPlayable','true');guard();success=True
 except Exception:pass
 xbmcplugin.setResolvedUrl(handle,success,li)

def home_widget_route(query):
 # Only canonical read-only skin widget requests may refresh while video is
 # playing. All action, search, wall and episode routes retain the old guard.
 try:
  q=parse_qs(query.lstrip('?'),keep_blank_values=True,strict_parsing=True,max_num_fields=2)
  if set(q)!={'row','view'} or any(len(v)!=1 for v in q.values()):return False
  row,view=q['row'][0],q['view'][0]
  return (view=='hero' and row=='featured') or (view=='home' and row in set(cat.ROW_ORDER)|set(browse.WALL_ROWS))
 except (ValueError,TypeError):return False

def main(handle,query):
 if query=='?row=continuewatching&view=home':
  ok=False
  try:
   import ross_continue_watching as cw
   root=ross_context(allow_playing=True);master=roots()[1]
   def guard():
    if ross_context(allow_playing=True)!=root or roots()[1]!=master:raise ValueError('Profile changed')
   ok=cw.render(handle,root,guard,xbmc,xbmcgui,xbmcplugin)
  except Exception:pass
  xbmcplugin.endOfDirectory(handle,succeeded=ok,cacheToDisc=False);return
 if query.startswith(('?cwplay=','?cwdismiss=')):
  try:
   import ross_continue_watching as cw
   root=ross_context();master=roots()[1]
   def guard():
    if ross_context()!=root or roots()[1]!=master:raise ValueError('Profile changed')
   if query.startswith('?cwplay='):cw.play(root,master,query,guard,xbmcgui)
   else:
    cw.dismiss(root,query,guard,xbmcgui)
    xbmc.executebuiltin('Container.Refresh')
  except Exception:xbmcgui.Dialog().ok('Continue Watching unavailable','Ask Mum or Dad for help.')
  xbmcplugin.endOfDirectory(handle,succeeded=True,cacheToDisc=False);return
 if query.startswith('?catalogueplay='):
  completed=False
  try:
   import ross_catalogue_playback as playback
   import ross_identity_report as identity_report
   root=ross_context();master=roots()[1]
   def guard():
    if ross_context()!=root or roots()[1]!=master:raise ValueError('Profile changed')
   # This route queues a service-owned action, not a resolved media URL.
   # Complete a genuine Kodi handle before sending the asynchronous request.
   # RunPlugin has no directory handle; do not call endOfDirectory(-1).
   guard()
   if handle>=0:
    xbmcplugin.endOfDirectory(handle,succeeded=True,cacheToDisc=False);completed=True
   guard();window=xbmcgui.Window(10000);identity_report.entry(window,handle)
   playback.select(master,root,query,guard,window)
   xbmcgui.Dialog().notification('PETFLIX','Starting playback…')
  except Exception as exc:
   reason=playback.failure_code(exc,'SELECTION_FAILED') if 'playback' in locals() else 'SELECTION_FAILED'
   xbmcgui.Dialog().ok('Playback unavailable','Ask Mum or Dad for help. ['+reason+']')
   if handle>=0 and not completed:xbmcplugin.endOfDirectory(handle,succeeded=False,cacheToDisc=False)
  return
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
  resolve_pilot(handle,query);return
 ok=False;launch=None;wall=None;youtube_grid=None
 widget=home_widget_route(query)
 widget_items=[]
 def listing_context():
  return ross_context(allow_playing=True) if widget else ross_context()
 def add_item(target,item,is_folder):
  if widget:widget_items.append((target,item,is_folder))
  else:xbmcplugin.addDirectoryItem(handle,target,item,isFolder=is_folder)
 try:
  if active()=='cricky' and query in ('','?','?setup=1','?youtube-parent-test=1','?youtube-credentials=1','?youtube-reader=1','?youtube-layout=1','?youtube-dynamic-off=1','?youtube-parent-playback=1'):
   parent()
   if query in ('?setup=1','?youtube-parent-test=1','?youtube-credentials=1','?youtube-reader=1','?youtube-layout=1','?youtube-dynamic-off=1','?youtube-parent-playback=1'):
    command={'?setup=1':'','?youtube-parent-test=1':',youtube-parent-test','?youtube-credentials=1':',youtube-credentials','?youtube-reader=1':',youtube-reader','?youtube-layout=1':',youtube-layout','?youtube-dynamic-off=1':',youtube-dynamic-off','?youtube-parent-playback=1':',youtube-parent-playback'}[query]
    ok=True;launch=c.ID+command;return
   for label,route in [('Open parent setup','?setup=1'),('YouTube channel test (parent only)','?youtube-parent-test=1'),('Test approved YouTube playback in Cricky','?youtube-parent-playback=1'),('Configure Ross catalogue reader','?youtube-reader=1'),('Apply Ross Miami YouTube layout','?youtube-layout=1'),('Disable automatic Ross YouTube layout','?youtube-dynamic-off=1'),('Check YouTube credentials in Cricky','?youtube-credentials=1')]:
    li=xbmcgui.ListItem(label=label,offscreen=True);li.setProperty('IsPlayable','false');xbmcplugin.addDirectoryItem(handle,c.URL+route,li,isFolder=True)
   ok=True;return
  root=listing_context()
  if query=='?playerpromptreport=1':
   import ross_player_prompt_report as report
   if ross_context()!=root:raise ValueError('Profile changed')
   xbmcgui.Dialog().textviewer('PETFLIX player Next Episode settings',report.report(xbmcaddon.Addon(report.ADDON),xbmcvfs))
   ok=True;return
  if query=='?playbackidentity=1':
   import ross_identity_report as report
   if ross_context()!=root:raise ValueError('Profile changed')
   xbmcgui.Dialog().textviewer('PETFLIX playback identity',report.report(xbmcgui.Window(10000)))
   ok=True;return
  if query in ('','?'):
   li=xbmcgui.ListItem(label='Inspect last playback identity',offscreen=True)
   li.setProperty('IsPlayable','false');li.setProperty('SpecialSort','top')
   xbmcplugin.addDirectoryItem(handle,c.URL+'?playbackidentity=1',li,isFolder=True)
   li=xbmcgui.ListItem(label='Inspect player Next Episode settings',offscreen=True)
   li.setProperty('IsPlayable','false');li.setProperty('SpecialSort','top')
   xbmcplugin.addDirectoryItem(handle,c.URL+'?playerpromptreport=1',li,isFolder=True)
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
  if query.startswith('?youtube='):
   import youtube_miami
   youtube_grid=youtube_miami.grid_route(query)
   if youtube_grid is not None:ok=True;return
   ok=youtube_miami.list_view(handle,query,root,roots()[1],ross_context,xbmcgui,xbmcplugin);return
  # The repair route is empty and bypasses catalogue loading entirely. It is not playable.
  if query in ('?row=blankcache','?row=blankcache&view=home'):
   if c.home_stage(root)=='blank':ok=True
   return
  s=c.read_snapshot(root)
  if not s:raise ValueError('No catalogue')
  descriptions,_=syn.read(root)
  metadata=parity.display(root)
  try:config,_=pilot.read(roots()[1])
  except Exception:config=None
  import ross_episode_browser as episodes
  episode_cache=episodes.read(root)
  import ross_local_media as local
  local_rows=local.display_rows(roots()[1])
  q=parse_qs(query.lstrip('?'),keep_blank_values=True,strict_parsing=True,max_num_fields=4) if query else {}
  if set(q)-{'row','q','page','view','mode'} or any(len(v)!=1 for v in q.values()):raise ValueError('Invalid route')
  row=q.get('row',['featured'])[0];search=q.get('q',[''])[0]
  if row=='preview':
   if set(q)!={'row'}:raise ValueError('Invalid preview route')
   ok=True;return
  if row=='search':
   if set(q) not in ({'row','q'},{'row','q','page'}) or not safe.query(search):raise ValueError('Invalid search route')
  elif 'q' in q and search:raise ValueError('Search only allowed in approved catalogue')
  if 'mode' in q:
   if set(q)!={'mode','row'} or q['mode']!=['wall'] or row not in browse.WALL_ROWS or c.home_stage(root) not in ('split','miami','personal') or (row not in browse.SPLIT and c.home_stage(root)!='personal'):raise ValueError('Invalid wall route')
   wall=row;ok=True;return
  if row in set(browse.PROVIDER_ROWS)|set(browse.EXTRA) and c.home_stage(root)!='personal':raise ValueError('Stage 5 required')
  if row in browse.SPLIT and row not in cat.ROWS and c.home_stage(root) not in ('split','miami','personal'):raise ValueError('Stage 3 required')
  items=safe.results(s,search) if row=='search' else browse.visible(s,row,search,validated=True)
  if row=='search':
   xbmcplugin.setPluginCategory(handle,'Search Results')
   movies=sum(x['kind']=='movie' for x in items)
   xbmcplugin.setContent(handle,'movies' if movies>=len(items)-movies else 'tvshows')
  else:xbmcplugin.setContent(handle,'videos')
  rawpage=q.get('page',['1'])[0]
  if not rawpage.isdecimal() or len(rawpage)>3 or not 1<=int(rawpage)<=150:raise ValueError('Invalid page')
  page=int(rawpage);view=q.get('view',['browse'])[0]
  if view=='hero' and (c.home_stage(root) not in ('miami','personal') or set(q)!={'row','view'} or row!='featured' or page!=1 or search):raise ValueError('Invalid hero route')
  if view not in ('browse','home','hero') or (view=='home' and (page!=1 or row not in set(cat.ROW_ORDER)|set(browse.WALL_ROWS) or search)):raise ValueError('Invalid view')
  stage=c.home_stage(root);rich=stage in ('miami','personal')
  native_type=rich and native.active_test(root)
  split=view=='home' and (stage in ('split','miami','personal') and row in browse.SPLIT or stage=='personal' and row in browse.WALL_ROWS)
  size=8 if view=='hero' else ((browse.HOME_LIMIT if split else 20) if view=='home' else 50);start=(page-1)*size
  if view=='home' and row in browse.REMOVED_ROWS:ok=True;return
  full_items=items
  if stage=='personal' and view=='home':items=browse.preview(s,row)
  if view=='hero':items=[x for x in (browse.promoted(items) if stage=='personal' else items) if x['backdrop']]
  if split and full_items:
   li=xbmcgui.ListItem(label='See All',offscreen=True)
   li.setInfo('video',{'title':browse.label(row),'plot':''})
   li.setProperty('SpecialSort','top');li.setProperty('IsPlayable','false')
   icon=str(Path(xbmcaddon.Addon(c.ID).getAddonInfo('path'))/'resources'/'media'/'see_all.png')
   li.setArt(category_art(icon,items or full_items,rich))
   add_item(c.URL+'?'+urlencode({'mode':'wall','row':row}),li,False)
  for item in items[start:start+size]:
   if not widget and listing_context()!=root:raise ValueError('Profile changed')
   li=xbmcgui.ListItem(label=item['title'],offscreen=True)
   extra=parity.match(metadata,item) if rich else {}
   li.setInfo('video',title_info(item,rich,descriptions,extra,native_type));li.setProperty('IsPlayable','false')
   li.setArt(title_art(item,view!='home' or rich,extra))
   li.addContextMenuItems([('Approved title information','RunScript('+c.ID+',titleinfo,'+item['key']+')')])
   playable=pilot.match(config,item)
   if playable:li.setProperty('IsPlayable','true')
   if armed and armed['kind']=='movie' and armed['identity']['key']==item['key']:
    li.addContextMenuItems([('Supervised playback test','RunPlugin('+supervised.selection_url(armed)+')')])
   bound=local.eligible_movie(local_rows,item)
   if bound:li.setProperty('IsPlayable','true')
   stream=daily and item['kind']=='movie' and not (playable or bound)
   if stream:li.addContextMenuItems([('Play approved title','RunPlugin('+playback.url((item['key'],None,None,None))+')')])
   target=pilot.play_url(item['key']) if playable else (local.url((item['key'],None,None,None)) if bound else (playback.url((item['key'],None,None,None)) if stream else (episodes.url(item['key']) if (daily and item['kind']=='tv') or episodes.matches(episode_cache,item) else c.URL+'?row=preview')))
   add_item(target,li,not (playable or bound or stream))
  if view!='hero' and not split and start+size<len(items):
   li=xbmcgui.ListItem(label='See All' if view=='home' else 'More titles',offscreen=True);li.setProperty('IsPlayable','false');add_item(c.URL+'?'+urlencode({'row':row,'q':search,'page':1 if view=='home' else page+1}),li,True)
  if widget:
   # Batch publication avoids repeated native calls. Recheck the live context
   # before returning anything, rather than publishing a partial widget.
   if listing_context()!=root:raise ValueError('Profile changed')
   if widget_items and not xbmcplugin.addDirectoryItems(handle,widget_items,len(widget_items)):raise ValueError('Widget batch rejected')
  ok=True
 except Exception:pass
 finally:
  xbmcplugin.endOfDirectory(handle,succeeded=ok,cacheToDisc=False)
  if launch and active()=='cricky':xbmc.executebuiltin('RunScript('+launch+')')
  if youtube_grid and active()=='ross':xbmc.executebuiltin('RunScript(special://home/addons/'+c.ID+'/youtube_wall.py,'+','.join(youtube_grid)+')')
  if wall and active()=='ross':xbmc.executebuiltin('RunScript(special://home/addons/'+c.ID+'/wall.py,'+wall+')')
if __name__=='__main__':main(int(sys.argv[1]),sys.argv[2] if len(sys.argv)>2 else '')
