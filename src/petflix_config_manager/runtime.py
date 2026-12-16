"""Supervised, redacted runtime capture. No settings or add-on states changed."""
import json, os, re, runpy, time, tempfile
from pathlib import Path
TITLE='PETFLIX Configuration Manager 0.1.3'
ADULTS=('Cricky','Ricky','Christine','Guest')
BOOL = (
    'filelists.showparentdiritems', 'filelists.ignorethewhensorting',
    'filelists.showextensions', 'videoplayer.usedisplayasclock',
    'audiooutput.passthrough', 'videoplayer.preferdefaultflag',
)
INT = ('videoplayer.adjustrefreshrate', 'videoscreen.resolution',
       'audiooutput.channels', 'subtitles.fontsize', 'subtitles.align')
TEXT = ('videoscreen.screenmode', 'subtitles.colorpick', 'locale.subtitlelanguage')
KEYS = BOOL + INT + TEXT
SAVED_FALLBACK = ('videoscreen.resolution', 'videoscreen.screenmode',
                  'audiooutput.channels', 'audiooutput.passthrough')
STATUSES = ('live', 'saved only', 'saved default marker', 'hidden or unavailable',
            'permission denied', 'RPC unavailable', 'unsupported value')
REPAIR = (
    'filelists.showparentdiritems', 'filelists.ignorethewhensorting',
    'filelists.showextensions', 'videoplayer.adjustrefreshrate',
    'videoplayer.preferdefaultflag', 'subtitles.fontsize',
    'subtitles.align', 'subtitles.colorpick',
)
ADDONS=('plugin.video.themoviedb.helper','skin.arctic.fuse.3','script.skinvariables','script.embuary.helper','script.trakt','plugin.video.youtube','service.tvstreaming.nextepisode','plugin.video.tvstreaming.recommendations','plugin.video.tvstreaming.curated')
VERSION=re.compile(r'^[0-9][0-9A-Za-z.+~_-]{0,39}$')
MAX_AGE=24*3600
class Hold(Exception):pass
def need(ok,msg):
    if not ok:raise Hold(msg)
def value(key, raw):
    if key in BOOL:
        return raw if type(raw) is bool else None
    if key in INT:
        limits = {'videoplayer.adjustrefreshrate': (0, 3), 'subtitles.fontsize': (12, 74),
                  'subtitles.align': (0, 4), 'audiooutput.channels': (1, 10)}
        low, high = limits.get(key, (-1, 100000))
        return raw if type(raw) is int and low <= raw <= high else None
    if not isinstance(raw, str):
        return None
    if key == 'videoscreen.screenmode':
        return raw if raw in ('DESKTOP', 'WINDOW') or re.fullmatch(r'\d{12,14}\.\d{5}[pi](?:std|sbs|tab)', raw) else None
    if key == 'subtitles.colorpick':
        return raw.upper() if re.fullmatch(r'[0-9A-Fa-f]{8}', raw) else None
    if key == 'locale.subtitlelanguage':
        return raw if re.fullmatch(r'[A-Za-z]{2,20}(?:[ _-][A-Za-z]{2,20}){0,3}', raw) else None
    return None


def saved_value(key, raw):
    if key in BOOL:
        return value(key, raw == 'true') if raw in ('true', 'false') else None
    if key in INT:
        return value(key, int(raw)) if re.fullmatch(r'-?[0-9]{1,6}', raw) else None
    return value(key, raw)


def setting_result(rpc, key, saved):
    result = rpc('Settings.GetSettingValue', {'setting': key})
    if 'value' in result:
        parsed = value(key, result['value'])
        return {'value': parsed, 'status': 'live' if parsed is not None else 'unsupported value'}
    error = result.get('_error')
    if error == -32099:
        status = 'permission denied'
    elif error == -32602:
        status = 'hidden or unavailable'
        if key in SAVED_FALLBACK and key in saved:
            raw, attrs = saved[key]
            parsed = saved_value(key, raw)
            if parsed is not None:
                status = 'saved default marker' if dict(attrs).get('default') == 'true' else 'saved only'
                return {'value': parsed, 'status': status}
    else:
        status = 'RPC unavailable'
    return {'value': None, 'status': status}

def version(v):return v if isinstance(v,str) and VERSION.fullmatch(v) else None
def addon_state(r):
    if not isinstance(r,dict) or type(r.get('enabled')) is not bool or not version(r.get('version')):return None
    return {'enabled':r['enabled'],'version':r['version']}
def capture(rpc, guard, name, now, saved):
    core = {}
    addons = {}
    for key in KEYS:
        guard()
        core[key] = setting_result(rpc, key, saved)
    for key in ADDONS:
        guard()
        addon = rpc('Addons.GetAddonDetails', {'addonid': key, 'properties': ['enabled', 'version']}).get('addon', {})
        addons[key] = addon_state(addon) if isinstance(addon, dict) and addon.get('addonid') == key else None
    guard()
    return {'schema': 2, 'profile': name, 'captured': now, 'core': core, 'addons': addons}


def validate(r, name, now):
    need(isinstance(r, dict) and set(r) == {'schema', 'profile', 'captured', 'core', 'addons'}, 'invalid snapshot')
    need(r['schema'] == 2 and r['profile'] == name and name in ADULTS, 'wrong snapshot profile or schema')
    need(type(r['captured']) is int and 0 <= now-r['captured'] <= MAX_AGE, 'snapshot expired or clock mismatch')
    need(isinstance(r['core'], dict) and set(r['core']) == set(KEYS), 'invalid core inventory')
    need(isinstance(r['addons'], dict) and set(r['addons']) == set(ADDONS), 'invalid add-on inventory')
    for key, row in r['core'].items():
        need(isinstance(row, dict) and set(row) == {'value', 'status'} and row['status'] in STATUSES, 'invalid setting row')
        status, raw = row['status'], row['value']
        if status in ('saved only', 'saved default marker'):
            need(key in SAVED_FALLBACK, 'invalid saved fallback')
        if status in ('live', 'saved only', 'saved default marker'):
            need(raw is not None and value(key, raw) == raw, 'invalid setting value')
        else:
            need(raw is None, 'unexpected setting value')
    for addon in r['addons'].values():
        need(addon is None or (isinstance(addon, dict) and set(addon) == {'enabled', 'version'} and addon_state(addon) == addon), 'invalid add-on value')
    return r

def write(path,r):
    path.parent.mkdir(parents=True,exist_ok=True)
    b=json.dumps(r,sort_keys=True,separators=(',',':')).encode('ascii');need(len(b)<16000,'snapshot too large')
    fd,tmp=tempfile.mkstemp(prefix='capture-',suffix='.tmp',dir=str(path.parent))
    try:
        with os.fdopen(fd,'wb') as f:f.write(b);f.flush();os.fsync(f.fileno())
        os.replace(tmp,path);need(path.read_bytes()==b,'snapshot readback failed')
    finally:
        if os.path.exists(tmp):os.unlink(tmp)
def fmt(v):return '?' if v is None else str(v).lower() if type(v) is bool else str(v)
def report(ref,tar):
    lines=[];diff=unknown=0
    for k in KEYS:
        x, y = ref['core'][k], tar['core'][k]
        if x['status'] != 'live' or y['status'] != 'live':
            unknown += 1
            lines.append('%s: %s (%s) / %s (%s)' % (k, fmt(x['value']), x['status'], fmt(y['value']), y['status']))
        elif x['value'] != y['value']:
            diff += 1
            lines.append(k+': '+fmt(x['value'])+' / '+fmt(y['value'])+' [review]')
    for k in ADDONS:
        x,y=ref['addons'][k],tar['addons'][k]
        def label(a):return '?' if a is None else ('enabled' if a['enabled'] else 'disabled')+' '+a['version']
        if x is None or y is None:unknown+=1;lines.append(k+': '+label(x)+' / '+label(y)+' [not returned]')
        elif x!=y:diff+=1;lines.append(k+': '+label(x)+' / '+label(y)+' [review]')
    return diff,unknown,lines

def main():
    import xbmc,xbmcgui,xbmcaddon,xbmcvfs
    d=xbmcgui.Dialog();opened=False
    try:
        active=xbmc.getInfoLabel('System.ProfileName');name='Cricky' if active in ('Cricky','Standard') else active
        need(name in ADULTS,'Adult/Guest supervised capture only; child settings remain audit only')
        a=xbmcaddon.Addon('script.tvstreaming.configaudit');need(a.getAddonInfo('version')=='0.1.1','Configuration Audit 0.1.1 required')
        a=runpy.run_path(str(Path(xbmcvfs.translatePath(a.getAddonInfo('path')))/'default.py'))
        read,registry,safe,canon=[a[k] for k in ('read','registry','safe','canonical')]
        master=Path(xbmcvfs.translatePath('special://masterprofile/'));reg=master/'profiles.xml';original=read(reg)
        # Registry verifies unique independent family paths. Resolve the real reference name, never guess a directory.
        ps=None
        for candidate in ('Cricky','Standard'):
            try:
                p=registry(master,original,candidate)
            except Exception:continue
            need(ps is None,'ambiguous reference');ps=p;reference=candidate
        need(ps is not None,'family registry unavailable')
        path=ps[reference if name=='Cricky' else name]
        def guard(unlock=True):
            need(xbmc.getInfoLabel('System.ProfileName')==active and canon(xbmcvfs.translatePath('special://profile/'))==canon(path),'profile changed or path mismatch')
            need(read(reg)==original,'profile registry changed')
            need(xbmc.getCondVisibility('System.HasLocks'),'master lock required')
            need(not xbmc.Player().isPlaying() and not xbmc.Monitor().abortRequested(),'stop playback first')
            if unlock:need(xbmc.getCondVisibility('System.IsMaster'),'native master authentication required')
        guard(False)
        if not xbmc.getCondVisibility('System.IsMaster'):
            if not d.yesno(TITLE,'Unlock with your existing Kodi master PIN for this read-only capture?'):return
            guard(False);opened=True;xbmc.executebuiltin('Mastermode',True)
        guard()
        def rpc(method,params):
            guard()
            try:
                r=json.loads(xbmc.executeJSONRPC(json.dumps({'jsonrpc':'2.0','id':1,'method':method,'params':params})));return r['result'] if isinstance(r.get('result'),dict) else {'_error':r.get('error',{}).get('code')}
            except Exception:return {}
        def file_for(p):return safe(p,p/'addon_data'/'script.tvstreaming.configmanager'/'runtime-v2.json')
        options=['Capture current profile runtime','Compare captured profiles','Exit'] if name=='Cricky' else ['Capture current profile runtime','Rebuild repaired power menu','Exit']
        while True:
            guard();i=d.select(TITLE,options)
            if i<0 or options[i]=='Exit':return
            if options[i]=='Rebuild repaired power menu':
                import power_route
                from datetime import datetime
                need(name in ('Ricky','Christine','Guest'),'Protected profile')
                need(xbmc.getSkinDir()=='skin.arctic.fuse.3' and xbmcaddon.Addon('skin.arctic.fuse.3').getAddonInfo('version')=='3.7.3','Reviewed AF3 required')
                need(xbmcaddon.Addon('script.skinvariables').getAddonInfo('version')=='2.3.20','Reviewed Skin Variables required')
                menu=safe(path,path/'addon_data/script.skinvariables/nodes/skin.arctic.fuse.3/skinvariables-shortcut-powermenu.json')
                need(power_route.inspect(read(menu,2097152))=='Direct selector','Saved direct selector required')
                if not d.yesno(TITLE,'Request shortcut regeneration in '+name+'?'):return
                guard()
                xbmc.executebuiltin('Skin.SetString(Shortcuts.RebuildDateTime,'+datetime.now().strftime('%Y-%m-%d_%H:%M:%S')+')')
                d.ok(TITLE,'Rebuild requested, not verified. Return Home and test Power > Switch user under supervision.')
                return
            if i==0:
                core=a['load_settings'](path,path/'guisettings.xml',True)
                r=capture(rpc,guard,name,int(time.time()),core[1]);validate(r,name,int(time.time()));guard();write(file_for(path),r)
                d.ok(TITLE,name+': runtime capture saved and verified. '+str(sum(v['status']=='live' for v in r['core'].values()))+'/'+str(len(KEYS))+' live core settings; '+str(sum(v is not None for v in r['addons'].values()))+'/'+str(len(ADDONS))+' add-on states. No settings changed.');
                if name!='Cricky':return
            else:
                rows={};missing=[]
                for n in ADULTS:
                    guard();p=ps[reference if n=='Cricky' else n]
                    try:rows[n]=validate(json.loads(read(file_for(p),16000)),n,int(time.time()))
                    except Exception:missing.append(n)
                if 'Cricky' not in rows:d.ok(TITLE,'Capture a fresh Cricky snapshot with this version first.');continue
                lines=['Live runtime snapshots — Cricky reference (left) / target (right).','Capture freshness: 24h maximum; snapshots are not simultaneous.','No setting, account or add-on enablement changes.','']
                details={}
                for n in ADULTS[1:]:
                    if n not in rows:lines.append(n+': missing or expired capture');continue
                    count,unknown,items=report(rows['Cricky'],rows[n]);lines.append('%s: %d differences / %d without complete live evidence'%(n,count,unknown));details[n]='\n'.join([n+' — Cricky / target']+items) if items else n+': all captured fields match'
                lines+=['','Ross and Ria: saved-settings audit only; runtime not verified.','Hardware and enabled-state differences are review-only.']
                d.textviewer(TITLE,'\n'.join(lines))
                if details:
                    names=list(details)
                    while True:
                        guard();j=d.select('Runtime details',names+['Back'])
                        if j<0 or j==len(names):break
                        d.textviewer(TITLE,details[names[j]])
    except Hold as e:d.ok(TITLE,'HOLD: '+str(e))
    except Exception:d.ok(TITLE,'HOLD: runtime capture unavailable; no settings changed. Sensitive details withheld.')
    finally:
        if opened:
            try:
                if xbmc.getCondVisibility('System.IsMaster'):xbmc.executebuiltin('Mastermode',True)
                if xbmc.getCondVisibility('System.IsMaster'):d.ok(TITLE,'HOLD: master mode still unlocked. Relock before switching.')
            except Exception:d.ok(TITLE,'HOLD: relock unverified. Restart Kodi before switching.')
