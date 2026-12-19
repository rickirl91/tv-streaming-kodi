"""Read-only generated route evidence and a narrowly gated native generator request.
No menu/lock edits; never reads or reports arbitrary action strings, paths or PINs.
"""
import hashlib
import re
from xml.etree import ElementTree as ET

TITLE='PETFLIX active Ross route'
SV='script.skinvariables'
SKIN='skin.arctic.fuse.3'
SWITCH='runscript(script.tvstreaming.switchroute,power)'
DIRECT='runscript(script.tvstreaming.switchselector)'
NATIVE={'activatewindow(1195)','activatewindow(loginscreen)','system.logoff','system.logoff()'}
FAV={'activatewindow(1160)','activatewindow(favouritesbrowser)'}
DISPATCH='script-skinvariables-generator-includes-.xml'
PATTERN=re.compile(r'script-skinvariables-generator-includes--kodiprofile-[0-9a-f]{32}\.xml')
BUILTIN='RunScript(script.skinvariables,action=buildtemplate,force,background=false)'
KINDS=(('Main Power','skinvariables-powermenu-staticitems'),('Bottom tray','skinvariables-powertray-staticitems'))
EXTRA={
 'resources/lib/script.py':'f9f9bcd951dad053e67385c13f974d9aac76d841f8b5b935b0745675afab703b',
 'resources/lib/shortcuts/template/controller.py':'ff86bc532f7ecd7a650a6a01f94696a7568518d71fdaaee567433bf41c0e7f47',
 'resources/lib/shortcuts/profile.py':'e514e0f826345bedb8f26ce56e5c8ba0fd82e38f65ef0f9ce68d2592138d3515',
 'resources/lib/shortcuts/futils.py':'3608e9566f20d261a6fe03be66740c3b7266ede905862a46d4e69abc8d5d89b9',
}
AF3_GENERATOR='71000c18b1d92b28cf482ef1a425e207653fcd7b0c706bb20a728984ad3fc67c'

def read_file(p,limit=8*1024*1024):
    if any(x.is_symlink() for x in (p,*p.parents)) or not p.is_file() or p.stat().st_size>limit:
        raise ValueError('File unavailable.')
    with p.open('rb') as f:raw=f.read(limit+1)
    if len(raw)>limit:raise ValueError('File unavailable.')
    return raw

def xml(p):
    raw=read_file(p)
    # Only UTF-8 generated XML; reject entities and other declarations.
    s=raw.decode('utf-8-sig')
    if '<!DOCTYPE' in s.upper() or '<!ENTITY' in s.upper():raise ValueError('Unreviewed XML.')
    root=ET.fromstring(s)
    if root.tag!='includes':raise ValueError('Unexpected generated XML.')
    return root

def generated_report(root,child):
    """Fixed categories from exact per-profile include, not a guarantee of loaded UI."""
    if child not in ('Ross','Ria'):return ('Unexpected child profile.',)
    try:
        dispatcher=xml(root/DISPATCH)
        cond='String.IsEqual(System.ProfileName,"'+child+'")'
        entries=dispatcher.findall('include')
        matched=[e for e in entries if e.get('condition','').casefold()==cond.casefold()]
        if any(e.get('name') in (v for _,v in KINDS) for e in entries):
            return ('Legacy/shared generated definitions; active child source not proven.',)
        if len(matched)!=1:
            return ('Profile dispatcher: '+('missing child entry' if not matched else 'ambiguous child entries'),)
        target=matched[0].get('file','')
        if (not PATTERN.fullmatch(target) or matched[0].get('condition')!=cond
            or sum(e.get('file')==target for e in entries)!=1):
            return ('Profile dispatcher: unverified child include.',)
        content=xml(root/target)
        lines=['Profile dispatcher: unique child include.']
        for label,name in KINDS:
            defs=[e for e in content.findall('include') if e.get('name')==name]
            if len(defs)!=1:
                lines.append(label+': '+('not generated' if not defs else 'ambiguous definitions'));continue
            actions=[(e.text or '').strip().casefold() for e in defs[0].iter('onclick')]
            lines.append(label+': guarded '+str(actions.count(SWITCH))+
                         '; direct '+str(actions.count(DIRECT))+
                         '; native '+str(sum(a in NATIVE for a in actions))+
                         '; Favourites '+str(sum(a in FAV for a in actions)))
        return tuple(lines)
    except Exception:return ('Generated child include unavailable or unverified.',)

def checked_saved(raw):
    """Native regeneration only; accepts existing exact Favourites row as-is.
    Does not alter child_menu.ready or permit child selection.
    """
    import child_menu
    status,unknown=child_menu.classify(raw)
    if (status,unknown)==('guarded route',0):return True
    if status!='guarded route with unreviewed rows' or unknown!=1:return False
    rows=child_menu.decode(raw)
    return sum(child_menu.inspect_row(r)[:2]==('Favourites',('unreviewed route',)) for r in rows)==1

def source_check(folder,sha):
    if hashlib.sha256(read_file(folder,1048576)).hexdigest()!=sha:
        raise ValueError('Active generator source differs from reviewed version.')

def current():
    import xbmc
    from compat_preview import rpc
    return rpc('Profiles.GetCurrentProfile').get('label')=='Ross' and xbmc.getInfoLabel('System.ProfileName')=='Ross'

def report():
    import xbmc
    import child_menu
    from compat_preview import path,safe_version,native_window_status
    if not current():raise ValueError('Current native Ross profile required.')
    lines=['Skin Variables: '+safe_version(SV),'Native selector window: '+native_window_status()]
    if xbmc.getSkinDir()!=SKIN:
        return '\n'.join(lines+['AF3 is not active. No changes.'])
    if xbmc.getInfoLabel('Skin.String(SkinVariables.SkinUser)'):
        return '\n'.join(lines+['Alternate SkinUser namespace active; base menu output not authoritative. No changes.'])
    try:
        state,unknown=child_menu.classify(child_menu.read_menu(path('special://profile/')))
        lines.append('Saved main Power: '+state+'; unreviewed '+str(unknown))
    except Exception:lines.append('Saved main Power: unavailable.')
    lines.extend(generated_report(path('special://skin/1080i/'),'Ross'))
    try:
        preflight();lines.append('Rebuild gate: PASS (request only; live verification required).')
    except ValueError as e:lines.append('Rebuild gate: '+str(e))
    except Exception:lines.append('Rebuild gate: unavailable.')
    if not current():raise ValueError('Profile changed; report cancelled.')
    lines.append('AF3 separate Profile button can still open window 1195.')
    lines.append('Read-only. No settings, locks or menu files changed.')
    return '\n'.join(lines)

def preflight():
    import xbmc,xbmcaddon
    import child_menu,child_gate,compat_versions
    from compat_preview import path,rpc,native_modes,native_window_status
    if not current() or xbmc.Player().isPlaying():
        raise ValueError('Idle native Ross required.')
    if (not xbmc.getCondVisibility('System.HasLocks')
        or not xbmc.getCondVisibility('System.HasLoginScreen')
        or xbmc.getCondVisibility('System.IsMaster')):
        raise ValueError('Native locks required; exit master mode.')
    if xbmc.getSkinDir()!=SKIN or xbmcaddon.Addon(SKIN).getAddonInfo('version')!='3.7.3':
        raise ValueError('Reviewed active AF3 3.7.3 required.')
    if xbmc.getInfoLabel('Skin.String(SkinVariables.SkinUser)'):
        raise ValueError('Alternate SkinUser namespace requires review.')
    if xbmcaddon.Addon('script.tvstreaming.switchselector').getAddonInfo('version')!='0.1.11' or native_window_status()!='reviewed 0.1.7':
        raise ValueError('Reviewed native selector trial required.')
    if compat_versions.check(generator=True)!='2.3.21':
        raise ValueError('Active rebuild reviewed for Skin Variables 2.3.21 only.')
    details=rpc('Addons.GetAddonDetails',{'addonid':SV,'properties':['version','enabled']}).get('addon',{})
    if details.get('version')!='2.3.21' or details.get('enabled') is not True:
        raise ValueError('Reviewed Skin Variables not enabled.')
    sv=path('special://home/addons/'+SV+'/')
    skin=path('special://skin/')
    if skin.resolve()!=path('special://home/addons/'+SKIN+'/').resolve():
        raise ValueError('Unexpected active skin path.')
    for file,sha in EXTRA.items():source_check(sv/file,sha)
    source_check(skin/'shortcuts/skinvariables-generator.json',AF3_GENERATOR)
    child_menu.verify_templates(skin)
    master=path('special://masterprofile/')
    modes=native_modes()
    raw=child_gate.read_registry(master)
    info=child_gate.audit(raw,master,modes)['Ross']
    folder=info['folder']
    if info['review'] or folder is None or folder.resolve()!=path('special://profile/').resolve():
        raise ValueError('Native Ross lock/directory configuration requires review.')
    saved=child_menu.read_menu(folder)
    if not checked_saved(saved):
        raise ValueError('Saved main Power must contain the reviewed guarded Switch User.')
    return (hashlib.sha256(raw).digest(),hashlib.sha256(saved).digest(),folder.resolve())

def request(dialog,inspect,dispatch,active,aborted):
    """No mutation on cancellation, changed state or incomplete preflight."""
    before=inspect()
    if not dialog.yesno(TITLE,'Request the normal Skin Variables generator for active Ross? It regenerates current skin includes and reloads the skin. Saved menus and native locks are not edited.'):
        return False
    if aborted() or not active() or inspect()!=before or not active():
        raise ValueError('Context changed; rebuild not requested.')
    dispatch(BUILTIN)
    return True

def run(dialog):
    import xbmc
    try:
        dialog.textviewer(TITLE,report())
        if not current():return
        if dialog.select(TITLE,['Close (no changes)','Request verified active Ross rebuild'])!=1:return
        if request(dialog,preflight,xbmc.executebuiltin,current,xbmc.Monitor().abortRequested):
            # Asynchronous native command; acceptance is a separate observation.
            return
    except ValueError as e:
        dialog.ok(TITLE,str(e) if type(e) is ValueError else 'Local data unverified. No additional actions requested.')
    except Exception:dialog.ok(TITLE,'Active rebuild not fully verified. No additional actions requested.')
