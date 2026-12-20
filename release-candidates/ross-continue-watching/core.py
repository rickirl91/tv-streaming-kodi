"""Ross-only installer, using the proven profile path and XML helpers."""
from legacy_core import *
import catalogue as cat
import browsing as browse
import time
SNAP='addon_data/'+ID+'/ross-catalogue.json'
CHECKPOINT='addon_data/'+ID+'/ross-backups'
STAGE='addon_data/'+ID+'/ross-home-stage.json'
LIGHT_ROWS=('adventure','comedy','movies','tv')
CW_ROW=row('Continue Watching',URL+'?row=continuewatching&view=home')

def home_stage(root):
 raw=read(root,STAGE)
 if raw is None:return None
 stage=load(raw)
 if stage not in ('blank','light','split','miami','personal'):raise ValueError('Invalid Ross Home stage')
 return stage

def home_rows(snapshot,stage):
 if stage=='blank':return []
 if stage in ('split','miami','personal'):
  keys=browse.HOME_KEYS if stage=='personal' else tuple(browse.SPLIT)
  return ([CW_ROW.copy()] if stage=='personal' else [])+[row(browse.label(k),URL+'?row='+k+'&view=home') for k in keys if browse.visible(snapshot,k,validated=True)]
 keys=LIGHT_ROWS if stage=='light' else cat.ROW_ORDER
 suffix='&view=home' if stage=='light' else ''
 return [row(cat.ROWS[k],URL+'?row='+k+suffix) for k in keys if cat._visible_validated(snapshot,k)]

HUBS=(('Movies','1101','film','movie'),('TV Shows','1102','tv','tv'))
def hub(label,window,icon,action=''):
 return dict(label=label,icon='special://skin/extras/icons/'+icon+'.png',path=action,target='',window=window,slot=window[-2:],disabled='')
SEARCH_TAB=hub('Search','1103','search','RunScript('+ID+',search)')
NEW_HUBS=[hub('TV Shows','1102','tv'),hub('Movies','1101','film'),hub('Streaming Providers','1103','shapes'),hub('YouTube','1104','shapes','RunScript('+ID+',youtube)'),hub('Search','1106','search','RunScript('+ID+',search)')]
OLD_PERSONAL_HUBS=[dict(x) for x in NEW_HUBS]
NEW_HUBS=[dict(x, path='') if x['window']=='1104' else dict(x) for x in NEW_HUBS]

def youtube_rows():
 return [dict(row(label,URL+'?youtube='+section+'&view=home'),widget_style='Landscape') for label,section in (('Continue Watching','continue'),('Your Channels','channels'),('Latest Videos','latest'),('Favourites','favourites'))]

def plan_youtube_layout(root):
 if home_stage(root)!='personal':raise ValueError('Ross Stage 5 required')
 changes={}
 for k,new in (('hubs',NEW_HUBS),('1104widgets',youtube_rows())):
  rel=node(k);raw=read(root,rel);existing=load(raw) if raw is not None else []
  check_hub_node(k,existing,'personal')
  if existing!=new:changes[rel]=dump(new)
 return changes

HUB_KEYS=('hubs','1101widgets','1102widgets','1103widgets','1104widgets','1106widgets')

def search_skin(raw,stage):
 windows=('1103','1104','1106') if stage=='personal' else ('1103',)
 updates={'homeswitcher.disablesearch':('true','bool')}
 if stage=='personal':updates['revertselectedtext']=('true','bool')
 for w in windows:
  for key,value in [('type','Custom'),('mode','Standard'),('spotlight.path',''),('spotlight.label',''),('spotlight.target','')]:updates['homeswitcher.'+w+'.'+key]=(value,'string')
 return settings(raw,updates)

def plan_search_tab(root):
 if home_stage(root) not in ('miami','personal'):raise ValueError('Complete Stage 4 first')
 return plan_home_stage(root,'personal')

def widget_rows(snapshot,keys):
 return [row(browse.label(k),URL+'?row='+k+'&view=home') for k in keys if browse.visible(snapshot,k,validated=True)]

def hub_layout(snapshot,stage):
 out={k:[] for k in HUB_KEYS}
 if stage in ('miami','personal'):
  if stage=='personal':out['hubs']=[dict(x) for x in NEW_HUBS]
  else:out['hubs']=[hub(label,w,icon) for label,w,icon,kind in HUBS]+[dict(SEARCH_TAB)]
  for label,w,icon,kind in HUBS:
   keys={**browse.SPLIT,**(browse.EXTRA if stage=='personal' else {})}
   # Put the broad, full-catalogue row first; remaining genre and new rows follow.
   order=(browse.TV_KEYS if kind=='tv' else browse.MOVIE_KEYS) if stage=='personal' else [k for k in keys if keys[k][2]==kind]
   out[w+'widgets']=widget_rows(snapshot,order)
  if stage=='personal':
   out['1103widgets']=widget_rows(snapshot,browse.ACTIVE_PROVIDERS)
   out['1104widgets']=youtube_rows()
 return out

def check_hub_node(k,existing,stage):
 if stage not in ('miami','personal'):
  if existing!=[]:raise ValueError('Unexpected Ross hub configuration: '+k)
  return
 if k=='hubs':
  expected=[hub(label,w,icon) for label,w,icon,kind in HUBS]
  options=[expected,expected+[SEARCH_TAB]]+([OLD_PERSONAL_HUBS,NEW_HUBS] if stage=='personal' else [])
  if existing not in options:raise ValueError('Unexpected Ross hubs')
  return
 if k=='1104widgets':
  if existing not in ([[],youtube_rows()] if stage=='personal' else [[]]):
   from youtube_dynamic import valid_rows
   if stage!='personal' or not valid_rows(existing):raise ValueError('Unexpected Ross YouTube rows')
  return
 if k=='1106widgets':keys=()
 elif k=='1103widgets':keys=tuple(browse.PROVIDER_ROWS) if stage=='personal' else ()
 else:
  kind='movie' if k=='1101widgets' else 'tv'
  # Accept previous generated provider rows for migration, but never arbitrary paths.
  allowed={**browse.SPLIT,**({**browse.EXTRA,**browse.PROVIDER_ROWS} if stage=='personal' else {})}
  keys=[x for x in allowed if allowed[x][2]==kind]
 rows=[row(browse.label(x),URL+'?row='+x+'&view=home') for x in keys]
 if not isinstance(existing,list) or any(x not in rows for x in existing) or any(x in existing[:i] for i,x in enumerate(existing)):raise ValueError('Unexpected Ross hub rows: '+k)

def hub_changes(root,snapshot,stage,prior_stage):
 new=hub_layout(snapshot,stage);changes={}
 for k in new:
  rel=node(k);raw=read(root,rel);existing=load(raw) if raw is not None else []
  check_hub_node(k,existing,prior_stage)
  if k=='1104widgets' and stage=='personal' and prior_stage=='personal':
   from youtube_dynamic import enabled,valid_rows
   if enabled(root) and valid_rows(existing):continue
  if existing!=new[k]:changes[rel]=dump(new[k])
 return changes

def allowed_home_rows():
 return [CW_ROW.copy()]+[row(cat.ROWS[k],URL+'?row='+k+suffix) for k in cat.ROW_ORDER for suffix in ('','&view=home')]+[row(browse.label(k),URL+'?row='+k+'&view=home') for k in browse.WALL_ROWS]

def check_home(root):
 raw=read(root,node('homewidgets'));existing=load(raw) if raw is not None else []
 if not isinstance(existing,list) or any(x not in allowed_home_rows() for x in existing):raise ValueError('Unexpected existing Ross Home rows')
 return existing
def plan_continue_home(root):
 if home_stage(root)!='personal':raise ValueError('Complete Ross full Home setup first')
 existing=check_home(root)
 if not existing:raise ValueError('Ross Home widgets not found')
 return {node('homewidgets'):dump([CW_ROW.copy()]+[r for r in existing if r!=CW_ROW])}

from legacy_core import read as _read
def read(root,rel):
 return _read(root,rel,limit=16_000_000 if rel==SNAP else 2_000_000)

def read_snapshot(root):
 raw=read(root,SNAP)
 return cat.validate_snapshot(load(raw)) if raw is not None else None

_UNSET=object()
def plan_ross(root,snapshot,expected_snapshot=_UNSET):
 cat.validate_snapshot(snapshot)
 if read(root,POLICY) is not None:raise ValueError('Previous child policy exists; no automatic replacement')
 prev=read_snapshot(root)
 if expected_snapshot is not _UNSET and prev!=expected_snapshot:raise ValueError('Catalogue changed during expansion; stopped')
 stage=home_stage(root)
 changes={SNAP:json.dumps(snapshot,ensure_ascii=False,separators=(',',':')).encode()}
 # The old supervised setup must not be overwritten. Later refreshes only edit our own generated rows.
 for k in KEYS:
  rel=node(k);raw=read(root,rel);existing=load(raw) if raw is not None else []
  if k=='homewidgets':
   if existing and (not prev or any(x not in allowed_home_rows() for x in existing)):raise ValueError('Unexpected existing Ross Home rows')
   changes[rel]=dump(home_rows(snapshot,stage))
  elif k=='homesubmenu':
   expected=[row('Search','RunScript('+ID+',search)','')]
   if existing and (not prev or existing!=expected):raise ValueError('Unexpected existing Ross submenu')
   changes[rel]=dump([] if stage=='blank' else expected)
  elif k in HUB_KEYS:
   check_hub_node(k,existing,stage)
   if k=='1104widgets' and stage=='personal':
    from youtube_dynamic import enabled,valid_rows
    if enabled(root) and valid_rows(existing):continue
   changes[rel]=dump(hub_layout(snapshot,stage)[k])
  elif existing!=[]:raise ValueError('Unexpected existing Ross hub or search layout')
  elif prev is None:changes[rel]=dump([])
 if stage in ('miami','personal'):changes[SKIN]=search_skin(read(root,SKIN),stage)
 if prev is None:
  changes[GUI]=settings(read(root,GUI),{'lookandfeel.skin':('skin.arctic.fuse.3',None)})
  changes[SKIN]=settings(read(root,SKIN),{k:(v,t) for k,v,t in [('homeswitcher.disablesearch','true','bool'),('homeswitcher.vertical','false','bool'),('homeswitcher.home.spotlight.path',URL+'?row=featured','string'),('homeswitcher.home.spotlight.label','Featured','string'),('homeswitcher.home.spotlight.target','videos','string'),('spotlight.enableslide','true','bool'),('tvstreaming.adultnavigation','false','bool'),('tvstreaming.adultcalendar','false','bool'),('skinvariables.skinuser','','string')]})
 return changes

def apply_ross(root,changes,guard,expected,on_checkpoint=None):
 if not set(changes)<={SNAP,GUI,SKIN,STAGE,*map(node,KEYS)} or set(expected)!=set(changes):raise ValueError('Unexpected destination')
 for rel in changes:path(root,rel)
 return tx.apply(root,changes,guard,expected,checkpoint_dir=CHECKPOINT,on_checkpoint=on_checkpoint)


def plan_login_recovery(root):
 """Change only the inactive Ross GUI skin; preserve all catalogue and widget data."""
 raw=read(root,GUI)
 if raw is None:raise ValueError('Ross GUI settings missing; no change made')
 return {GUI:settings(raw,{'lookandfeel.skin':('skin.estuary',None)})}


def plan_home_stage(root,stage):
 """Only our generated nodes and scoped skin settings. Never activate AF3 remotely."""
 if stage not in ('blank','light','split','miami','personal'):raise ValueError('Unknown Home stage')
 snapshot=read_snapshot(root)
 if not snapshot or snapshot['version']!=4:raise ValueError('Saved catalogue required')
 if stage=='light' and home_stage(root) not in ('blank','light','split','miami','personal'):raise ValueError('Complete blank-skin test first')
 if stage=='split' and home_stage(root) not in ('light','split','miami','personal'):raise ValueError('Complete Stage 2 first')
 if stage=='miami' and home_stage(root) not in ('split','miami','personal'):raise ValueError('Complete Stage 3 first')
 if stage=='personal' and home_stage(root) not in ('miami','personal'):raise ValueError('Complete Stage 4 first')
 check_home(root)
 raw=read(root,node('homesubmenu'));existing=load(raw) if raw is not None else []
 expected=[row('Search','RunScript('+ID+',search)','')]
 if existing not in ([],expected):raise ValueError('Unexpected Ross submenu')
 changes={STAGE:dump(stage),node('homewidgets'):dump(home_rows(snapshot,stage)),node('homesubmenu'):dump([] if stage=='blank' else expected),SKIN:settings(read(root,SKIN),{k:(v,t) for k,v,t in [('homeswitcher.disablesearch','true','bool'),('homeswitcher.vertical','false','bool'),('homeswitcher.home.spotlight.path','','string'),('homeswitcher.home.spotlight.label','','string'),('homeswitcher.home.spotlight.target','','string'),('spotlight.enableslide','false','bool'),('tvstreaming.adultnavigation','false','bool'),('tvstreaming.adultcalendar','false','bool'),('skinvariables.skinuser','','string')]})}
 prior=home_stage(root)
 if stage in ('miami','personal') or prior in ('miami','personal'):
  for k in KEYS:
   if k in ('homewidgets','homesubmenu') or k in HUB_KEYS:continue
   raw=read(root,node(k))
   if raw is not None and load(raw)!=[]:raise ValueError('Unexpected Ross node: '+k)
 changes.update(hub_changes(root,snapshot,stage,prior))
 if stage in ('miami','personal'):
  changes[SKIN]=settings(changes[SKIN],{k:(v,t) for k,v,t in [
   ('generic.style','miami','string'),('homeswitcher.home.name','Home','string'),('home.label','Home','string'),
   ('homeswitcher.home.mode','Standard','string'),('homeswitcher.enableicons','false','bool'),
   ('homeswitcher.1101.mode','Standard','string'),('homeswitcher.1102.mode','Standard','string'),
   ('homeswitcher.1101.type','Custom','string'),('homeswitcher.1102.type','Custom','string'),
   ('homeswitcher.home.spotlight.path',URL+'?row=featured&view=hero','string'),
   ('homeswitcher.home.spotlight.label','Featured','string'),('homeswitcher.home.spotlight.target','videos','string'),('spotlight.enableslide','true','bool')]})
 if stage in ('miami','personal'):changes[SKIN]=search_skin(changes[SKIN],stage)
 if stage=='personal':changes[GUI]=settings(read(root,GUI),{'filelists.showparentdiritems':('false',None)})
 if stage=='blank':changes.update(plan_login_recovery(root))
 return changes
