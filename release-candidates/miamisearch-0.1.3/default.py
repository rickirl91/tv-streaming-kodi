import json
import sys
import uuid
from pathlib import Path
import xbmc
import xbmcaddon
import xbmcgui
import xbmcvfs
import core

TITLE='TV Streaming - Miami Search (Diag RC)'
DIALOG=xbmcgui.Dialog()

def guard():
    if xbmc.getInfoLabel('System.ProfileName').strip().casefold()!='diag':
        raise RuntimeError('Diag profile required.')
    if xbmc.Player().isPlaying():
        raise RuntimeError('Stop playback first.')
    if xbmc.getSkinDir()!=core.SKIN_ID or xbmcaddon.Addon(core.SKIN_ID).getAddonInfo('version')!=core.SKIN_VERSION:
        raise RuntimeError('Requires Arctic Fuse 3.5.11.')

def skin_file():
    guard()
    path=Path(xbmcvfs.translatePath(xbmcaddon.Addon(core.SKIN_ID).getAddonInfo('path')))/'1080i'
    if not path.is_dir() or path.is_symlink():
        raise RuntimeError('Unexpected skin directory.')
    return path/core.WINDOW

def packaged():
    return Path(__file__).with_name(core.WINDOW).read_bytes()

def legacy():
    return Path(__file__).with_name('legacy-0.1.2.xml').read_bytes()

def snapshot():
    return Path(xbmcvfs.translatePath('special://profile/'))/'addon_data'/core.ADDON_ID/'snapshot.json'

def install():
    path=skin_file()
    if path.is_symlink():
        raise RuntimeError('Unexpected symbolic link.')
    current=path.read_bytes() if path.exists() else None
    state=core.window_state(current,packaged(),legacy())
    if state=='current':
        DIALOG.ok(TITLE,'Window already updated. Restart Kodi if needed.')
        return
    if state=='absent' and any(x.name.casefold().startswith('custom_1196_') for x in path.parent.iterdir()):
        raise RuntimeError('Window ID 1196 already in use.')
    if not DIALOG.yesno(TITLE,'Install or update only the Miami test window to v0.1.3? Original Search and all other skin files remain unchanged. Restart required.'):
        return
    guard()
    if skin_file()!=path or path.is_symlink() or (path.read_bytes() if path.exists() else None)!=current:
        raise RuntimeError('Window changed during confirmation.')
    core.atomic_write(path,packaged(),expected=current)
    DIALOG.ok(TITLE,'Miami window v0.1.3 installed. Fully quit and restart Kodi.')


def restore(rollback=False):
    path=skin_file()
    if path.is_symlink():
        raise RuntimeError('Unexpected symbolic link.')
    if not path.exists():
        DIALOG.ok(TITLE,'No Miami window installed.')
        return
    current=path.read_bytes()
    state=core.window_state(current,packaged(),legacy())
    if rollback and state=='legacy':
        DIALOG.ok(TITLE,'Already using v0.1.2 window.')
        return
    if not DIALOG.yesno(TITLE,'Restore v0.1.2 window?' if rollback else 'Remove only the Miami test window?'):
        return
    guard()
    if skin_file()!=path or path.is_symlink() or path.read_bytes()!=current:
        raise RuntimeError('Window changed.')
    if rollback:
        core.atomic_write(path,legacy(),expected=current)
    else:
        path.unlink()
    DIALOG.ok(TITLE,'Done. Fully quit and restart Kodi.')


def classic():
    guard()
    query=xbmcgui.Window(10000).getProperty(core.PREFIX+'Query')
    if query:
        xbmc.executebuiltin('ActivateWindow(Videos,'+core.search_uri(query)+',return)')

def search():
    origin=xbmcgui.getCurrentWindowId()
    guard()
    path=skin_file()
    if not path.is_file() or path.is_symlink() or path.read_bytes() not in (packaged(),legacy()):
        raise RuntimeError('Install native Miami window first, then restart Kodi.')
    initial=xbmcgui.Window(10000).getProperty(core.PREFIX+'Query') if origin==1196 else ''
    kb=xbmc.Keyboard(initial,'Search movies and TV shows')
    kb.doModal()
    if not kb.isConfirmed():
        return
    query=kb.getText().strip()
    if not query:
        return
    guard()
    if len(query)>200:
        raise RuntimeError('Search query too long.')
    req={'jsonrpc':'2.0','id':1,'method':'Files.GetDirectory','params':{'directory':core.search_uri(query),'media':'video','properties':['title','year','plot','art','rating','genre','thumbnail','mpaa','premiered','season','runtime']}}
    result=json.loads(xbmc.executeJSONRPC(json.dumps(req)))
    if 'error' in result or 'result' not in result:
        raise RuntimeError('Combined search request failed.')
    rows=core.split(result['result'].get('files',[]))
    guard()
    if not rows['tv'] and not rows['movie']:
        DIALOG.ok(TITLE,'No movie or TV results in this response.')
        return
    if xbmcgui.getCurrentWindowId()!=origin:
        raise RuntimeError('Search window changed; previous results retained.')
    token=uuid.uuid4().hex
    data={'token':token,'query':query,'rows':rows}
    core.atomic_write(snapshot(),json.dumps(data,ensure_ascii=False).encode('utf-8'))
    home=xbmcgui.Window(10000)
    for k,v in {'Query':query,'Token':token,'TVCount':str(len(rows['tv'])),'MovieCount':str(len(rows['movie']))}.items():
        home.setProperty(core.PREFIX+k,v)
    xbmc.log('[MiamiSearch] one combined snapshot tv=%d movie=%d'%(len(rows['tv']),len(rows['movie'])),xbmc.LOGINFO)
    if origin==1196:
        # Force fresh native list containers for the new snapshot; avoid duplicate window history.
        xbmc.executebuiltin('PreviousWindow',True)
    xbmc.executebuiltin('ActivateWindow(1196)')

def main():
    try:
        guard()
        args=sys.argv[1:]
        if args==['search']:
            search()
        elif args==['classic']:
            classic()
        elif args:
            raise RuntimeError('Unknown action.')
        else:
            choice=DIALOG.select(TITLE,['Install / update native Miami window (restart required)','Launch Miami Search','Remove native Miami window (restart required)','Restore v0.1.2 window (restart required)'])
            if choice==0: install()
            elif choice==1: search()
            elif choice==2: restore()
            elif choice==3: restore(rollback=True)
    except Exception as exc:
        xbmc.log('[MiamiSearch] '+str(exc),xbmc.LOGERROR)
        DIALOG.ok(TITLE,str(exc))

if __name__=='__main__':
    main()
