"""Supervised family native prompted profile switch; never edits settings."""
import json
import hashlib
import os
import sys
from datetime import date
from pathlib import Path
import xbmcvfs
import xbmc
import xbmcaddon
import xbmcgui

TITLE = 'PETERS+ Switch Selector 0.1.7'
SKIN = 'skin.arctic.fuse.3'
ADULTS = ('Cricky', 'Ricky', 'Christine', 'Guest')
CHILDREN = ('Ross', 'Ria')
ALLOWED = {n.casefold() for n in ADULTS + CHILDREN + ('Kids', 'diag')}


def rpc(method, params=None):
    query = {'jsonrpc': '2.0', 'id': 1, 'method': method}
    if params is not None:
        query['params'] = params
    response = json.loads(xbmc.executeJSONRPC(json.dumps(query)))
    if 'error' in response or not isinstance(response.get('result'), dict):
        raise ValueError('Native profile inventory unavailable.')
    return response['result']


def checked_state():
    # Never toggle master mode or bypass a password prompt.
    current = rpc('Profiles.GetCurrentProfile').get('label')
    if current not in ADULTS + CHILDREN or xbmc.getInfoLabel('System.ProfileName') != current:
        raise ValueError('Run from a named family profile only.')
    if xbmc.Player().isPlaying():
        raise ValueError('Stop playback first.')
    if xbmc.getSkinDir() != SKIN or xbmcaddon.Addon(SKIN).getAddonInfo('version') != '3.7.3':
        raise ValueError('Requires active Arctic Fuse 3.7.3.')
    if xbmcaddon.Addon('script.skinvariables').getAddonInfo('version') != '2.3.20':
        raise ValueError('Requires reviewed Skin Variables 2.3.20.')
    if not xbmc.getCondVisibility('System.HasLoginScreen') or not xbmc.getCondVisibility('System.HasLocks'):
        raise ValueError('Native login screen and master lock must both be enabled.')
    if xbmc.getCondVisibility('System.IsMaster'):
        raise ValueError('Master mode is unlocked. Probe refused; do not disable any locks.')
    rows = rpc('Profiles.GetProfiles', {'properties': ['lockmode']}).get('profiles')
    if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
        raise ValueError('Native profile list unavailable.')
    labels = [row.get('label') for row in rows]
    if not all(isinstance(n, str) for n in labels):
        raise ValueError('Unexpected profile label.')
    names = [n.casefold() for n in labels]
    if len(names) != len(set(names)) or not set(names).issubset(ALLOWED):
        raise ValueError('Unexpected or duplicate profile names.')
    if not set(ADULTS + CHILDREN).issubset(labels):
        raise ValueError('Expected six family profiles not found.')
    modes = {row['label']: row.get('lockmode') for row in rows}
    if any(type(modes[n]) is not int or modes[n] not in (1, 2, 3) for n in ADULTS):
        raise ValueError('One or more adult profile locks are unverified.')
    if any(type(modes[n]) is not int or modes[n] != 0 for n in CHILDREN):
        raise ValueError('Unexpected child profile login mode.')
    # Fail closed for child entry; adult switching stays available on read errors.
    try:
        from child_gate import inspect
        safe = inspect(Path(xbmcvfs.translatePath('special://masterprofile/')), modes)
    except Exception:
        safe = ()
    # A child may exit to a natively locked adult even if its own preflight fails.
    # Do not offer entry to a child with no identifiable route back to the selector.
    master=Path(xbmcvfs.translatePath('special://masterprofile/'))
    ready=tuple(child for child in safe if route_status(master,child) in ('guarded route present','direct selector present'))
    return current, tuple(sorted(modes.items())), safe, ready


ORDER = ('Cricky', 'Ricky', 'Christine', 'Ross', 'Ria', 'Guest')
ID = 'script.tvstreaming.switchselector'
FAMILY = 'special://home/addons/script.tvstreaming.profileselector/resources/'
BRAND = 'special://masterprofile/addon_data/script.tvstreaming.petersbrand/art/'
WINTER = 'special://masterprofile/addon_data/script.tvstreaming.brandrefine/art/winter.png'
RIBBON = 'special://masterprofile/addon_data/script.tvstreaming.brandstartup/art/ribbon.gif'
GLOW = 'special://home/addons/script.tvstreaming.selectorpolish/resources/glow.png'
MASK = 'special://home/addons/script.tvstreaming.selectorfinish/resources/avatar-mask.png'


def background(today):
    seasonal = (WINTER if (today.month == 12 or (today.month == 1 and today.day <= 7)) else
                BRAND + 'halloween.png' if ((today.month == 10 and today.day >= 20) or (today.month == 11 and today.day == 1)) else
                BRAND + 'summer.png' if (today.month in (6, 7, 8) or (today.month == 9 and today.day == 1)) else BRAND + 'main.png')
    for p in (seasonal, BRAND + 'main.png', FAMILY + 'background-011.jpg'):
        if xbmcvfs.exists(p):
            return p
    raise ValueError('Existing selector backdrop unavailable.')


def verify_art():
    backdrop = background(date.today())
    assets = [RIBBON, BRAND + 'word.png', GLOW, MASK] + [FAMILY + 'avatar-' + n.lower() + '.jpg' for n in ORDER]
    if not all(xbmcvfs.exists(p) for p in assets):
        raise ValueError('Existing Peters+ selector artwork unavailable. No switch requested.')
    return backdrop


def configure_avatars():
    home = xbmcgui.Window(10000)
    base = 'special://masterprofile/addon_data/script.tvstreaming.switchroute/avatars-0.1.5/'
    root = Path(xbmcvfs.translatePath(base))
    clean = False
    try:
        state = json.loads((root / 'active.json').read_text(encoding='utf-8'))
        login = Path(xbmcvfs.translatePath('special://home/addons/' + SKIN + '/1080i/LoginScreen.xml'))
        files = state['files']
        names = ['avatar-' + n.lower() + '.jpg' for n in ORDER]
        if set(files) == set(names) and hashlib.sha256(login.read_bytes()).hexdigest() == state['after']:
            clean = all((root / 'clean' / n).is_file() and not (root / 'clean' / n).is_symlink()
                        and hashlib.sha256((root / 'clean' / n).read_bytes()).hexdigest() == files[n] for n in names)
    except (OSError, ValueError, KeyError, TypeError):
        clean = False
    home.setProperty('PetersPlus.SwitchNative.CleanAvatars', '1' if clean else '0')
    for n in ORDER:
        home.setProperty('PetersPlus.SwitchAvatar.' + n, (base + 'clean/' if clean else FAMILY) + 'avatar-' + n.lower() + '.jpg')


class Selector(xbmcgui.WindowXMLDialog):
    def onInit(self):
        try:
            self.getControl(10).setImage(self.backdrop)
            self.getControl(11).setLabel('Currently watching: ' + self.current)
            self.setFocusId(100 + ORDER.index(self.current))
        except Exception:
            self.failed = True
            self.close()

    def onAction(self, action):
        if action.getId() in (9, 10, 92, 101):
            self.selected = None
            self.close()

    def onClick(self, control_id):
        if type(control_id) is int and 100 <= control_id < 106:
            self.selected = ORDER[control_id - 100]
            self.close()
        elif control_id == 199:
            self.selected = None
            self.close()


def choose(current, backdrop):
    dialog = Selector('PetersSwitch.xml', str(Path(__file__).parent), 'Default', '1080i')
    dialog.current = current
    dialog.backdrop = backdrop
    dialog.selected = None
    dialog.failed = False
    try:
        dialog.doModal()
        if dialog.failed:
            raise ValueError('Selector could not initialise. No switch requested.')
        return dialog.selected
    finally:
        del dialog


NATIVE_NAME = 'Custom_1196_PetersSwitch.xml'
NATIVE_016_SHA = 'd307db6a185a6b4ff8948d1d1f3e444c0a41b4144dd9942a88624aa176ab1c97'
NATIVE_SHA = '5e4917f85910ca1152082820854a1ef477c623563924c363472234fb3832ee5c'
NATIVE_READY = 'PetersPlus.SwitchNative.Ready'
NATIVE_BACKDROP = 'PetersPlus.SwitchNative.Backdrop'


def native_launch(before, backdrop):
    # No Python dialog or waiting call survives native authentication.
    if before[0] not in ADULTS + CHILDREN:
        return False
    folder = Path(xbmcvfs.translatePath(xbmcaddon.Addon(SKIN).getAddonInfo('path'))) / '1080i'
    expected = Path(xbmcvfs.translatePath('special://home/addons/' + SKIN + '/1080i/'))
    if os.path.realpath(str(folder)) != os.path.realpath(str(expected)) or folder.is_symlink():
        raise ValueError('Unexpected skin path.')
    target = folder / NATIVE_NAME
    if not target.exists() and not target.is_symlink():
        return False
    if target.is_symlink() or not target.is_file() or target.stat().st_size > 65536:
        raise ValueError('Native selector file differs from reviewed trial. No switch requested.')
    digest = hashlib.sha256(target.read_bytes()).hexdigest()
    old = digest == NATIVE_016_SHA
    if digest != NATIVE_SHA and not old:
        raise ValueError('Native selector file differs from reviewed trial. No switch requested.')
    if checked_state() != before or xbmcgui.getCurrentWindowDialogId() not in (0,-1,9999,10000):
        raise ValueError('Native state or dialog changed. No switch requested.')
    if old and before[0] in CHILDREN:
        return False
    home = xbmcgui.Window(10000)
    for child in CHILDREN:
        home.setProperty('PetersPlus.SwitchNative.' + child, '1' if child in before[3] else '0')
    home.setProperty(NATIVE_BACKDROP, backdrop)
    home.setProperty('PetersPlus.SwitchNative.Origin', before[0])
    home.setProperty(NATIVE_READY, '0.1.6' if old else '0.1.7')
    xbmc.log('[PETERS+ Switch Selector 0.1.7] Native trial launch requested; authentication handled by Kodi', xbmc.LOGINFO)
    xbmc.executebuiltin('ActivateWindow(1196)')
    return True


def route_status(master, child):
    folders=(master/'profiles'/child,master/'profiles'/child.lower())
    folder=next((x for x in folders if x.is_dir()),None)
    if folder is None:return 'not found'
    file=folder/'addon_data'/'script.skinvariables'/'nodes'/SKIN/'skinvariables-shortcut-powermenu.json'
    try:
        if any(x.is_symlink() for x in (file,*file.parents)) or not file.is_file() or file.stat().st_size>2097152:
            raise ValueError('Unknown menu')
        rows=json.loads(file.read_bytes())
        if not isinstance(rows,list):raise ValueError('Unknown menu')
        matches=[r for r in rows if isinstance(r,dict) and str(r.get('disabled','')).lower() not in ('true','1')
                 and str(r.get('label','')).strip().casefold() in ('$localize[31359]','switch user') and r.get('target','')=='']
        if len(matches)==1:
            if matches[0].get('path')=='RunScript(script.tvstreaming.switchroute,power)':return 'guarded route present'
            if matches[0].get('path')=='RunScript(script.tvstreaming.switchselector)':return 'direct selector present'
    except Exception:pass
    return 'existing route not verified'

def child_preview():
    before=checked_state()
    if before[0]!='Cricky':
        raise ValueError('Parent review requires Cricky.')
    master=Path(xbmcvfs.translatePath('special://masterprofile/'))
    if Path(xbmcvfs.translatePath('special://profile/')).resolve()!=master.resolve():
        raise ValueError('Parent review requires native master profile.')
    lines=[]
    for child in CHILDREN:
        lines.append(child+' native security: '+('PASS (configuration only)' if child in before[2] else 'REVIEW — child tile disabled'))
        lines.append(child+' Power menu: '+route_status(master,child))
        lines.append(child+' selector entry: '+('available for supervised test' if child in before[3] else 'disabled pending review'))
    if checked_state()!=before:raise ValueError('Profile state changed.')
    xbmcgui.Dialog().textviewer('PETFLIX child switching preview','\n'.join(lines)+'\n\nRead-only. Supervised native PIN and child access acceptance still required.')

def main():
    d = xbmcgui.Dialog()
    try:
        if len(sys.argv)>1:
            if sys.argv[1:]==['preview']:child_preview()
            return
        before = checked_state()
        current = before[0]
        backdrop = verify_art()
        configure_avatars()
        if native_launch(before, backdrop):
            return
        target = choose(current, backdrop)
        if target is None or target == current:
            return
        if target not in ORDER:
            raise ValueError('Unknown destination. No switch requested.')
        if target in CHILDREN or current in CHILDREN:
            d.ok(TITLE, 'The verified native family window is required for child switching. Use the native login screen.')
            return
        if checked_state() != before:
            raise ValueError('Profile or lock state changed; switch cancelled.')
        xbmc.log('[PETERS+ Switch Selector 0.1.7] Non-blocking native prompted switch requested; Python selector closed', xbmc.LOGINFO)
        xbmc.executebuiltin('LoadProfile(' + target + ',prompt)')
    except ValueError as exc:
        if type(exc) is ValueError:
            d.ok(TITLE, str(exc))
        else:
            d.ok(TITLE, 'Native state could not be verified. No additional actions requested.')
    except Exception:
        d.ok(TITLE, 'Selector or native state could not be verified. No additional actions requested.')


if __name__ == '__main__':
    main()
