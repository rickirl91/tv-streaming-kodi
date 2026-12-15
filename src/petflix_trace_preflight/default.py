from pathlib import Path
import xbmc
import xbmcgui
import xbmcvfs
import checkpoint as cp
import inventory

TITLE = 'PETFLIX Trace Preflight 0.1.2'


def guard():
    cp.require(xbmc.getInfoLabel('System.ProfileName').strip().casefold() == 'cricky', 'Use idle Cricky only')
    cp.require(Path(xbmcvfs.translatePath('special://profile/')).resolve() == Path(xbmcvfs.translatePath('special://masterprofile/')).resolve(), 'Master profile path differs')
    cp.require(not xbmc.Player().isPlaying() and not xbmc.getCondVisibility('Library.IsScanning'), 'Stop playback and scans')
    cp.require(xbmc.getSkinDir() == 'skin.arctic.fuse.3' and xbmc.getCondVisibility('System.HasLocks') and not xbmc.getCondVisibility('System.IsMaster'), 'Expected AF3 and existing native locks; exit master mode')


def main():
    d = xbmcgui.Dialog()
    try:
        guard()
        home = Path(xbmcvfs.translatePath('special://home/')).resolve()
        cp.require(cp.safe(home, 'addons').resolve() == Path(xbmcvfs.translatePath('special://home/addons/')).resolve(), 'Unexpected add-on root')
        choice = d.select(TITLE, ['Prepare isolated checkpoint (no service changes)', 'Verify existing checkpoint (read only)', 'Inspect all source fingerprints (read only)', 'Verify rollback originals (read only)'])
        if choice == 0:
            if not d.yesno(TITLE, 'Create one private checkpoint in Kodi application home? No service source will be changed. Do not retry on HOLD.'):
                return
            count = cp.prepare(home, guard)
        elif choice == 1:
            count = cp.verify(home, guard)
        elif choice == 2:
            d.textviewer(TITLE, inventory.inspect(home, guard))
            return
        elif choice == 3:
            d.textviewer(TITLE, inventory.verify_rollback(home, guard))
            return
        else:
            return
        d.textviewer(TITLE, f'PASS: {count}/5 original fingerprints matched.\nPASS: exclusive lock and isolated write/replace rehearsal completed.\nPASS: five originals and receipt read back.\nNo service files changed.\nCheckpoint location: special://home/pftrace/\nPersistence across restart not yet verified by this run.\nLive service-file write and rollback permission remain untested.\nDo not switch profiles for this preflight.')
    except ValueError as exc:
        d.ok(TITLE, 'HOLD: ' + str(exc))
    except (OSError, RuntimeError) as exc:
        d.ok(TITLE, 'HOLD: ' + type(exc).__name__ + '. Preserve existing workspace.')


if __name__ == '__main__':
    main()
