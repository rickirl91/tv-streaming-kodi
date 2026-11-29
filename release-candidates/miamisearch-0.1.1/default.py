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

def snapshot():
    return Path(xbmcvfs.translatePath('special://profile/'))/'addon_data'/core.ADDON_ID/'snapshot.json'

def install():
    path=skin_file()
    if path.exists():
        if path.is_symlink() or path.read_bytes()!=packaged():
            raise RuntimeError('Custom window already exists with different bytes.')
        DIALOG.ok(TITLE,'Window already installed. Restart Kodi if not yet restarted.')
        return
    # Kodi custom window IDs are shared by profiles.
    if any(x.name.casefold().startswith('custom_1196_') for x in path.parent.iterdir()):
        raise RuntimeError('Window ID 1196 already in use.')
    if not DIALOG.yesno(TITLE,'Add one native skin window for diag testing? Existing Search and other skin files are untouched. Restart required.'):
        return
    guard()
    if path.exists():
        raise RuntimeError('Window appeared during confirmation.')
    core.atomic_write(path,packaged())
    DIALOG.ok(TITLE,'Installed. Fully quit and restart Kodi before launching Miami Search.')

def restore():
    path=skin_file()
    if not path.exists():
        DIALOG.ok(TITLE,'No Miami window installed.')
        return
    if path.is_symlink() or path.read_bytes()!=packaged():
        raise RuntimeError('Window differs from this candidate. No changes.')
    if DIALOG.yesno(TITLE,'Remove only the Miami test window? Existing Search stays intact. Restart required.'):
        guard()
        if path.read_bytes()!=packaged():
            raise RuntimeError('Window changed.')
        path.unlink()
        DIALOG.ok(TITLE,'Removed. Restart Kodi.')

def classic():
    guard()
    query=xbmcgui.Window(10000).getProperty(core.PREFIX+'Query')
    if query:
        xbmc.executebuiltin('ActivateWindow(Videos,'+core.search_uri(query)+',return)')

def search():
    guard()
    path=skin_file()
    if not path.is_file() or path.is_symlink() or path.read_bytes()!=packaged():
        raise RuntimeError('Install native Miami window first, then restart Kodi.')
    kb=xbmc.Keyboard('','Search movies and TV shows')
    kb.doModal()
    if not kb.isConfirmed():
        return
    query=kb.getText().strip()
    if not query:
        return
    guard()
    if len(query)>200:
        raise RuntimeError('Search query too long.')
    req={'jsonrpc':'2.0','id':1,'method':'Files.GetDirectory','params':{'directory':core.search_uri(query),'media':'video','properties':['title','year','plot','art','rating','genre','thumbnail']}}
    result=json.loads(xbmc.executeJSONRPC(json.dumps(req)))
    if 'error' in result or 'result' not in result:
        raise RuntimeError('Combined search request failed.')
    rows=core.split(result['result'].get('files',[]))
    guard()
    if not rows['tv'] and not rows['movie']:
        DIALOG.ok(TITLE,'No movie or TV results in this response.')
        return
    token=uuid.uuid4().hex
    data={'token':token,'query':query,'rows':rows}
    core.atomic_write(snapshot(),json.dumps(data,ensure_ascii=False).encode('utf-8'))
    home=xbmcgui.Window(10000)
    for k,v in {'Query':query,'Token':token,'TVCount':str(len(rows['tv'])),'MovieCount':str(len(rows['movie']))}.items():
        home.setProperty(core.PREFIX+k,v)
    xbmc.log('[MiamiSearch] one combined snapshot tv=%d movie=%d'%(len(rows['tv']),len(rows['movie'])),xbmc.LOGINFO)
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
            choice=DIALOG.select(TITLE,['Install native Miami window (restart required)','Launch Miami Search','Remove native Miami window (restart required)'])
            if choice==0: install()
            elif choice==1: search()
            elif choice==2: restore()
    except Exception as exc:
        xbmc.log('[MiamiSearch] '+str(exc),xbmc.LOGERROR)
        DIALOG.ok(TITLE,str(exc))

if __name__=='__main__':
    main()
