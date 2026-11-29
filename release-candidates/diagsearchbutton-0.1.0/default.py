"""Explicit opt-in patch, native search and byte-exact guarded rollback."""
import os
import sys
import tempfile
from pathlib import Path
import xbmc
import xbmcaddon
import xbmcgui
import xbmcvfs
import core

DIALOG = xbmcgui.Dialog()
TITLE = 'Diag Search Button (RC)'


def require_profile():
    if xbmc.getInfoLabel('System.ProfileName').strip().casefold() != 'diag':
        raise RuntimeError('Diag profile required. Nothing changed.')


def require_idle_skin():
    require_profile()
    if xbmc.Player().isPlaying():
        raise RuntimeError('Stop playback first.')
    if xbmc.getSkinDir() != core.SKIN_ID:
        raise RuntimeError('Switch to Arctic Fuse 3 first.')
    skin = xbmcaddon.Addon(core.SKIN_ID)
    if skin.getAddonInfo('version') != core.SKIN_VERSION:
        raise RuntimeError('Unsupported Arctic Fuse 3 version. Nothing changed.')
    path = Path(xbmcvfs.translatePath(skin.getAddonInfo('path'))) / '1080i' / 'Includes_Home.xml'
    if path.is_symlink() or not path.is_file():
        raise RuntimeError('Unexpected skin file.')
    return path


def backup_path():
    return (Path(xbmcvfs.translatePath('special://profile/')) / 'addon_data'
            / core.ADDON_ID / 'backups' / ('Includes_Home-' + core.SKIN_VERSION + '.xml'))


def atomic_write(path, data, expected=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix='.diagsearchbutton-', suffix='.tmp', dir=str(path.parent))
    try:
        with os.fdopen(fd, 'wb') as out:
            out.write(data)
            out.flush()
            os.fsync(out.fileno())
        if Path(tmp).read_bytes() != data:
            raise RuntimeError('Temporary file verification failed.')
        if expected is not None and path.read_bytes() != expected:
            raise RuntimeError('File changed during confirmation. Nothing overwritten.')
        os.replace(tmp, path)
        if path.read_bytes() != data:
            raise RuntimeError('Saved file verification failed.')
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def apply():
    path = require_idle_skin()
    old = path.read_bytes()
    backup = backup_path()
    if core.MARKER.encode('ascii') in old:
        if backup.is_file() and core.patch(backup.read_bytes()) == old:
            DIALOG.ok(TITLE, 'Already applied. Fully restart Kodi if needed.')
            return
        raise RuntimeError('An unknown or modified Search patch exists. Nothing changed.')
    if xbmcaddon.Addon(core.SEARCH_ID).getAddonInfo('version') != '0.1.0':
        raise RuntimeError('Install Diag Search 0.1.0 first.')
    new = core.patch(old)
    if backup.exists() and backup.read_bytes() != old:
        raise RuntimeError('An earlier backup differs from the installed file. Nothing changed.')
    if not DIALOG.yesno(TITLE, 'Apply the diag-only Search route? This edits the shared skin XML but leaves the original route for all other profiles. Exact backup and restart required.'):
        return
    if require_idle_skin() != path or path.read_bytes() != old:
        raise RuntimeError('Skin or profile changed. Nothing changed.')
    if not backup.exists():
        atomic_write(backup, old)
    if backup.read_bytes() != old:
        raise RuntimeError('Backup verification failed.')
    atomic_write(path, new, expected=old)
    DIALOG.ok(TITLE, 'Diag Search button applied. Fully quit and restart Kodi. Keep this add-on installed until you restore the original action.')


def restore():
    path = require_idle_skin()
    current = path.read_bytes()
    if core.MARKER.encode('ascii') not in current:
        DIALOG.ok(TITLE, 'No Safe Search patch detected. Nothing changed.')
        return
    backup = backup_path()
    if not backup.is_file():
        raise RuntimeError('Verified original backup not found. Nothing changed.')
    original = backup.read_bytes()
    if core.patch(original) != current:
        raise RuntimeError('Skin file has other edits. Refusing to overwrite them.')
    if not DIALOG.yesno(TITLE, 'Restore the exact original Search skin file? Fully restart Kodi afterwards.'):
        return
    if require_idle_skin() != path or backup.read_bytes() != original:
        raise RuntimeError('Skin, profile or backup changed. Nothing changed.')
    atomic_write(path, original, expected=current)
    DIALOG.ok(TITLE, 'Original skin file restored exactly. Fully quit and restart Kodi.')


def main():
    try:
        require_profile()
        if len(sys.argv) > 1:
            raise RuntimeError('Use the explicit Apply/Restore menu.')
        choice = DIALOG.select(TITLE, ['Apply diag-only Search button', 'Restore exact original Search button', 'Check status (read only)'])
        if choice == 0:
            apply()
        elif choice == 1:
            restore()
        elif choice == 2:
            path = require_idle_skin()
            current = path.read_bytes()
            backup = backup_path()
            if backup.is_file() and core.MARKER.encode() in current and core.patch(backup.read_bytes()) == current:
                DIALOG.ok(TITLE, 'Verified diag patch installed. Restart required after Apply.')
            elif core.MARKER.encode() not in current:
                core.patch(current)
                DIALOG.ok(TITLE, 'Original upstream file verified. Not patched.')
            else:
                raise RuntimeError('Unexpected patch or missing backup. No changes.')
    except Exception as exc:
        xbmc.log('[Diag Search Button] ' + str(exc), xbmc.LOGERROR)
        DIALOG.ok(TITLE, str(exc))

if __name__ == '__main__':
    main()
