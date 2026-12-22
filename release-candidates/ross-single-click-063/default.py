import sys,time,gc
from pathlib import Path
from urllib.parse import urlencode
import xbmc,xbmcgui,xbmcaddon,xbmcvfs
import core as c
import catalogue as cat
import credentials as cred
import expansion as exp
import stability as st
import synopses as syn
import parity as parity
import native_info as native
import safe_search as safe
import security_audit as security
import playback_pilot as pilot
import skin_audit as audit
import skin_repair as repair
D=xbmcgui.Dialog()
def active():return xbmc.getInfoLabel('System.ProfileName').strip().casefold()
def roots():
 h=Path(xbmcvfs.translatePath('special://home/')).resolve();m=Path(xbmcvfs.translatePath('special://masterprofile/')).resolve()
 if m.parent!=h or not m.is_dir():raise ValueError('Home/master relation')
 return h,m

def ross_context(*,allow_playing=False):
 h,m=roots();reg,raw=c.registry(m);r=reg['ross']
 if active()!='ross' or Path(xbmcvfs.translatePath('special://profile/')).resolve()!=r or Path(xbmcvfs.translatePath('special://database/')).resolve()!=r/'Database' or (not allow_playing and xbmc.Player().isPlaying()):raise ValueError('Separate Ross profile required')
 if c.read(r,st.JOURNAL) is not None:raise ValueError('Interrupted catalogue update; parent review required')
 return r

def search(fallback=False):
 import search_keyboard,keyboard_native
 r=ross_context()
 if not fallback and keyboard_native.installed():
  k=xbmc.Keyboard('','Search movies and TV shows');k.doModal()
  entered=k.getText() if k.isConfirmed() else None
 else:entered=search_keyboard.enter(r,ross_context)
 if entered is None:return
 if ross_context()!=r:raise ValueError('Profile changed')
 q=safe.query(entered)
 if not q:return
 snapshot=c.read_snapshot(r)
 if not snapshot or not cat.visible(snapshot):D.ok('Safe Search','Approved catalogue unavailable. Ask a parent to review.');return
 if not safe.results(snapshot,q):D.ok('Safe Search','No matching approved titles.');return
 if ross_context()!=r:raise ValueError('Profile changed')
 xbmc.executebuiltin('ActivateWindow(Videos,'+safe.route(c.URL,q)+',return)')
 monitor=xbmc.Monitor()
 # Only select the native poster wall on the verified current search listing.
 for _ in range(40):
  if monitor.waitForAbort(0.1) or active()!='ross':return
  if xbmcgui.getCurrentWindowId()==10025 and safe.matches_route(c.URL,q,xbmc.getInfoLabel('Container.FolderPath')):
   if ross_context()!=r:return
   if xbmc.getSkinDir()=='skin.arctic.fuse.3' and xbmcaddon.Addon('skin.arctic.fuse.3').getAddonInfo('version')=='3.6.0':xbmc.executebuiltin('Container.SetViewMode(512)')
   return

def title_information(key):
 # Only a fresh, exact eligible catalogue identity may reach this action.
 r=ross_context()
 item=approved_title(r,key)
 if item is None:D.ok('Title unavailable','This title is not in the current approved catalogue.');return
 descriptions,_=syn.read(r);e=parity.match(parity.display(r),item)
 details=['Movie' if item['kind']=='movie' else 'TV Show',item['date']]
 cert=parity.certification(item)
 if cert:details.append(cert)
 if e.get('runtime'):details.append(str(e['runtime'])+' min')
 if e.get('votes'):details.append(str(e['score'])+' / 10')
 plot=e.get('plot') or syn.plot(descriptions,item)
 text=' | '.join(details)+'\n\n'+(''+e['tagline']+'\n\n' if e.get('tagline') else '')+(plot or 'No description available.')
 # Recheck after reading metadata and before displaying anything.
 if ross_context()!=r or approved_title(r,key)!=item:return
 try:config,_=pilot.read(roots()[1])
 except Exception:config=None
 import ross_local_media as local
 available=pilot.match(config,item) or local.eligible_movie(local.display_rows(roots()[1]),item)
 import ross_catalogue_playback as playback
 D.textviewer(item['title'],text+'\n\n'+('Approved playback available.' if available or playback.enabled(roots()[1]) else 'Playback is not enabled for this title.'))

def approved_title(root,key):
 if not cat.valid_key(key):return None
 snapshot=c.read_snapshot(root)
 return next((x for x in cat.visible(snapshot) if x['key']==key),None) if snapshot else None

def parent():
 h,m=roots();reg,raw=c.registry(m);r=reg['ross']
 def guard():
  if active()!='cricky' or xbmc.Player().isPlaying() or Path(xbmcvfs.translatePath('special://profile/')).resolve()!=m or c.registry(m)!=(reg,raw):raise ValueError('Idle Cricky and unchanged registry required')
 guard();return r,guard

def manage(s):
 # Deliberate single-title action and confirmation; no preselected approval lists.
 action=D.select('Parent catalogue management',['Approve unrated title','Revoke unrated approval','Blacklist title','Remove blacklist entry','Add favourite','Remove favourite','Reset all unrated approvals'])
 if action<0:return None
 field=('approved','approved','blocked','blocked','favourites','favourites','approved')[action]
 if action==6:
  return dict(s,approved=[]) if D.yesno('Reset approvals?','Remove ALL explicit unrated approvals?') else None
 items=s['items'];selected=set(s[field]);adding=action in (0,2,4)
 if action==0:items=[x for x in items if x['grade']=='unrated' and x['key'] not in s['blocked'] and x['key'] not in selected]
 elif action==4:items=[x for x in cat.visible(s) if x['key'] not in selected]
 elif adding:items=[x for x in items if x['key'] not in selected]
 else:items=[x for x in items if x['key'] in selected]
 # Also allow removal of retained preferences for titles absent from current catalogue.
 if not adding:
  present={x['key'] for x in items};items+= [{'key':k,'title':k,'ratings':[]} for k in sorted(selected-present)]
 q=D.input('Filter title (blank lists first 100)')
 items=[x for x in items if not q or q.casefold() in x['title'].casefold()][:100]
 if not items:D.ok('Parent catalogue','No matching titles');return None
 idx=D.select('Choose exact title',[x['title']+' ['+x['key']+'] '+(', '.join(x['ratings']) or 'Unrated / no current rating') for x in items])
 if idx<0:return None
 item=items[idx]
 if not D.yesno('Confirm '+('add' if adding else 'remove'),item['title']+' ['+item['key']+'] — '+field+'?'):return None
 if adding:selected.add(item['key'])
 else:selected.discard(item['key'])
 return cat.validate_snapshot(dict(s,**{field:sorted(selected)}))

def preview_apply(r,s,guard,show_only=False):
 guard()
 cat.validate_snapshot(s)
 if not show_only:
  changes=c.plan_ross(r,s);expected={rel:c.tx.digest(c.read(r,rel)) for rel in changes}
 lines=['Ross only; metadata preview, no playback.','Regions: '+', '.join(cat.REGIONS[x] for x in s['regions']),'Eligible: '+str(len(cat._visible_validated(s))), 'Explicit unrated approvals: '+str(len(s['approved'])),'Unrated awaiting review: '+str(sum(x['grade']=='unrated' and x['key'] not in s['approved'] for x in s['items'])),'Rated green/orange: '+str(sum(x['grade'] in ('base','review') for x in s['items'])),'Assessed in current sweep: '+str(len(s['checked'])),'Pending candidates: '+str(len(s['pending'])),'Next discovery page: '+str(s['page']),'Blacklist: '+str(len(s['blocked'])),'Favourites: '+str(len(s['favourites']))]
 lines += ['Approved unrated: '+x['title']+' ['+x['key']+']' for x in s['items'] if x['key'] in s['approved']]
 lines += [cat.ROWS[k]+': '+str(len(cat._visible_validated(s,k))) for k in cat.ROW_ORDER]
 D.textviewer('Ross catalogue preview','\n'.join(lines)+'\n\nRatings are title-level metadata, not episode safety verification. No other profiles or shared skin files edited. Native parental controls NOT verified. TMDb metadata; provider availability from JustWatch via TMDb.')
 if show_only:return
 if not D.yesno('Apply Ross preview?','Save verified metadata and stage Ross Home only? Keep supervised.'):return
 guard();cp=apply_checked(r,changes,guard,expected);D.ok('Ross catalogue stage PASS','Profile-local files verified. Private backup retained. Restart Kodi, enable AF3, Skin Variables and this curated add-on in Ross if necessary. Rebuild widgets. No playback enabled.')

def ask_key(master,guard,remember=True):
 guard();token=D.input('TMDb API key (v3) or read token',type=xbmcgui.INPUT_ALPHANUM,option=xbmcgui.ALPHANUM_HIDE_INPUT)
 if not token:return None
 cred.valid(token)
 if remember and D.yesno('Remember key locally?','Save in Cricky master profile on Xbox? Not encrypted. Other add-ons and full backups may access it. Never shared with children by this add-on or included in GitHub.'):cred.save(master,guard,token)
 return token

def manage_key(master,guard):
 guard()
 choice=D.select('Parent TMDb key',['Replace / save key','Remove saved key','Check saved key status'])
 if choice==0:
  token=ask_key(master,guard,False)
  if token and D.yesno('Save local key?','Store in master profile (not encrypted; add-ons and backups may access it)?'):
   cred.save(master,guard,token);D.ok('TMDb key','Saved locally')
 elif choice==1 and D.yesno('Remove saved key?','Delete local key file? Other backup copies are not removed.'):
  cred.remove(master,guard);D.ok('TMDb key','Local key removed')
 elif choice==2:
  D.ok('TMDb key','Saved locally (not encrypted)' if cred.load(master,guard) else 'No saved key')

def memory():
 try:return (st.number(xbmc.getInfoLabel('System.Memory(free.percent)'),True),st.number(xbmc.getInfoLabel('System.FreeMemory')))
 except Exception:return (None,None)

def apply_checked(r,changes,guard,expected):
 cp=c.apply_ross(r,changes,guard,expected,lambda cp:st.checkpoint_marker(r,guard,cp))
 if cp is not None:
  st.resolve(r,guard,expected_state='complete')
 return cp

def setup():
 r,guard=parent();_,master=roots()
 state,_=st.inspect(r)
 if state:
  if state=='mixed' and not D.yesno('Interrupted batch','Restore only the interrupted transaction to its previous saved state? Earlier batches are retained.'):return
  st.resolve(r,guard,restore_mixed=state=='mixed')
  st.record(r,guard,'recovered',c.read_snapshot(r),memory(),reason='interrupted')
  D.ok('Recovery verified','Completed or previously saved state verified. No earlier batches removed.')
 prev=c.read_snapshot(r)
 mode=D.select('Ross parent setup',['Recover expired catalogue','Existing setup tools','Compare cloud catalogue (read-only)','Supervised local media source proof','Import full cloud catalogue (parent review)','Prepare Ross TV episodes','Manage verified local media','Arm supervised streaming test','Enable / disable Ross movie and TV playback','Add Ross Continue Watching Home row','Inspect Ross Continue Watching status','Repair Ross single-click playback (AF3)'])
 if mode<0:return
 if mode==11:
  import ross_af3_click
  ross_af3_click.show(roots()[0],master,guard,D)
  return
 if mode==10:
  import ross_continue_watching as cw
  guard();data=cw.read(r);status=xbmcgui.Window(10000).getProperty(cw.STATUS)
  if not (status=='FEED_UNAVAILABLE' or __import__('re').fullmatch(r'READY:[0-9]{1,6}:[0-9]{1,3}',status)):status='NOT_OBSERVED'
  D.ok('Ross Continue Watching','Feed status: '+status+'\nCached eligible rows: '+str(len(data['rows']) if data else 0))
  return
 if mode==9:
  guard()
  if not D.yesno('Ross Continue Watching','Add the filtered Continue Watching row to Ross Home? Existing widgets remain unchanged.'):return
  changes=c.plan_continue_home(r);expected={rel:c.tx.digest(c.read(r,rel)) for rel in changes}
  if c.plan_continue_home(r)!=changes:raise ValueError('Ross Home changed; stopped')
  apply_checked(r,changes,guard,expected)
  D.ok('Ross Continue Watching','Saved as first Home row. Switch to Ross and rebuild active profile widgets if needed.')
  return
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
 if mode==0:
  if not D.yesno('Recover catalogue','Reassess saved title identities in bounded batches? Keep Cricky idle. No layout changes.'):return
  token=cred.load(master,guard) or ask_key(master,guard)
  if not token:return
  import catalogue_recovery
  monitor=xbmc.Monitor()
  p=xbmcgui.DialogProgress();p.create('Ross catalogue recovery','Reassessing saved titles')
  def cancel():
   return p.iscanceled() or monitor.abortRequested() or active()!='cricky' or xbmc.Player().isPlaying() or st.low_memory(memory())
  due_before=sum(1 for t in prev['checked'].values() if int(__import__('time').time())-t>=5*86400)
  already=len(prev['checked'])-due_before
  deferred=set()
  reason=''
  def progress(total,eligible):
   p.update(min(99,(already+total)*100//max(1,len(prev['checked']))),'Fresh assessments '+str(already+total)+' | Eligible '+str(eligible))
  try:
   count=0
   while not cancel():
    n=catalogue_recovery.recover(r,guard,lambda:cat.Client(token,cancel),apply_checked,cancel,lambda t,e:progress(count+t,e),batches=3,deferred=deferred)
    count+=n
    if n==0 or monitor.waitForAbort(20):break
  except Exception as exc:
   reason=type(exc).__name__
   for code in ('401','403','429'):
    if str(exc)=='TMDb request failed (HTTP '+code+'); previous catalogue retained':reason='TMDb HTTP '+code
   count=None
  finally:
   p.close();token=None
  if active()=='cricky' and not monitor.abortRequested():
   D.ok('Ross recovery','Stopped ('+reason+'); completed batches retained. Reopen parent setup to resume.' if count is None else 'Reassessed '+str(count)+' titles this session. Deferred: '+str(len(deferred))+'. Reopen parent setup if further assessments remain.')
  return
 choice=D.select('Ross setup 0.5.24',['Expand automatically / resume','Manage parental approvals / blacklist / favourites','Read-only catalogue report','Restore latest setup checkpoint (unchanged files only)','Start new sweep / choose regions','Manage TMDb key','Expand one batch','Expansion diagnostics','Recover Ross login (Estuary only)','Stage 1: blank AF3 Home','Stage 2: lightweight Home (4 rows)','Inspect Ross AF3 cache (read-only)','Stage 1B: neutralise stale Ross cache','Restore Ross AF3 cache backup','Stage 3: separate Movies and TV rows','Stage 4: Miami tabs and featured hero','Stage 5: Full Ross menu and Irish provider rows','Enrich all title synopses / resume','Enrich full display metadata / resume','Match Cricky accent colour','Native information line (supervised test / disable)','Read-only display metadata report','Read-only parental security audit','Apply full Ross menu layout / refined categories','Native Search keyboard (supervised test / restore)','Supervised movie playback pilot','Read-only playback integration inventory'])
 if choice==26:
  D.textviewer('Playback integration inventory',pilot.audit_players(master,r,roots()[0],guard));return
 if choice==25:
  pilot.manage(r,master,guard,D,xbmcvfs.exists,lambda:D.browseSingle(1,'Choose authorised movie file','files',pilot.MASK));return
 if choice==24:
  import keyboard_native
  mode=D.select('Ross native keyboard',['Enable Ross-only autocomplete suppression','Restore original keyboard'])
  if mode<0:return
  if not D.yesno('Native keyboard test','Change only the verified shared AF3 keyboard XML? Adults keep original autocomplete. Ross gets no autocomplete. No PIN changes. Restart required; supervised test only.'):return
  keyboard_native.change(guard,mode==0)
  D.ok('Ross native keyboard','Restart Kodi. If PIN prompts return, cancel and use Ross Widget Setup / Search using fallback keyboard. Restore original keyboard from this menu if required.');return
 if choice==23:
  if xbmc.getSkinDir()!='skin.arctic.fuse.3' or xbmcaddon.Addon('skin.arctic.fuse.3').getAddonInfo('version')!='3.6.0':raise ValueError('Cricky AF3 3.6.0 required')
  guard();changes=c.plan_search_tab(r);expected={rel:c.tx.digest(c.read(r,rel)) for rel in changes}
  if c.plan_search_tab(r)!=changes:raise ValueError('Ross navigation changed; stopped')
  apply_checked(r,changes,guard,expected)
  D.ok('Ross navigation','Full menu staged. Restart Kodi, log into Ross and rebuild active profile widgets using Ross Widget Setup. YouTube is a placeholder until parent approval is implemented. Native unrestricted search stays off.');return
 if choice==22:
  guard();D.textviewer('Ross parental security audit',security.report(master,r));return
 if choice==20:
  if xbmc.getSkinDir()!='skin.arctic.fuse.3' or xbmcaddon.Addon('skin.arctic.fuse.3').getAddonInfo('version')!='3.6.0':raise ValueError('Cricky AF3 3.6.0 required')
  mode=D.select('Ross native information line',['Enable supervised test','Disable native information test'])
  if mode<0:return
  if mode==0 and not D.yesno('Supervised test only','Native movie/TV types may reveal skin actions outside the curated add-on. Keep Ross supervised. No playback is enabled by our add-on. Turn off automatic TMDb Helper data in Ross for this test?'):return
  guard();changes=native.plan(r,mode==0);expected={rel:c.tx.digest(c.read(r,rel)) for rel in changes}
  if native.plan(r,mode==0)!=changes:raise ValueError('Ross settings changed; stopped')
  apply_checked(r,changes,guard,expected)
  D.ok('Ross native information','Test enabled; keep supervised and verify native actions.' if mode==0 else 'Test disabled. Automatic TMDb Helper data stays off. Restart Kodi.');return
 if choice==21:
  if not prev:raise ValueError('No verified catalogue')
  guard();D.textviewer('Ross display metadata',native.report(r,prev));return
 if choice==16:
  if not D.yesno('Ross Stage 5','Add My Favourites, separate TV and movie categories, all populated Irish provider rows, and a disabled-content YouTube placeholder? Playback stays disabled.'):return
  guard();changes=c.plan_home_stage(r,'personal');expected={rel:c.tx.digest(c.read(r,rel)) for rel in changes}
  if c.plan_home_stage(r,'personal')!=changes:raise ValueError('Ross Home changed; stopped')
  apply_checked(r,changes,guard,expected)
  D.ok('Ross Stage 5 staged','Restart Kodi and rebuild Ross widgets if required. Stage 4 removes the new rows. Use parent catalogue management to add favourites.');return
 if choice==19:
  if xbmc.getSkinDir()!='skin.arctic.fuse.3' or xbmcaddon.Addon('skin.arctic.fuse.3').getAddonInfo('version')!='3.6.0':raise ValueError('Cricky AF3 3.6.0 required')
  if c.home_stage(r) not in ('miami','personal'):raise ValueError('Complete Stage 4 first')
  if not D.yesno('Ross accent','Copy only Cricky focus colour to Ross? Restart Kodi afterward.'):return
  guard();changes=parity.appearance(master,r);expected={rel:c.tx.digest(c.read(r,rel)) for rel in changes}
  if parity.appearance(master,r)!=changes:raise ValueError('Appearance changed; stopped')
  apply_checked(r,changes,guard,expected);D.ok('Ross appearance','Accent staged. Restart Kodi. Other profiles and restrictions unchanged.');return
 if choice in (17,18):
  if not prev or prev['version']!=4 or not cat.visible(prev):D.ok('Ross synopses','No current eligible catalogue; refresh catalogue first.');return
  token=cred.load(master,guard)
  if not token:token=ask_key(master,guard)
  if not token:return
  if not D.yesno('Ross metadata','Enrich all missing '+('display metadata' if choice==18 else 'descriptions')+', saving every 100 requests with recovery breaks? Keep Cricky idle. Cancel pauses; resume skips cached titles. No policy changes.'):return
  p=xbmcgui.DialogProgress();p.create('Ross metadata','Preparing metadata')
  monitor=xbmc.Monitor();sample=[0,(None,None)];low=[False]
  def cancel():
   if p.iscanceled() or monitor.abortRequested() or active()!='cricky' or xbmc.Player().isPlaying():return True
   if time.monotonic()-sample[0]>=5:
    sample[:]=[time.monotonic(),memory()];low[0]=st.low_memory(sample[1])
   return low[0]
  def progress(n,total,saved):p.update(min(99,n*100//max(1,total)),str(n)+' / '+str(total)+' checked | '+str(saved)+' cached this run')
  def between():
   gc.collect()
   for remaining in range(syn.BREAK_SECONDS,0,-1):
    if cancel():return True
    p.update(99,'Batch saved | Recovery break '+str(remaining)+'s | Cancel to pause')
    if monitor.waitForAbort(1):return True
   return False
  try:
   if choice==18:count,left,reason=parity.update(r,prev,lambda stop:parity.Client(token,stop),guard,cancel,progress,between)
   else:count,left,reason=syn.update(r,prev,lambda stop:cat.Client(token,stop),guard,cancel,progress,between)
  finally:p.close();token=None
  if active()!='cricky' or monitor.abortRequested():return
  if choice==18:
   if low[0]:reason='Low memory; restart Kodi before resuming'
   D.ok('Ross display metadata',reason+' | '+str(count)+' cached this run | '+str(left)+' pending.');return
  data,_=syn.read(r);total,available,empty,left=syn.report(prev,data)
  if low[0]:reason='Low memory; restart Kodi before resuming'
  D.ok('Ross synopses',reason+' | '+str(available)+' / '+str(total)+' with descriptions | '+str(empty)+' no source text | '+str(left)+' pending.');return
 if choice==11:
  h,_=roots();D.textviewer('Ross AF3 diagnostic',audit.inspect(h,r,guard));return
 if choice==12:
  h,_=roots();plan=repair.prepare(h,r,guard)
  if not D.yesno('Ross cache repair','Neutralise '+str(plan[4])+' stale catalogue URL occurrences in Ross-only generated XML? Confirm the Inter font test was attempted and Ross is back on Estuary. Original XML is backed up; dispatcher and other profiles are not edited.'):return
  count=repair.apply(h,r,guard,plan)
  D.ok('Ross cache repair','Neutralised '+str(count)+' stale URL occurrences. Backup verified. Run read-only diagnostic, then restart Kodi and test blank AF3 once under supervision. Do not rebuild widgets yet.');return
 if choice==13:
  h,_=roots()
  if D.yesno('Restore Ross AF3 cache?','Restore the exact original generated XML only if the dispatcher and repaired file still match? Ross must remain on Estuary.'):
   changed=repair.restore(h,r,guard);D.ok('Ross cache restore','Original cache restored.' if changed else 'Original cache already present.')
  return
 if choice==15:
  if not D.yesno('Ross Stage 4','Has Stage 3 passed? Add profile-local Movies and TV tabs, literal Home label, and up to eight filtered featured posters. Keep supervised; no playback.'):return
  guard();changes=c.plan_home_stage(r,'miami');expected={rel:c.tx.digest(c.read(r,rel)) for rel in changes}
  if c.plan_home_stage(r,'miami')!=changes:raise ValueError('Ross Home changed; stopped')
  apply_checked(r,changes,guard,expected)
  D.ok('Ross Stage 4 staged','Restart Kodi and use Ross Widget Setup to rebuild active profile widgets. Stage 3 restores the bounded preview if required. No other profiles changed.');return
 if choice==14:
  if not D.yesno('Ross Stage 3','Has Stage 2 passed navigation and restart tests? Stage up to six separate movie and TV rows, at most 12 posters each. Keep supervised; no playback.'):return
  guard();changes=c.plan_home_stage(r,'split');expected={rel:c.tx.digest(c.read(r,rel)) for rel in changes}
  if c.plan_home_stage(r,'split')!=changes:raise ValueError('Ross Home changed; stopped')
  apply_checked(r,changes,guard,expected)
  D.ok('Ross Stage 3 staged','Restart Kodi, log into Ross and use Ross Widget Setup to rebuild active profile widgets. No other profiles changed.');return
 if choice in (9,10):
  stage='blank' if choice==9 else 'light'
  if not D.yesno('Ross Home: '+stage,'Remove generated catalogue widgets and hero; keep Estuary until manual AF3 activation?' if stage=='blank' else 'Have you verified stable AF3 login with no catalogue widgets? Add four bounded preview rows, no hero?'):return
  guard();changes=c.plan_home_stage(r,stage);expected={rel:c.tx.digest(c.read(r,rel)) for rel in changes}
  if c.plan_home_stage(r,stage)!=changes:raise ValueError('Ross Home changed; stopped')
  apply_checked(r,changes,guard,expected)
  D.ok('Ross Home staged','Restart Kodi and log into Ross. '+('Enable AF3 and Skin Variables if needed, select AF3, then rebuild Ross widgets only if stable. Keep supervised.' if stage=='blank' else 'Rebuild Ross widgets. Four rows, at most 20 posters per row. Keep supervised.'));return
 if choice==8:
  if not D.yesno('Recover Ross login?','Set inactive Ross to default Estuary skin only? Catalogue, API key and widgets are retained. Restart Kodi and test login under supervision.'):return
  guard();changes=c.plan_login_recovery(r);expected={rel:c.tx.digest(c.read(r,rel)) for rel in changes}
  # Recompute after the digest read to reject edits between planning and commit.
  if c.plan_login_recovery(r)!=changes:raise ValueError('Ross GUI settings changed; no recovery applied')
  apply_checked(r,changes,guard,expected)
  D.ok('Ross login recovery','Estuary selected for Ross only. Restart Kodi fully, then try Ross once. Do not activate AF3 or rebuild widgets yet. Keep supervised.');return
 if choice==5:manage_key(master,guard);return
 if choice==7:
  raw=c.read(r,st.DIAG);events=c.load(raw) if raw else []
  lines=['%s | %s | batch %s | page %s | assessed %s | retained %s | free %s%% / %s MB | %s' % (time.strftime('%H:%M:%S',time.localtime(e['time'])),e['event'],e['batch'],e['page'],e['assessed'],e['retained'],e['free_percent'] if e['free_percent'] is not None else '?',e['free_mb'] if e['free_mb'] is not None else '?',e['reason']) for e in events[-20:]]
  D.textviewer('Ross expansion diagnostics','\n'.join(lines) or 'No diagnostics recorded yet');return
 if choice in (0,4,6):
  if xbmc.getSkinDir()!='skin.arctic.fuse.3' or xbmcaddon.Addon('skin.arctic.fuse.3').getAddonInfo('version')!='3.6.0':raise ValueError('Cricky AF3 3.6.0 required')
  if c.read(r,c.POLICY) is not None:raise ValueError('Existing 0.5.0 policy; no overwrite')
  prior=prev['regions'] if prev and prev['version'] in (3,4) else cat.DEFAULT_REGIONS
  regions=cat.validate_regions(prior)
  if choice==4 or not prev or prev['version']!=4:
   codes=list(cat.REGIONS);chosen=D.multiselect('Choose catalogue regions',[cat.REGIONS[x] for x in codes],preselect=[i for i,x in enumerate(codes) if x in prior])
   if chosen is None:return
   regions=cat.validate_regions([codes[i] for i in chosen])
  if choice==4 and prev and not D.yesno('Start new sweep?','Replace catalogue with fresh checked batches? Retain blacklist and favourites; recheck all metadata.'):return
  if not D.yesno('Ross rating policy','Green and orange allowed; red and unknown codes blocked; unrated needs approval. Save each completed batch automatically? Up to 3 batches per session, 20-second recovery breaks. Metadata only. Keep Cricky idle; Cancel pauses after last saved batch.'):return
  token=cred.load(master,guard) or ask_key(master,guard)
  if not token:return
  p=xbmcgui.DialogProgress();p.create('Ross catalogue','Checking provider metadata and ratings')
  committed=[0];last=[prev];monitor=xbmc.Monitor()
  stopped=[''];sample=[0,(None,None)]
  def cancel():
   if p.iscanceled() or monitor.abortRequested() or active()!='cricky' or xbmc.Player().isPlaying():
    stopped[0]='cancel';return True
   if time.monotonic()-sample[0]>=5:
    sample[:]=[time.monotonic(),memory()]
    if st.low_memory(sample[1]):stopped[0]='low_memory'
   return stopped[0]=='low_memory'
  def before_batch(batch,old):
   gc.collect();sample[:]=[time.monotonic(),memory()]
   st.record(r,guard,'batch_start',old,sample[1],batch+1)
   if st.low_memory(sample[1]):stopped[0]='low_memory';return 'Memory headroom low; pause and restart Kodi before resuming'
  def between(batch,old):
   gc.collect()
   for remaining in range(st.BREAK_SECONDS,0,-1):
    if cancel():return 'Paused; completed batches retained'
    p.update(100,'Saved batch '+str(batch)+' | Recovery break '+str(remaining)+'s | Cancel to pause')
    if monitor.waitForAbort(1):stopped[0]='cancel';return 'Paused; completed batches retained'
   return None
  stats=[-1,0,0,0];last_update=[0]
  def progress(batch,n,old):
   if stats[0]!=batch:
    stats[:]=[batch,len(cat._visible_validated(old)) if old and old['version']==4 else 0,len(old['checked']) if old and old['version']==4 else 0,sum(x['grade']=='unrated' and x['key'] not in old['approved'] for x in old['items']) if old and old['version']==4 else 0]
   if time.monotonic()-last_update[0]<.5:return
   last_update[0]=time.monotonic()
   p.update(min(99,n*100//cat.MAX_CALLS),'Batch '+str(batch+1)+' | Requests '+str(n)+' | Saved eligible '+str(stats[1])+' | Assessed '+str(stats[2])+' | Unrated '+str(stats[3]))
  captured={};display_entries={};capture_failed=[False]
  def make_client(stop):
   captured.clear();display_entries.clear();client=parity.Client(token,stop)
   def accepted(item,details):
    e=syn.entry_from_details(item,details)
    if e is not None:captured[item['key']]=e
    extra=parity.entry(item,details)
    if extra is not None:display_entries[item['key']]=extra
   client.accepted=accepted
   return client
  def commit(old,new):
   guard()
   changes=c.plan_ross(r,new,expected_snapshot=old);expected={rel:c.tx.digest(c.read(r,rel)) for rel in changes}
   if c.read_snapshot(r)!=old:raise ValueError('Catalogue changed during expansion; stopped')
   apply_checked(r,changes,guard,expected);committed[0]+=1;last[0]=new
   st.record(r,guard,'batch_saved',new,memory(),committed[0])
   try:syn.capture(r,new,captured,guard)
   except Exception:capture_failed[0]=True
   try:parity.capture(r,new,display_entries,guard)
   except Exception:capture_failed[0]=True
   captured.clear();display_entries.clear()
  try:
   st.record(r,guard,'session_start',prev,memory(),reason='resume')
   result,count,reason=exp.run(prev,regions,make_client,commit,cancel,progress,reset=choice==4,continuous=choice!=6,before_batch=before_batch,between=between)
   if stopped[0]=='low_memory':reason='Memory headroom low; restart Kodi before resuming. Completed batches retained'
  except Exception as e:
   # Never print arbitrary exception text or request URLs that might contain credentials.
   import re
   msg=str(e) if isinstance(e,ValueError) else ''
   reason=msg if re.fullmatch(r'TMDb request failed \(HTTP [0-9]{3}\); previous catalogue retained',msg) or msg=='TMDb connection or response failed; previous catalogue retained' else 'Operation stopped; completed batches retained'
   xbmc.log('[Ross expansion] '+type(e).__name__,xbmc.LOGERROR)
   result=last[0];count=committed[0]
  finally:p.close();token=None
  if active()!='cricky' or monitor.abortRequested():return
  guard()
  st.record(r,guard,'session_stop',result,memory(),count,reason=stopped[0] or ('limit' if 'limit' in reason else 'error' if 'stopped' in reason or 'failed' in reason else 'single' if choice==6 else 'complete'))
  if c.read(r,st.JOURNAL) is not None:D.ok('Ross expansion HOLD','Interrupted write detected. Reopen parent setup to recover.');return
  D.ok('Ross expansion',reason+' | Completed batches: '+str(count)+(' | Synopsis cache needs review; run enrichment separately' if capture_failed[0] else ''))
  if result and result['version']==4:preview_apply(r,result,guard,show_only=True)
 elif choice==1:
  if prev is None or prev['version']!=4:raise ValueError('Expand catalogue first')
  s=manage(prev)
  if s is not None:preview_apply(r,s,guard)
 elif choice==2:
  if not prev or prev['version']!=4:D.ok('Ross catalogue','Expand catalogue first; old approvals not trusted');return
  data,_=syn.read(r);total,available,empty,missing=syn.report(prev,data)
  D.textviewer('Ross catalogue report','Descriptions: '+str(available)+' / '+str(total)+' | No source text: '+str(empty)+' | Pending: '+str(missing)+'\nEligible: '+str(len(cat._visible_validated(prev)))+'\nAssessed: '+str(len(prev['checked']))+'\nPending: '+str(len(prev['pending']))+'\nNext page: '+str(prev['page'])+'\nExplicit unrated approvals: '+str(len(prev['approved']))+'\n'+'\n'.join(x['title']+' ['+x['key']+']' for x in prev['items'] if x['key'] in prev['approved']))
 elif choice==3:
  folder=c.path(r,c.CHECKPOINT);files=sorted(folder.glob('*.json')) if folder.is_dir() else []
  if not files:raise ValueError('No checkpoint')
  cp=files[-1];raw=c.load(cp.read_bytes())
  if not isinstance(raw,dict) or raw.get('profile')!=str(r) or any(x.get('path') not in {c.SNAP,c.GUI,c.SKIN,c.STAGE,*map(c.node,c.KEYS)} for x in raw.get('entries',[])):raise ValueError('Unexpected checkpoint')
  if D.yesno('Restore Ross?','Restore only if all affected files still match the latest staged version?'):
   c.tx.restore(r,cp,guard);D.ok('Restore complete','Restart Kodi. Keep supervised.')

def main():
 if sys.argv[1:]==['youtube-credentials']:
  _,guard=parent()
  try:
   from youtube_credentials_repair import ADDON, show
   settings=xbmcaddon.Addon(ADDON)
   show(D,xbmcgui,settings,roots()[1],xbmcvfs.translatePath(settings.getAddonInfo('profile')),guard)
  except Exception:
   D.ok('YouTube credentials','The Cricky credential check is unavailable.')
  return
 if sys.argv[1:]==['youtube-dynamic-off']:
  r,guard=parent()
  import youtube_dynamic as yd
  if not D.yesno('Ross YouTube layout','Disable automatic refresh and restore the original four rows?'):return
  guard();c.tx.write(c.path(r,yd.ENABLED),None)
  guard();c.tx.write(c.path(r,yd.BUILD_ATTEMPT),None)
  changes=c.plan_youtube_layout(r);expected={rel:c.tx.digest(c.read(r,rel)) for rel in changes}
  if changes:apply_checked(r,changes,guard,expected)
  D.ok('Ross YouTube layout','Automatic refresh disabled. Restart Kodi and rebuild Ross widgets before downgrading.');return
 if sys.argv[1:]==['youtube-layout']:
  r,guard=parent()
  if not D.yesno('Ross YouTube layout','Enable one row per approved channel and automatic Ross-only refresh? Skin rebuilds may briefly interrupt idle browsing. Playback stays disabled.'):return
  import youtube_dynamic as yd
  import youtube_miami as ym
  master=roots()[1]
  def checked():
   guard();return r
  desired,_=yd.policy_snapshot(ym.request_for(master),r,checked)
  changes=c.plan_youtube_layout(r);changes[yd.NODE]=c.dump(desired)
  expected={rel:c.tx.digest(c.read(r,rel)) for rel in changes}
  apply_checked(r,changes,guard,expected)
  guard();c.tx.write(c.path(r,yd.BUILD_ATTEMPT),None)
  guard();c.tx.write(c.path(r,yd.ENABLED),b'{"enabled":true}\n')
  D.ok('Ross YouTube layout','Staged. Restart Kodi, log into Ross and leave Home idle for the automatic build. If rows do not appear use Rebuild active profile widgets once.');return
 if sys.argv[1:]==['youtube-reader']:
  _,guard=parent()
  import youtube_miami
  try:youtube_miami.configure(D,xbmcgui,roots()[1],guard)
  except youtube_miami.ReaderDiagnostic as error:
   xbmc.log('[Ross YouTube reader] '+str(error),xbmc.LOGWARNING)
   D.ok('YouTube catalogue',str(error))
  except Exception:
   xbmc.log('[Ross YouTube reader] Unknown configuration stage failure.',xbmc.LOGWARNING)
   D.ok('YouTube catalogue','Unknown configuration stage failure. No credential details logged.')
  return
 if len(sys.argv)==4 and sys.argv[1]=='youtube-favourite':
  import youtube_miami
  try:youtube_miami.toggle_favourite(D,ross_context(),roots()[1],*sys.argv[2:],ross_context)
  except Exception:D.ok('YouTube Favourites','The video could not be verified.')
  return
 if sys.argv[1:]==['youtube-parent-playback']:
  _,guard=parent()
  import youtube_parent_playback
  try:
   def ready():return (xbmc.getCondVisibility('System.AddonIsEnabled(plugin.video.youtube)') and not xbmc.Player().isPlaying() and xbmc.PlayList(xbmc.PLAYLIST_VIDEO).size()<=1 and xbmc.PlayList(xbmc.PLAYLIST_MUSIC).size()<=1)
   youtube_parent_playback.run(D,roots()[1],guard,lambda target:xbmc.executebuiltin('PlayMedia('+target+')'),ready)
  except Exception:D.ok('Supervised YouTube test','Catalogue or policy unavailable. No new playback launched by the test.')
  return
 if sys.argv[1:]==['youtube-parent-test']:
  _,guard=parent()
  import youtube_channel_pilot
  youtube_channel_pilot.show(D,xbmcgui,guard);return
 if sys.argv[1:]==['search']:search();return
 if len(sys.argv)==3 and sys.argv[1]=='titleinfo':title_information(sys.argv[2]);return
 if sys.argv[1:]==['youtube']:
  ross_context()
  import youtube_miami
  if youtube_miami.configured(roots()[1]):
   xbmc.executebuiltin('ActivateWindow(Videos,'+youtube_miami.url('home')+',return)')
  else:D.ok('YouTube','Parent-approved YouTube catalogue is unavailable. Playback is disabled.')
  return
 if sys.argv[1:]:return
 if active()=='ross':
  r=ross_context();c.read_snapshot(r)
  choice=D.select('Ross supervised preview',['Rebuild active profile widgets','Search approved catalogue','Search using fallback keyboard','Inspect last playback identity'])
  if choice==0:
   if xbmc.getSkinDir()!='skin.arctic.fuse.3' or xbmc.getInfoLabel('Skin.String(SkinVariables.SkinUser)') or not xbmc.getCondVisibility('System.AddonIsEnabled(script.skinvariables)'):raise ValueError('Enable AF3 and Skin Variables first')
   if ross_context()!=r:raise ValueError('Profile changed')
   xbmc.executebuiltin('RunScript(script.skinvariables,action=buildtemplate,force=true,background=false)')
  elif choice in (1,2):search(fallback=choice==2)
  elif choice==3:
   import ross_identity_report as report
   D.textviewer('PETFLIX playback identity',report.report(xbmcgui.Window(10000)))
  return
 setup()
if __name__=='__main__':
 try:main()
 except Exception as e:
  xbmc.log('[Ross setup] '+type(e).__name__,xbmc.LOGERROR);D.ok('Ross setup HOLD',str(e) if isinstance(e,ValueError) else 'Operation could not complete. Keep child supervised.')
