"""Read-only PETFLIX inventory and supervised switch timeline."""
import argparse
import getpass
import json
import os
from pathlib import Path
import re
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.parse import unquote, urljoin

from petflix_kodi_lan import Client, LOGS, lan_endpoint, password_prompt, stamp
from petflix_log import summarize_log

PROFILES = ('ricky', 'christine', 'cricky', 'ross', 'ria', 'guest')
LABELS = (
    'System.BuildVersion', 'System.Memory(free)', 'System.Memory(used)',
    'System.Memory(total)', 'System.CPUUsage',
    'Window(Home).Property(TMDbHelper.ServiceStarted)',
    'Window(Home).Property(TMDbHelper.ServiceStop)',
)
ID = re.compile(r'[a-zA-Z0-9._-]{1,120}\Z')
VERSION = re.compile(r'[a-zA-Z0-9._+~-]{1,120}\Z')
NUMERIC = re.compile(r'\d+(?:\.\d+)?(?: ?(?:[kMGT]i?B|%))?\Z')



def rpc(client, method, params=None):
    response = client.call(method, params)
    if 'result' in response:
        return response['result'], None
    code = response.get('error', {}).get('code')
    return None, code if isinstance(code, int) else 'unknown'


def ids(items):
    return {entry['addonid'] for entry in items
            if isinstance(entry.get('addonid'), str) and ID.fullmatch(entry['addonid'])}


def inventory(client):
    fields = ['version', 'enabled', 'dependencies']
    sets = {}
    errors = {}
    for key, params in (
        ('installed', {'properties': fields}),
        ('services', {'type': 'xbmc.service', 'properties': fields}),
    ):
        result, error = rpc(client, 'Addons.GetAddons', params)
        if error is not None:
            errors[key] = error
        sets[key] = (result or {}).get('addons', [])
    service_ids = ids(sets['services'])
    all_ids = ids(sets['installed'])
    known_ids = all_ids | service_ids
    addons = {}
    for item in sets['installed'] + sets['services']:
        addon = item.get('addonid')
        if addon not in known_ids:
            continue
        version = item.get('version')
        deps = item.get('dependencies')
        addons[addon] = {
            'version': version if isinstance(version, str) and VERSION.fullmatch(version) else None,
            'enabled': item.get('enabled') if isinstance(item.get('enabled'), bool) else None,
            'service': (addon in service_ids) if 'services' not in errors else None,
            'dependencies': [{key: value for key, value in dep.items()
                              if (key in ('addonid', 'version') and isinstance(value, str) and ID.fullmatch(value))
                              or (key == 'optional' and isinstance(value, bool))}
                             for dep in deps if isinstance(dep, dict)] if isinstance(deps, list) else None,
        }
    return {'errors': errors, 'addons': dict(sorted(addons.items()))}


def sample(client, containers=()):
    start = time.monotonic()
    profile, profile_error = rpc(client, 'Profiles.GetCurrentProfile')
    profile = (profile or {}).get('label', '').casefold()
    gui, gui_error = rpc(client, 'GUI.GetProperties', {'properties': ['currentwindow', 'skin']})
    gui = gui or {}
    labels, label_error = rpc(client, 'XBMC.GetInfoLabels', {'labels': list(LABELS)})
    labels = labels or {}
    players, players_error = rpc(client, 'Player.GetActivePlayers')
    labels_ok = [f'Container({id_}).IsUpdating' for id_ in containers]
    widgets, widget_error = rpc(client, 'XBMC.GetInfoBooleans', {'booleans': labels_ok}) if containers else ({}, None)
    window = gui.get('currentwindow', {}).get('id')
    skin = gui.get('skin')
    if isinstance(skin, dict):
        skin = skin.get('id')
    metrics = {}
    for key in LABELS:
        value = labels.get(key, '').strip()
        if NUMERIC.fullmatch(value) or (key == 'System.BuildVersion' and VERSION.fullmatch(value)):
            metrics[key] = value
        elif key.startswith('Window(Home).'):
            metrics[key] = value.casefold() in ('true', '1') if not value or value.casefold() in ('true', 'false', '1', '0') else None
    return {
        'profile': profile if profile in PROFILES else 'other' if profile else None,
        'window': window if isinstance(window, int) else None,
        'skin': skin if isinstance(skin, str) and ID.fullmatch(skin) else None,
        'metrics': metrics,
        'observed_widgets': {key: value for key, value in (widgets or {}).items()
                             if key in labels_ok and isinstance(value, bool)},
        'players': sorted({x.get('type') for x in players or []} & {'audio', 'video', 'picture'}) if players_error is None else None,
        'rpc_ms': round((time.monotonic() - start) * 1000),
        'errors': {name: error for name, error in (
            ('profile', profile_error), ('gui', gui_error), ('labels', label_error),
            ('players', players_error), ('widgets', widget_error)) if error is not None},
    }


def session_logs(client, known_ids):
    reports = {}
    for remote in LOGS:
        name = remote.rsplit('/', 1)[-1]
        try:
            prepared, error = rpc(client, 'Files.PrepareDownload', {'path': remote})
            prepared = prepared or {}
            path = prepared.get('details', {}).get('path')
            if error is not None:
                reports[name] = {'rpc_error': error}
            elif prepared.get('protocol') != 'http' or not isinstance(path, str) or unquote(path.lstrip('/')) != 'vfs/' + remote:
                reports[name] = {'status': 'unexpected_or_unavailable_download'}
            else:
                reports[name] = summarize_log(client.request(urljoin(client.endpoint, path)), known_ids)
        except (OSError, ValueError, URLError) as exc:
            reports[name] = {'error_type': type(exc).__name__, 'http_status': getattr(exc, 'code', None)}
    return reports


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=('snapshot', 'watch'))
    parser.add_argument('--address', default='192.168.0.32')
    parser.add_argument('--port', type=int, default=8081)
    parser.add_argument('--mac-dialog', action='store_true', help='Use macOS masked input instead of Terminal')
    parser.add_argument('--seconds', type=int, default=300)
    parser.add_argument('--interval', type=float, default=2)
    parser.add_argument('--container', type=int, action='append', default=[], help='Watch a known Kodi widget container ID')
    parser.add_argument('--output', type=Path, default=Path.home() / 'Library/Application Support/PETFLIX/Audit')
    args = parser.parse_args()
    if not 10 <= args.seconds <= 900 or not 1 <= args.interval <= 30:
        parser.error('Use 10–900 seconds and a 1–30 second interval')
    if len(args.container) > 20 or any(not 1 <= item <= 99999 for item in args.container):
        parser.error('Supply at most 20 positive widget IDs')
    endpoint = lan_endpoint(args.address, args.port)
    if not args.mac_dialog and not sys.stdin.isatty():
        parser.error('Use a foreground Terminal or --mac-dialog')
    os.umask(0o077)
    args.output.mkdir(mode=0o700, parents=True, exist_ok=True)
    out = args.output.resolve() / ('petflix-' + stamp().replace(':', '-') + '.jsonl')
    origin_time = time.monotonic()
    with out.open('x', encoding='utf-8') as file:
        def emit(event, data):
            file.write(json.dumps({'time': stamp(), 'elapsed_s': round(time.monotonic() - origin_time, 3), 'event': event, 'data': data}) + '\n')
            file.flush()
            os.fsync(file.fileno())

        def emit_sample():
            started = round(time.monotonic() - origin_time, 3)
            try:
                result = sample(client, args.container)
                emit('sample', dict(result, request_started_elapsed_s=started))
                return True, None
            except (OSError, ValueError) as exc:
                status = getattr(exc, 'code', None)
                emit('connection_failure', {'error_type': type(exc).__name__, 'http_status': status,
                                            'request_started_elapsed_s': started})
                return False, status

        print('Redacted report:', out, flush=True)
        client = None
        emit('run_started', {'source': 'live_lan', 'mode': args.mode,
                             'seconds': args.seconds if args.mode == 'watch' else None})
        try:
            client = Client(password_prompt(args.address) if args.mac_dialog else getpass.getpass('Kodi HTTP password: '), endpoint)
            if rpc(client, 'JSONRPC.Ping') != ('pong', None):
                raise ValueError('Ping failed')
            emit('ping', 'pong')
            profiles, profile_error = rpc(client, 'Profiles.GetProfiles')
            names = {(item.get('label') or '').strip().casefold()
                     for item in (profiles or {}).get('profiles', [])}
            emit('native_profiles', {'known': sorted(names & set(PROFILES)), 'other': len(names - set(PROFILES)),
                                     'rpc_error': profile_error})
            state = inventory(client)
            emit('inventory', state)
            known_ids = set(state['addons'])
            emit('sample', sample(client, args.container))
            emit('logs_before', session_logs(client, known_ids))
            print('Authenticated baseline captured.', flush=True)
            if args.mode == 'watch':
                print('Watch active. Use the native Xbox PIN dialog. Do not enter a PIN in Terminal.', flush=True)
                finish = time.monotonic() + args.seconds
                reason = 'time_elapsed'
                available = True
                try:
                    while time.monotonic() < finish:
                        ok, status = emit_sample()
                        if ok != available:
                            emit('connection_restored' if ok else 'connection_lost', True)
                            available = ok
                        if status in (401, 403):
                            reason = 'authorization_lost'
                            break
                        time.sleep(max(0, min(args.interval, finish - time.monotonic())))
                except KeyboardInterrupt:
                    reason = 'operator_interrupted'
                emit('watch_ended', {'reason': reason, 'last_sample_reachable': available})
                if reason == 'time_elapsed':
                    emit('logs_after', session_logs(client, known_ids))
                    emit_sample()  # A connection may return during the post-watch log check.
                else:
                    emit('logs_after_skipped', {'reason': reason})
            emit('finished', True)
        except KeyboardInterrupt:
            emit('stopped', {'error_type': 'KeyboardInterrupt', 'http_status': None})
            return 130
        except (OSError, ValueError, RuntimeError) as exc:
            emit('stopped', {'error_type': type(exc).__name__, 'http_status': getattr(exc, 'code', None)})
            print('Audit stopped. See the redacted report for status.', file=sys.stderr)
            return 1
        finally:
            if client:
                client.authorization = None
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
