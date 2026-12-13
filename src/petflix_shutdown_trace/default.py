from pathlib import Path

import xbmc
import xbmcgui
import xbmcvfs

from transaction import FINGERPRINTS, checked_path, checked_state, digest, install_or_restore
from petflix_log import LOG_LIMIT, summarize_log

TITLE = 'PETFLIX Shutdown Trace 0.1.3'
ATTEMPT = '[PETFLIX Shutdown Trace] BEGIN native Guest attempt'


def guard():
    if xbmc.getInfoLabel('System.ProfileName').strip().casefold() != 'cricky':
        raise ValueError('Run from idle Cricky')
    if Path(xbmcvfs.translatePath('special://profile/')).resolve() != Path(xbmcvfs.translatePath('special://masterprofile/')).resolve():
        raise ValueError('Cricky master profile path was not verified')
    if xbmc.Player().isPlaying() or xbmc.getCondVisibility('Library.IsScanning'):
        raise ValueError('Stop playback and library scans')
    if xbmc.getSkinDir() != 'skin.arctic.fuse.3' or not xbmc.getCondVisibility('System.HasLocks'):
        raise ValueError('Expected AF3 and existing native locks')
    if xbmc.getCondVisibility('System.IsMaster'):
        raise ValueError('Exit master mode before applying the trace')


def roots():
    home = Path(xbmcvfs.translatePath('special://home/')).resolve()
    addons = checked_path(home, 'addons')
    if addons.resolve() != Path(xbmcvfs.translatePath('special://home/addons/')).resolve():
        raise ValueError('Unexpected provider add-on root')
    data = Path(xbmcvfs.translatePath('special://profile/')).resolve()
    legacy_lock = checked_path(data, 'addon_data/script.tvstreaming.shutdowntrace/checkpoint-010/install.lock')
    if legacy_lock.exists():
        raise ValueError('Previous trace lock present. Preserve it and stop.')
    return addons, checked_path(home, 'pftrace')


def status(addons, checkpoint):
    if checked_path(checkpoint, 'install.lock').exists():
        raise ValueError('An installer operation is active or was interrupted. Preserve the checkpoint.')
    _, live, _, _ = checked_state(addons, checkpoint)
    originals = sum(digest(data) == FINGERPRINTS[name]['original'] for name, data in live.items())
    # If applied, checked_state requires a valid original checkpoint.
    return f'{originals} original, {len(live)-originals} instrumented. All five fingerprints verified.'


def show_log(dialog, previous):
    name = 'kodi.old.log' if previous else 'kodi.log'
    path = Path(xbmcvfs.translatePath('special://logpath/' + name))
    with path.open('rb') as stream:
        size = stream.seek(0, 2)
        stream.seek(max(0, size - LOG_LIMIT))
        raw = stream.read(LOG_LIMIT)
    result = summarize_log(raw, {name.split('/', 1)[0] for name in FINGERPRINTS})
    events = result['events']
    marker = next((x['time'] for x in reversed(events) if 'trace_attempt' in x['events']), None)
    rows = [name, 'Marked attempt' if marker else 'Unmarked session tail']
    if marker:
        before = {}
        for event in events:
            if event['time'] < marker and event.get('phase'):
                stage, state = event['phase'].rsplit(' ', 1)
                before[stage] = state
        active = sorted(stage for stage, state in before.items() if state == 'begin')
        rows.append('Open phases at marker: ' + (', '.join(active) or 'none captured'))
        events = [x for x in events if x['time'] >= marker]
    relevant = {'service_phase', 'trace_attempt', 'invoker_timeout', 'invoker_waiting_for_worker',
                'profile_load', 'service_stop', 'skin_unload', 'skin_end',
                'network_services_down', 'network_services_up'}
    for entry in [x for x in events if relevant.intersection(x['events'])][-55:]:
        addon = '/'.join(filter(None, (entry.get('addon'), entry.get('entry'))))
        if not addon and entry.get('addons'):
            addon = ', '.join(entry['addons'])
        phase = entry.get('phase', '')
        if entry.get('deadline_seconds'):
            phase += f" ({entry['deadline_seconds']} s)"
        rows.append(f"{entry['time'][11:]} invoker {entry.get('invoker') or '?'} | "
                    + ', '.join(entry['events']) + ' ' + phase + ' | ' + addon)
    dialog.textviewer(TITLE, '\n'.join(rows))


def main():
    dialog = xbmcgui.Dialog()
    try:
        guard()
        addons, checkpoint = roots()
        choice = dialog.select(TITLE, [
            'Inspect fingerprints and rollback',
            'Apply temporary shutdown trace',
            'Mark next native Guest attempt',
            'Inspect previous-session trace',
            'Inspect current-session trace',
            'Restore original source files',
        ])
        if choice == 0:
            dialog.ok(TITLE, status(addons, checkpoint))
        elif choice in (1, 5):
            description = 'Restore the five checkpointed original files?' if choice == 5 else 'Verify the existing short checkpoint, rehearse restoring all five original sources, and apply temporary phase markers?'
            if dialog.yesno(TITLE, description):
                changed = install_or_restore(addons, checkpoint, guard, restore=choice == 5)
                dialog.ok(TITLE, status(addons, checkpoint) + (' Restart Kodi in Cricky to load the verified files.' if changed else ' No file changes.'))
        elif choice == 2:
            _, live, _, _ = checked_state(addons, checkpoint)
            if any(digest(data) != FINGERPRINTS[name]['trace'] for name, data in live.items()):
                raise ValueError('Apply trace and restart in Cricky before marking the attempt')
            xbmc.log(ATTEMPT, xbmc.LOGINFO)
            dialog.ok(TITLE, 'Marker written. Wait for the LAN watch before selecting Guest in native Profiles.')
        elif choice in (3, 4):
            show_log(dialog, choice == 3)
    except ValueError as exc:
        dialog.ok(TITLE, 'HOLD. ' + str(exc))
    except (OSError, RuntimeError) as exc:
        dialog.ok(TITLE, 'HOLD. ' + (str(exc) if isinstance(exc, RuntimeError) and str(exc).startswith('Automatic rollback') else type(exc).__name__))


if __name__ == '__main__':
    main()
