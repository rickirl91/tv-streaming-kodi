"""One-shot guest-transition inspection for Kodi consoles."""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import tempfile
import xml.etree.ElementTree as ET

import xbmc
import xbmcaddon
import xbmcgui
import xbmcvfs

import cold
from petflix_log import LOG_LIMIT, summarize_log

TITLE = 'PETFLIX Guest Diagnostic 0.1.3'
MARK = '[PETFLIX Guest Diagnostic] BEGIN supervised Guest attempt'
KNOWN = {'plugin.video.themoviedb.helper', 'script.skinvariables', 'skin.arctic.fuse.3',
         'script.trakt', 'script.tvstreaming.autorefresh', 'script.tvstreaming.managedswitch'}


def allowed():
    return (xbmc.getInfoLabel('System.ProfileName').strip().casefold() == 'cricky'
            and not xbmc.Player().isPlaying())


def collect(previous, cold_start=False):
    known = set(KNOWN)
    reply = json.loads(xbmc.executeJSONRPC('{"jsonrpc":"2.0","id":1,"method":"Addons.GetAddons"}'))
    known.update(item['addonid'] for item in reply.get('result', {}).get('addons', [])
                 if isinstance(item.get('addonid'), str))
    name = 'kodi.old.log' if previous else 'kodi.log'
    path = Path(xbmcvfs.translatePath('special://logpath/')) / name
    with path.open('rb') as stream:
        size = stream.seek(0, 2)
        stream.seek(max(0, size - LOG_LIMIT))
        raw = stream.read(LOG_LIMIT)
        redacted = cold.summarize_cold(raw, known, size > LOG_LIMIT) if cold_start else summarize_log(raw, known, after_marker=True)
    redacted.update(log=name, bytes=size, tail_limited=size > LOG_LIMIT)
    if cold_start:
        try:
            skin = xbmcaddon.Addon('skin.arctic.fuse.3')
            login = Path(xbmcvfs.translatePath(skin.getAddonInfo('path'))) / '1080i' / 'LoginScreen.xml'
            with login.open('rb') as stream:
                redacted['selector'] = cold.selector_status(stream.read(512 * 1024))
        except (OSError, RuntimeError, ValueError, ET.ParseError):
            redacted['selector'] = None
    return redacted


def display(report, shutdown_only=False):
    rows = [report['log'], report['scope'], 'Parsed log headers: ' + str(report['parsed_headers'])]
    rows.extend(f'{name}: {count}' for name, count in sorted(report['counts'].items()))
    events = report['events']
    if shutdown_only:
        shutdown = {'invoker_timeout', 'invoker_waiting_for_worker', 'invoker_abort_requested',
                    'service_stop', 'network_services_down', 'profile_settings_failure'}
        events = [event for event in events if shutdown.intersection(event['events'])]
    for event in events[-24:]:
        detail = event['addon'] + '/' + event['entry'] if 'entry' in event else ', '.join(event['addons'])
        deadline = f" ({event['deadline_seconds']} s deadline)" if 'deadline_seconds' in event else ''
        rows.append(f"{event['time'][11:]} invoker {event['invoker'] or '?'}: "
                    + ', '.join(event['events']) + deadline + (' | ' + detail if detail else ''))
    return '\n'.join(rows)


def save(report):
    folder = Path(xbmcvfs.translatePath(
        'special://profile/addon_data/script.tvstreaming.guestdiagnostic/reports/'))
    folder.mkdir(parents=True, exist_ok=True)
    final = folder / ('guest-' + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ') + '.json')
    try:
        # Keep the temporary file on the same filesystem for atomic replacement.
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=folder, delete=False) as stream:
            temporary = Path(stream.name)
            json.dump(report, stream, indent=2)
        if not allowed():
            raise ValueError('Profile changed before saving')
        os.replace(temporary, final)
    finally:
        if 'temporary' in locals():
            temporary.unlink(missing_ok=True)
    return final.name


def main():
    dialog = xbmcgui.Dialog()
    if not allowed():
        dialog.ok(TITLE, 'Use only in idle Cricky.')
        return
    choice = dialog.select(TITLE, [
        'Inspect previous-session shutdown invokers', 'Inspect current-session log',
        'Mark next native Guest attempt', 'Save previous-session report (redacted JSON)',
        'Save current-session report (redacted JSON)',
        'Inspect previous cold startup', 'Inspect current cold startup',
        'Save previous cold startup report (redacted JSON)',
    ])
    if choice == 2 and allowed():
        xbmc.log(MARK, xbmc.LOGINFO)
        return
    if choice not in (0, 1, 3, 4, 5, 6, 7):
        return
    try:
        report = collect(choice in (0, 3, 5, 7), cold_start=choice in (5, 6, 7))
        if not allowed():
            return
        if choice in (3, 4, 7):
            dialog.ok(TITLE, 'Saved under the diagnostic add-on’s profile reports: ' + save(report))
        elif choice in (5, 6):
            dialog.textviewer(TITLE, cold.render(report))
        else:
            dialog.textviewer(TITLE, display(report, shutdown_only=choice == 0))
    except (OSError, ValueError, RuntimeError):
        dialog.ok(TITLE, 'The selected report was unavailable.')


if __name__ == '__main__':
    main()
