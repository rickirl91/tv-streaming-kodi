"""Read-only Xbox parent report, independent of Skin Variables version.
No activation, menu changes, profile loads, lock changes or raw private data.
"""
import hashlib
import json
import re
from pathlib import Path
import xbmc
import xbmcaddon
import xbmcvfs
from child_gate import audit, read_registry, ADULTS, CHILDREN
import child_menu

SKIN='skin.arctic.fuse.3'
SELECTOR='script.tvstreaming.switchselector'
SV='script.skinvariables'
REVIEWED_WINDOW='5e4917f85910ca1152082820854a1ef477c623563924c363472234fb3832ee5c'
OLD_WINDOW='d307db6a185a6b4ff8948d1d1f3e444c0a41b4144dd9942a88624aa176ab1c97'

def rpc(method,params=None):
    query={'jsonrpc':'2.0','id':1,'method':method}
    if params is not None:query['params']=params
    result=json.loads(xbmc.executeJSONRPC(json.dumps(query)))
    if 'error' in result or not isinstance(result.get('result'),dict):
        raise ValueError('Native inventory unavailable.')
    return result['result']

def path(uri):return Path(xbmcvfs.translatePath(uri))

def parent_guard():
    master=path('special://masterprofile/')
    if (rpc('Profiles.GetCurrentProfile').get('label')!='Cricky'
        or xbmc.getInfoLabel('System.ProfileName')!='Cricky'
        or path('special://profile/').resolve()!=master.resolve()
        or xbmc.Player().isPlaying()):
        raise ValueError('Compatibility report requires idle native Cricky.')
    if (not xbmc.getCondVisibility('System.HasLocks')
        or not xbmc.getCondVisibility('System.HasLoginScreen')
        or xbmc.getCondVisibility('System.IsMaster')):
        raise ValueError('Native login locks required; master mode must be locked.')
    return master

def safe_version(addonid):
    try:
        version=xbmcaddon.Addon(addonid).getAddonInfo('version')
        return version if isinstance(version,str) and re.fullmatch(r'[0-9][0-9A-Za-z.+~_-]{0,40}',version) else 'unavailable'
    except Exception:return 'unavailable'

def menu_status(folder):
    file=folder/'addon_data'/'script.skinvariables'/'nodes'/SKIN/'skinvariables-shortcut-powermenu.json'
    try:
        if any(p.is_symlink() for p in (file,*file.parents)) or not file.is_file() or file.stat().st_size>2097152:return 'not found'
        rows=json.loads(file.read_bytes())
        if not isinstance(rows,list):return 'unverified'
        matches=[r for r in rows if isinstance(r,dict) and str(r.get('disabled','')).lower() not in ('true','1')
                 and str(r.get('label','')).strip().casefold() in ('$localize[31359]','switch user') and r.get('target','')=='']
        if len(matches)==1:
            if matches[0].get('path')=='RunScript(script.tvstreaming.switchroute,power)':return 'guarded route present'
            if matches[0].get('path')=='RunScript(script.tvstreaming.switchselector)':return 'direct selector present'
    except Exception:pass
    return 'unverified'

def native_window_status():
    try:
        folder=path('special://home/addons/'+SKIN+'/1080i/')
        target=folder/'Custom_1196_PetersSwitch.xml'
        if any(p.is_symlink() for p in (target,*target.parents)):return 'unverified'
        if not target.is_file():return 'not found'
        if target.stat().st_size>65536:return 'unverified'
        sha=hashlib.sha256(target.read_bytes()).hexdigest()
        if sha==OLD_WINDOW:return 'reviewed 0.1.6'
        if sha==REVIEWED_WINDOW:return 'reviewed 0.1.7'
    except Exception:pass
    return 'unverified'

def code_fingerprint():
    """Bounded digest of publicly shipped Python/XML files, no contents or paths shown."""
    try:
        folder=path('special://home/addons/'+SV+'/')
        addon=path(xbmcaddon.Addon(SV).getAddonInfo('path'))
        if (folder.resolve()!=addon.resolve() or not folder.is_dir()
            or any(p.is_symlink() for p in (folder,*folder.parents))):return None
        files=[];seen=0
        # os.walk does not follow directory symlinks. Count all visited entries.
        import os
        for root,dirs,names in os.walk(folder,followlinks=False):
            seen+=len(dirs)+len(names)
            if seen>3000:return None
            if any((Path(root)/n).is_symlink() for n in dirs):return None
            for n in names:
                file=Path(root)/n
                if file.suffix.lower() not in ('.py','.xml'):continue
                if file.is_symlink() or not file.is_file():return None
                files.append(file)
                if len(files)>600:return None
        digest=hashlib.sha256();total=0
        for file in sorted(files,key=lambda p:p.relative_to(folder).as_posix()):
            size=file.stat().st_size
            if size>2_000_000 or total+size>12_000_000:return None
            part=hashlib.sha256();read=0
            with file.open('rb') as stream:
                while True:
                    data=stream.read(65536)
                    if not data:break
                    read+=len(data)
                    if read>size:return None
                    part.update(data)
            if read!=size:return None
            total+=read
            digest.update(file.relative_to(folder).as_posix().encode('utf-8')+b'\0'+part.digest())
        return (len(files),digest.hexdigest()) if files else None
    except Exception:return None

def native_modes():
    rows=rpc('Profiles.GetProfiles',{'properties':['lockmode']}).get('profiles')
    if not isinstance(rows,list) or not all(isinstance(r,dict) and isinstance(r.get('label'),str) for r in rows):
        raise ValueError('Native profile inventory unavailable.')
    modes={r['label']:r.get('lockmode') for r in rows}
    if (len(modes)!=len(rows) or not set(ADULTS+CHILDREN).issubset(modes)
        or not set(modes).issubset(ADULTS+CHILDREN+('Kids','diag'))
        or any(type(modes[n]) is not int or modes[n] not in (1,2,3) for n in ADULTS)
        or any(type(modes[n]) is not int or modes[n]!=0 for n in CHILDREN)):
        raise ValueError('Unexpected family native login locks.')
    return modes

def report():
    master=parent_guard()
    sv=safe_version(SV);skin=safe_version(SKIN);selector=safe_version(SELECTOR)
    active=xbmc.getSkinDir()==SKIN
    lines=['Skin Variables: '+sv+' (reviewed: 2.3.20–2.3.23)',
           'Arctic Fuse 3: '+skin+(' (active)' if active else ' (not active)'),
           'Switch Selector: '+selector,
           'Native selector window: '+native_window_status(),
           'Cricky Power menu: '+menu_status(master)]
    try:
        from compat_versions import check
        checked=check()
        ready=active and skin=='3.7.3' and checked==sv and selector=='0.1.11'
        lines.append('Native version/source gate: '+('PASS (other checks required)' if ready else 'REVIEW — activation blocked'))
        lines.append('Power menu changes: '+('blocked on 2.3.23' if checked=='2.3.23' else 'reviewed generator (other checks required)'))
    except ValueError as exc:
        lines.append('Native version/source gate: REVIEW — '+str(exc))
    try:
        child_menu.verify_templates(path('special://home/addons/'+SKIN+'/'))
        lines.append('AF3 Power template source: PASS')
    except Exception:lines.append('AF3 Power template source: REVIEW — child repair and entry blocked')
    # Report specific known mismatches, never native profile XML, password fields or raw actions.
    try:
        modes=native_modes()
        lines.append('Native profile login configuration: PASS')
        status=audit(read_registry(master),master,modes)
        for child in CHILDREN:
            info=status[child]
            lines.append('\n'+child+' security: '+('PASS (configuration only)' if not info['review'] else 'REVIEW'))
            lines.extend('  '+reason for reason in info['review'])
            folder=info['folder']
            try:
                state,unknown=child_menu.classify(child_menu.read_menu(folder)) if folder else ('missing',0)
            except Exception:state,unknown='unverified structure',0
            lines.append('  Power menu: '+state+('; unreviewed rows: '+str(unknown) if unknown else ''))
            try:
                if folder:lines.extend('    '+line for line in child_menu.diagnostics(child_menu.read_menu(folder)))
            except Exception:lines.append('    Saved rows unavailable.')
            # Base namespace only: active child report verifies the actual SkinUser.
            from active_child import generated_report
            lines.append('  Generated menu (base namespace):')
            lines.extend('    '+line for line in generated_report(path('special://home/addons/'+SKIN+'/1080i/'),child))
    except Exception:lines.append('Native child configuration: REVIEW — registry inventory mismatch')
    fp=code_fingerprint()
    lines.append('Skin Variables code fingerprint: '+(str(fp[0])+' files; '+fp[1] if fp else 'unavailable'))
    if parent_guard()!=master:raise ValueError('Profile changed; report cancelled.')
    lines.append('Read-only. No settings, locks, menu files or playback changed.')
    return '\n'.join(lines)

def show(dialog):
    dialog.textviewer('PETFLIX compatibility preview',report())
