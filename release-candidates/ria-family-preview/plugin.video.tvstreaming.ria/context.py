"""Use Kodi native family registry and reviewed selector gates; no lock/PIN writes."""
from pathlib import Path
import json
import xbmc,xbmcaddon,xbmcvfs
import child_gate,child_menu,compat_versions
SKIN='skin.arctic.fuse.3'
def path(uri):return Path(xbmcvfs.translatePath(uri))
def rpc(method,params=None):
    q={'jsonrpc':'2.0','id':1,'method':method}
    if params is not None:q['params']=params
    result=json.loads(xbmc.executeJSONRPC(json.dumps(q)))
    if 'error' in result or not isinstance(result.get('result'),dict):raise ValueError('Native inventory unavailable.')
    return result['result']
def idle(name):
    if rpc('Profiles.GetCurrentProfile').get('label')!=name or xbmc.getInfoLabel('System.ProfileName')!=name or xbmc.Player().isPlaying():
        raise ValueError('Idle expected profile required.')
    if not xbmc.getCondVisibility('System.HasLocks') or not xbmc.getCondVisibility('System.HasLoginScreen') or xbmc.getCondVisibility('System.IsMaster'):
        raise ValueError('Native login locks and locked master mode required.')
def inventory():
    master=path('special://masterprofile/')
    rows=rpc('Profiles.GetProfiles',{'properties':['lockmode']}).get('profiles')
    if not isinstance(rows,list) or not all(isinstance(r,dict) and isinstance(r.get('label'),str) for r in rows):raise ValueError('Family inventory unavailable.')
    modes={r['label']:r.get('lockmode') for r in rows}
    expected=set(child_gate.ADULTS+child_gate.CHILDREN)
    if len(modes)!=len(rows) or not expected.issubset(modes) or not set(modes).issubset(expected|{'Kids','diag'}):
        raise ValueError('Family inventory differs.')
    raw=child_gate.read_registry(master)
    info=child_gate.audit(raw,master,modes)['Ria']
    root=info['folder']
    if root is None or info['review']:raise ValueError('Ria native security configuration requires review.')
    if not child_menu.ready(root):raise ValueError('Ria guarded Power menu required.')
    return master,root,raw,modes
def parent():
    idle('Cricky')
    master,root,raw,modes=inventory()
    if master.resolve()!=path('special://profile/').resolve() or xbmc.getSkinDir()!=SKIN or xbmcaddon.Addon(SKIN).getAddonInfo('version')!='3.7.3':
        raise ValueError('Reviewed native Cricky profile required.')
    compat_versions.check(generator=True)
    child_menu.verify_templates(path('special://home/addons/'+SKIN+'/'))
    def guard():
        idle('Cricky')
        if path('special://profile/').resolve()!=master.resolve() or inventory()!=(master,root,raw,modes):raise ValueError('Native profile state changed.')
    guard()
    return root.resolve(),master.resolve(),guard
def ria():
    idle('Ria')
    master,root,raw,modes=inventory()
    if root.resolve()!=path('special://profile/').resolve() or (root/'Database').resolve()!=path('special://database/').resolve():
        raise ValueError('Separate Ria profile required.')
    return root.resolve()

def ross_art_root(master):
    """Parent-only validated Ross folder for the public metadata cache, no writes."""
    idle('Cricky')
    rows=rpc('Profiles.GetProfiles',{'properties':['lockmode']}).get('profiles')
    modes={r['label']:r.get('lockmode') for r in rows}
    return child_gate.audit(child_gate.read_registry(master),master,modes)['Ross']['folder']
