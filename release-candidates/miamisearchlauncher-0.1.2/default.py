"""Program-only entry point for the existing Miami Search preview."""
import runpy
import sys
from pathlib import Path
import xbmc
import xbmcaddon
import xbmcgui
import xbmcvfs

def main():
    try:
        if xbmc.getInfoLabel('System.ProfileName').strip().casefold() != 'diag':
            raise RuntimeError('Diag profile required.')
        if xbmc.Player().isPlaying():
            raise RuntimeError('Stop playback first.')
        preview = xbmcaddon.Addon('script.tvstreaming.miamisearch')
        if preview.getAddonInfo('version') not in ('0.1.1','0.1.2','0.1.3'):
            raise RuntimeError('Requires Miami Search 0.1.1–0.1.3.')
        root = Path(xbmcvfs.translatePath(preview.getAddonInfo('path')))
        entry = root / 'default.py'
        if not entry.is_file() or entry.is_symlink():
            raise RuntimeError('Miami Search script missing or unexpected.')
        args=sys.argv[1:]
        if args not in ([], ['search'], ['classic']):
            raise RuntimeError('Unexpected launcher action.')
        old_path, old_argv = sys.path[:], sys.argv[:]
        try:
            sys.path.insert(0, str(root))
            sys.argv[:] = [str(entry)] + args
            runpy.run_path(str(entry), run_name='__main__')
        finally:
            sys.path[:] = old_path
            sys.argv[:] = old_argv
    except Exception as exc:
        xbmc.log('[MiamiSearchSetup] ' + str(exc), xbmc.LOGERROR)
        xbmcgui.Dialog().ok('Miami Search Setup', str(exc))

if __name__ == '__main__':
    main()
