"""Read-only evidence for a controller-driven cold Guest attempt."""
import re
import xml.etree.ElementTree as ET

from petflix_log import HEADER, LOG_LIMIT, summarize_log

FAMILY = ('Cricky', 'Ricky', 'Christine', 'Guest', 'Ross', 'Ria')
TILE = re.compile(r'^LoadProfile\(\s*([^,()]+?)\s*,\s*prompt\s*\)$', re.I)
STAGES = {
    'kodi_start': r'^Starting Kodi\b',
    'selector_open': r'^(?:-{2,}\s*)?Window Init\s*\(\s*(?:[^()]*[/\\])?LoginScreen\.xml\s*\)',
    'selector_close': r'^(?:-{2,}\s*)?Window Deinit\s*\(\s*(?:[^()]*[/\\])?LoginScreen\.xml\s*\)',
    'numeric_dialog_open': r'^(?:-{2,}\s*)?Window Init\s*\(\s*(?:[^()]*[/\\])?DialogNumeric\.xml\s*\)',
    'numeric_dialog_close': r'^(?:-{2,}\s*)?Window Deinit\s*\(\s*(?:[^()]*[/\\])?DialogNumeric\.xml\s*\)',
    'skin_startup_open': r'^(?:-{2,}\s*)?Window Init\s*\(\s*(?:[^()]*[/\\])?Startup\.xml\s*\)',
    'home_open': r'^(?:-{2,}\s*)?Window Init\s*\(\s*(?:[^()]*[/\\])?Home\.xml\s*\)',
    'database_init': r'^(?:CDatabaseManager(?:::Initialize)?\b.*(?:initializ|updat)|Running database version\b)',
    'webserver_stop_start': r'^CWebServer\[\d+\]:\s*Stopping\b|^CWebServer::Stop\s*(?::|\b)',
    'webserver_start': r'^CWebServer\[\d+\]:\s*Started\b',
    'webserver_stop_end': r'^CWebServer\[\d+\]:\s*(?:Stopped|stopped)\b',
    'guest_settings_failure': r'^CProfileManager:\s*unable to load settings for profile "Guest"\s*$',
    'guest_language_failure': r'^Unable to load language for profile "Guest"\s*$',
}
STAGES = tuple((name, re.compile(pattern, re.I)) for name, pattern in STAGES.items())
DETAILS = {'invoker_timeout', 'invoker_abort_requested', 'invoker_waiting_for_worker',
           'network_services_down', 'network_services_up', 'database_lock',
           'database_failure', 'skin_unload', 'skin_end', 'service_start', 'service_stop'}


def selector_status(data):
    root = ET.fromstring(data)
    if root.tag != 'window':
        raise ValueError('Unsupported login XML')
    native_container = any(e.get('id') == '52' for e in root.iter('control'))
    prompted = {name: 0 for name in FAMILY}
    other_guest_routes = 0
    for node in root.iter('onclick'):
        command = (node.text or '').strip()
        match = TILE.fullmatch(command)
        if match and match[1] in prompted:
            prompted[match[1]] += 1
        elif re.search(r'\bGuest\b', command, re.I):
            other_guest_routes += 1
    return {'native_list_present': native_container, 'prompted_tiles': prompted,
            'other_guest_routes': other_guest_routes}


def summarize_cold(raw, known, truncated=False):
    if len(raw) > LOG_LIMIT:
        raw = raw[-LOG_LIMIT:]
        truncated = True
    summary = summarize_log(raw, known)
    stages = []
    seen = 0
    for line in raw.decode('utf-8', 'replace').splitlines():
        header = HEADER.match(line)
        if not header:
            continue
        for name, matcher in STAGES:
            if matcher.search(line[header.end():].strip()):
                seen += 1
                stages.append({'time': header['time'], 'stage': name})
    return {'startup_header_seen': any(e['stage'] == 'kodi_start' for e in stages),
            'tail_limited': truncated, 'parsed_headers': summary['parsed_headers'],
            'stages_limited': seen > 64, 'stages': stages[:32] + stages[-32:] if seen > 64 else stages,
            'shutdown_events': [e for e in summary['events'] if DETAILS.intersection(e['events'])][-24:]}


def render(report):
    rows = [report['log'], 'Cold startup evidence',
            'Parsed headers: %d | startup header seen: %s | tail limited: %s' % (report['parsed_headers'], report['startup_header_seen'], report['tail_limited'])]
    selector = report.get('selector')
    if selector:
        rows.append('Installed selector: Guest prompted tile count %d | other Guest click routes %d | native list declared: %s' %
                    (selector['prompted_tiles']['Guest'], selector['other_guest_routes'], selector['native_list_present']))
    else:
        rows.append('Installed selector XML unavailable')
    rows.extend(e['time'][11:] + ' ' + e['stage'] for e in report['stages'])
    if report['stages_limited']:
        rows.append('Showing first and last 32 milestones')
    rows.append('Recent service and teardown events:')
    for event in report['shutdown_events']:
        detail = event['addon'] if 'addon' in event else ', '.join(event['addons'])
        rows.append(event['time'][11:] + ' ' + ', '.join(event['events']) + (' | ' + detail if detail else ''))
    rows.append('Dialog close does not prove PIN acceptance. Home open does not prove Guest identity or controller response. Compare with the observed console sequence.')
    return '\n'.join(rows)
