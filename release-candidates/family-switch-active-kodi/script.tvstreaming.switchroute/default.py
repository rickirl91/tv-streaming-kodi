import hashlib,json,os,tempfile,sys
from pathlib import Path
from xml.etree import ElementTree as ET
import xbmc,xbmcaddon,xbmcgui,xbmcvfs
TITLE='PETFLIX Switch Route 0.1.13'
ID='script.tvstreaming.switchroute'
SKIN='skin.arctic.fuse.3'
SELECTOR='script.tvstreaming.switchselector'
ADULTS=('Cricky','Ricky','Christine','Guest')
CHILDREN=('Ross','Ria')
OLD='RunScript(script.tvstreaming.switchselector)'
NEW='RunScript(script.tvstreaming.switchroute,power)'
def blob(data):return hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest()
def path(s):return Path(xbmcvfs.translatePath(s))
def norm(p):return os.path.normcase(os.path.realpath(str(p)))
def rpc(method,params=None):
    q={'jsonrpc':'2.0','id':1,'method':method}
    if params is not None:q['params']=params
    r=json.loads(xbmc.executeJSONRPC(json.dumps(q)))
    if 'error' in r or not isinstance(r.get('result'),dict):raise ValueError('Native inventory unavailable.')
    return r['result']

def context(require_selector=True):
    master=path('special://masterprofile/')
    if (rpc('Profiles.GetCurrentProfile').get('label')!='Cricky' or xbmc.getInfoLabel('System.ProfileName')!='Cricky' or norm(master)!=norm(path('special://profile/')) or xbmc.Player().isPlaying()):raise ValueError('Run in idle native Cricky only.')
    if not xbmc.getCondVisibility('System.HasLocks') or not xbmc.getCondVisibility('System.HasLoginScreen') or xbmc.getCondVisibility('System.IsMaster'):raise ValueError('Native login and locks required; master mode must be locked.')
    skin=xbmcaddon.Addon(SKIN)
    if xbmc.getSkinDir()!=SKIN or skin.getAddonInfo('version')!='3.7.3':raise ValueError('Requires active AF3 3.7.3.')
    from compat_versions import check
    check()
    root=path(skin.getAddonInfo('path'))
    if root.is_symlink() or norm(root)!=norm(path('special://home/addons/'+SKIN+'/')):raise ValueError('Unexpected skin path.')
    p=master/'addon_data'/'script.skinvariables'/'nodes'/SKIN/'skinvariables-shortcut-powermenu.json'
    cp=master/'addon_data'/ID/'checkpoint-v1'/'powermenu.json'
    for q in (p,cp):
        if any(x.is_symlink() for x in (q,*q.parents)) or not norm(q).startswith(norm(master)+os.sep):raise ValueError('Unexpected local file path.')
    if not p.is_file():raise ValueError('Saved Cricky Power menu unavailable. No changes made.')
    if require_selector:
        if xbmcaddon.Addon(SELECTOR).getAddonInfo('version') not in ('0.1.0','0.1.1','0.1.2','0.1.3','0.1.4','0.1.5','0.1.6','0.1.7','0.1.8','0.1.9','0.1.11'):raise ValueError('Requires Switch Selector 0.1.0 through 0.1.11.')
        rows=rpc('Profiles.GetProfiles',{'properties':['lockmode']}).get('profiles')
        if not isinstance(rows,list) or not all(isinstance(r,dict) and isinstance(r.get('label'),str) for r in rows):raise ValueError('Unverified family inventory.')
        names=[r['label'] for r in rows]; modes={r['label']:r.get('lockmode') for r in rows}
        if len(set(n.casefold() for n in names))!=len(names) or not set(names).issubset(set(ADULTS+CHILDREN+('Kids','diag'))) or not set(ADULTS+CHILDREN).issubset(names):raise ValueError('Unexpected family inventory.')
        if any(type(modes[n]) is not int or modes[n] not in (1,2,3) for n in ADULTS) or any(type(modes[n]) is not int or modes[n]!=0 for n in CHILDREN):raise ValueError('Unexpected native profile locks.')
    return p,cp

def read(p):
    if p.is_symlink() or not p.is_file() or p.stat().st_size>2*1024*1024:raise ValueError('Unexpected menu or checkpoint file.')
    return p.read_bytes()

def atomic(p,b):
    if p.is_symlink() or p.parent.is_symlink():raise ValueError('Unexpected write path.')
    p.parent.mkdir(parents=True,exist_ok=True)
    fd,t=tempfile.mkstemp(prefix='.switchpower-',dir=str(p.parent))
    try:
        with os.fdopen(fd,'wb') as f:f.write(b);f.flush();os.fsync(f.fileno())
        if read(Path(t))!=b:raise OSError('Temporary verification failed.')
        os.replace(t,p)
        if read(p)!=b:raise OSError('Write verification failed.')
    finally:
        if os.path.exists(t):os.unlink(t)

def patch(old):
    rows=json.loads(old)
    if not isinstance(rows,list) or len(rows)>100 or not all(isinstance(r,dict) for r in rows):raise ValueError('Unexpected saved Power menu format.')
    if any(r.get('path')==NEW for r in rows):raise ValueError('Route shortcut already present in original layout.')
    matches=[r for r in rows if r.get('path')==OLD and r.get('target','')=='' and str(r.get('disabled','')).lower() not in ('true','1')]
    if len(matches)!=1:raise ValueError('Expected exactly one enabled Switch User shortcut. No changes made.')
    if str(matches[0].get('label','')).strip().casefold() not in ('$localize[31359]','switch user'):
        raise ValueError('Switch User label differs from reviewed layout. No changes made.')
    matches[0]['path']=NEW
    return (json.dumps(rows,ensure_ascii=False,indent=2)+'\n').encode('utf-8')


def plan(restore=False):
    from compat_versions import check
    check(generator=True)
    p,cp=context(not restore); live=read(p)
    if cp.exists():old=read(cp)
    else:
        if restore:raise ValueError('No rollback checkpoint exists.')
        old=live
    new=patch(old)
    if live not in (old,new):raise ValueError('Power menu changed since checkpoint. Preserve current edits.')
    return p,cp,live,old,new


def change(restore=False):
    p,cp,live,old,new=plan(restore); desired=old if restore else new
    if live==desired:return False
    if not cp.exists():atomic(cp,old)
    if read(cp)!=old or plan(restore)!=(p,cp,live,old,new):raise ValueError('Context changed; cancelled.')
    try:atomic(p,desired)
    except Exception:
        try:
            now=read(p)
            if now==desired:atomic(p,live)
            elif now!=live:raise OSError('Unexpected live file.')
        except Exception:raise OSError('Rollback not verified. Checkpoint retained.')
        raise
    return True


def flag_rebuild():
    # AF3 v3.7.3 Action_Shortcuts_Rebuild; Home's normal onload runs the generator.
    from compat_versions import check
    check(generator=True)
    from datetime import datetime
    xbmc.executebuiltin('Skin.SetString(Shortcuts.RebuildDateTime,'+datetime.now().strftime('%Y-%m-%d_%H:%M:%S')+')')


# Fixed local status only; no raw paths, credentials, labels or logs.
STATUS='PetersPlus.SwitchRoute.Status'
DIALOGS=(1170,1181)
def receipt(value):
    xbmcgui.Window(10000).setProperty(STATUS,value)

def runtime_origin():
    name=rpc('Profiles.GetCurrentProfile').get('label')
    if name not in ADULTS+CHILDREN or xbmc.getInfoLabel('System.ProfileName') != name or xbmc.Player().isPlaying():
        raise ValueError('Idle named family profile required.')
    if not xbmc.getCondVisibility('System.HasLocks') or not xbmc.getCondVisibility('System.HasLoginScreen') or xbmc.getCondVisibility('System.IsMaster'):
        raise ValueError('Native login locks required.')
    if xbmc.getSkinDir()!=SKIN or xbmcaddon.Addon(SKIN).getAddonInfo('version')!='3.7.3':
        raise ValueError('Reviewed native skin required.')
    from compat_versions import check
    check()
    if name=='Cricky':
        context()  # preserve accepted Cricky route guard
    elif xbmcaddon.Addon(SELECTOR).getAddonInfo('version')!='0.1.11':
        raise ValueError('Family selector not installed.')
    return name

def launch():
    try:
        receipt('Reached launcher')
        origin=runtime_origin()
        receipt('Native state verified')
        mon=xbmc.Monitor()
        closed=[]
        for _ in range(20):
            active=xbmcgui.getCurrentWindowDialogId()
            if active not in DIALOGS:
                break
            if active not in closed:
                xbmc.executebuiltin('Dialog.Close('+str(active)+',true)')
                closed.append(active)
            if mon.waitForAbort(0.1):
                receipt('Aborted; no selector requested');return
        else:
            receipt('Menu still open; no selector requested');return
        # Never close unrelated dialogs or launch over a prompt.
        if active not in (0,-1,9999,10000):
            receipt('Unrelated dialog active; no selector requested');return
        if runtime_origin()!=origin:
            receipt('Profile changed; no selector requested');return
        if mon.abortRequested():
            receipt('Aborted; no selector requested');return
        receipt('Selector requested; closed '+(','.join(map(str,closed)) or 'no menu'))
        xbmc.executebuiltin('RunScript('+SELECTOR+')')
    except Exception:
        receipt('Route guard or launch failed; no further action')

NATIVE_NAME='Custom_1196_PetersSwitch.xml'
NATIVE_016_SHA='d307db6a185a6b4ff8948d1d1f3e444c0a41b4144dd9942a88624aa176ab1c97'
NATIVE_SHA='5e4917f85910ca1152082820854a1ef477c623563924c363472234fb3832ee5c'
NATIVE_015_SHA='edd9313af67ed43577800a30f75b4ce9d98be94d0d13748b8ef596b83d85140d'
NATIVE_OLD_SHA='8925133659be442c648867a81fcfb12123ac2f2aa096e61000ab166b7638b9c1'
NATIVE_014_SHA='d43e8acb2383ddc005740025f28e41292c388d15ca6b6638f62db1e9c5a8ac6b'
NATIVE_013_SHA='a6281fdcce46b2b97854a578848e426de5b3d92fbf894f266d981523b3c66648'

def native_plan():
    context()
    if xbmcaddon.Addon(SELECTOR).getAddonInfo('version')!='0.1.11':
        raise ValueError('Install Switch Selector 0.1.11 first.')
    root=path(xbmcaddon.Addon(SKIN).getAddonInfo('path'))/'1080i'
    src=path(xbmcaddon.Addon(SELECTOR).getAddonInfo('path'))/'resources'/NATIVE_NAME
    dst=root/NATIVE_NAME
    if norm(root)!=norm(path('special://home/addons/'+SKIN+'/1080i/')) or norm(src)!=norm(path('special://home/addons/'+SELECTOR+'/resources/'+NATIVE_NAME)):
        raise ValueError('Unexpected native trial path.')
    for p in (src,dst):
        if any(x.is_symlink() for x in (p,*p.parents)):
            raise ValueError('Unexpected native trial path.')
    data=read(src)
    if hashlib.sha256(data).hexdigest()!=NATIVE_SHA:
        raise ValueError('Native trial source fingerprint mismatch.')
    live=read(dst) if dst.exists() else None
    if live is None or hashlib.sha256(live).hexdigest() not in (NATIVE_SHA,NATIVE_016_SHA):
        raise ValueError('Unreviewed native window file. Preserve current edits.')
    for p in root.iterdir():
        if p==dst or not p.name.lower().startswith('custom') or p.suffix.lower()!='.xml':continue
        if p.is_symlink():raise ValueError('Unexpected custom window path.')
        if '1196' in p.name or ET.fromstring(read(p)).get('id')=='1196':
            raise ValueError('Native trial window ID already in use.')
    return dst,data,live

def native_change(restore=False):
    dst,data,live=native_plan()
    if native_plan()!=(dst,data,live):raise ValueError('Native trial context changed.')
    if restore:
        old=path(xbmcaddon.Addon(SELECTOR).getAddonInfo('path'))/'resources'/'rollback-0.1.6.xml'
        if hashlib.sha256(read(old)).hexdigest()!=NATIVE_016_SHA:
            raise ValueError('Rollback fingerprint mismatch.')
        if live != data and (live is None or hashlib.sha256(live).hexdigest()!=NATIVE_016_SHA):
            raise ValueError('Unexpected installed window; no rollback attempted.')
        if live==data:
            try:atomic(dst,read(old))
            except Exception:
                if dst.is_file() and read(dst)==read(old):atomic(dst,live)
                raise
        return
    if live==data:return
    if live is not None:
        # Only an exact reviewed 0.1.2 or 0.1.3 trial can be replaced; all other custom windows are untouched.
        if read(dst)!=live:raise ValueError('Native trial changed.')
        try:atomic(dst,data)
        except Exception:
            if dst.is_file() and read(dst)==data:atomic(dst,live)
            raise
        return
    created=False
    try:
        with dst.open('xb') as f:
            created=True;f.write(data);f.flush();os.fsync(f.fileno())
        if read(dst)!=data:raise OSError('Native trial verification failed.')
    except Exception:
        if created and not dst.is_symlink():dst.unlink()
        raise


def child_operation(dialog,restore=False,remove_favourites=False):
    import child_repair
    from compat_versions import check
    from compat_preview import parent_guard,native_modes
    check(generator=True);context()
    master=parent_guard();modes=native_modes()
    raw=child_repair.child_gate.read_registry(master)
    selected=dialog.select('Child Power menu',list(CHILDREN))
    if selected not in (0,1):return
    child=CHILDREN[selected]
    default_file=path('special://home/addons/'+SKIN+'/shortcuts/skinvariables-shortcut-powermenu.json')
    def guard():
        check(generator=True);context()
        if not restore:child_repair.child_menu.verify_templates(path('special://home/addons/'+SKIN+'/'))
        if parent_guard()!=master or native_modes()!=modes or child_repair.child_gate.read_registry(master)!=raw:
            raise ValueError('Native parent/profile state changed.')
    guard()
    if restore:
        if dialog.yesno(TITLE,'Restore the exact saved menu and rebuild setting for '+child+'?'):
            child_repair.restore(master,child,modes,atomic,guard)
            dialog.ok(TITLE,'Child menu rollback verified. No native locks changed.')
        return
    plan=child_repair.make_plan(master,child,modes,default_file,remove_favourites=remove_favourites)
    if plan is None:
        dialog.ok(TITLE,'Saved child menu already verified. Generated menu acceptance still required.')
        return
    if remove_favourites:
        message='Remove ONLY '+child+' existing Favourites shortcut, and update the existing Switch User shortcut to the guarded route? Other entries, labels, order and native locks are unchanged. Original menu and skin settings are backed up.'
    else:
        message='Update only '+child+' existing Switch User shortcut to the guarded route? All other shortcut entries, labels, order and native locks stay unchanged. Original menu and skin settings are backed up.'
    if plan['review']:message+=' Native security still requires parent review; selector entry remains disabled.'
    if dialog.yesno(TITLE,message):
        child_repair.apply(master,child,modes,default_file,atomic,guard,expected=plan,remove_favourites=remove_favourites)
        dialog.ok(TITLE,'Child menu and rebuild marker verified. Do not rely on the saved route until supervised Xbox acceptance. Native locks unchanged.')

def main():
    if len(sys.argv)>1:
        if sys.argv[1:]==['power']:
            launch()
        return
    d=xbmcgui.Dialog()
    try:
        # A failed mutation preflight must not prevent a read-only parent report.
        import compat_preview
        if (rpc('Profiles.GetCurrentProfile').get('label')=='Ross'
            and xbmc.getInfoLabel('System.ProfileName')=='Ross'):
            import active_child
            active_child.run(d)
            return
        compat_preview.parent_guard()
        try:
            context(False)
        except Exception:
            compat_preview.show(d)
            return
        c=d.select(TITLE,['Preview Cricky route (read only)','Apply Cricky route launcher','Read last route result','Restore direct selector shortcut','Install / upgrade native selector trial','Restore native 0.1.6 selector window','Prepare clean avatar preview','Apply reviewed clean avatars','Restore original avatar references','Preview child profile locks and Switch User routes','Compatibility and native security report','Repair existing child Switch User shortcut only','Restore child Power menu checkpoint','Remove only Favourites and repair Switch User'])
        if c==0:
            p,cp,live,old,new=plan();d.ok(TITLE,'Verified Cricky shortcut and native locks. '+('Already routed.' if live==new else 'Ready to route.')+' No writes.')
        elif c==1 and d.yesno(TITLE,'Replace only the existing Cricky selector shortcut with a guarded route launcher? Restart Kodi after applying.'):
            change();flag_rebuild();d.ok(TITLE,'Saved shortcut verified. Fully quit and reopen Kodi. Test Power > Switch User, then read the route result before restarting again.')
        elif c==2:
            d.ok(TITLE,xbmcgui.Window(10000).getProperty(STATUS) or 'No launcher invocation recorded in this Kodi session.')
        elif c==3 and d.yesno(TITLE,'Restore the previous direct selector shortcut?'):
            change(True);flag_rebuild();d.ok(TITLE,'Previous shortcut verified. Fully quit and reopen Kodi.')
        elif c==4 and d.yesno(TITLE,'Install or replace only the verified Peters+ native trial window? Existing login and startup XML and Power shortcut are unchanged. Restart Kodi. Child switching requires verified native profile locks and supervised Xbox acceptance.'):
            native_change();d.ok(TITLE,'Native trial installed. Fully quit and reopen Kodi.')
        elif c==5 and d.yesno(TITLE,'Restore the exact reviewed native 0.1.6 window?'):
            native_change(True);d.ok(TITLE,'Native 0.1.6 window restored. Fully quit and reopen Kodi.')
        elif c in (9,10):
            compat_preview.show(d)
        elif c in (11,12,13):
            child_operation(d,restore=c==12,remove_favourites=c==13)
        elif c in (6,7,8):
            # Imported only on demand; no avatar rendering during profile switches.
            import avatarclean
            avatarclean.run(c, context, path, read, atomic, d, TITLE)

    except ValueError as e:
        d.ok(TITLE,str(e) if type(e) is ValueError else 'Invalid local data. No additional actions requested.')
    except Exception:d.ok(TITLE,'Operation not fully verified. Checkpoint retained if created. Do not test switching until resolved.')

if __name__=='__main__':main()
