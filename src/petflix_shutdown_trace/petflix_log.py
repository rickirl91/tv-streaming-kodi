"""Fixed-label Kodi log classification for laptop and Xbox."""
from collections import Counter
import re

HEADER = re.compile(
    r'^\ufeff?(?P<time>\d{4}-\d\d-\d\d[ T]\d\d:\d\d:\d\d(?:\.\d{1,6})?)'
    r'\s+(?:T:\s*(?P<thread>\d+)\s+)?(?:\([^\r\n]*?\)\s+)?'
    r'(?:debug|trace|info|notice|warning|error|fatal|severe|critical)(?:\s+<[^>\r\n]*>)?\s*:', re.I,
)
EVENTS = {
    'invoker_timeout': r'(?:cpythoninvoker.*(?:timeout|timed out|(?:didn.t|did not) stop in \d+ seconds)|python.*(?:shutdown|stop|abort|terminate).*(?:timeout|timed out))',
    'invoker_waiting_for_worker': r'\bcpythoninvoker.*waiting on thread\b',
    'invoker_abort_requested': r'\bcpythoninvoker.*trigger monitor abort request\b',
    'guest_attempt_marker': r'\[PETFLIX Guest Diagnostic\] BEGIN supervised Guest attempt',
    'invoker_start': r'initializing python engine|cpythoninvoker.*(?:executing|starting)|python invoker.*starting',
    'invoker_stop': r'cpythoninvoker.*(?:aborted|stopped|finished|ended|releasing|termination took|successfully run)|python invoker.*stopped',
    'profile_load': r'\b(?:loadprofile|loadmasterprofile|load profile|loading profile|switching profile)\b',
    'profile_settings_failure': r'\bunable to (?:load settings|initialize databases) for profile\b',
    'managed_stop_ack': r'\bPETFLIX[^:\r\n]*(?::|\])?\s+ACK preparation\b',
    'native_dispatch_marker': r'\bnative prompted Guest switch requested\b',
    'skin_start': r'\b(?:loading skin|load skin from)\b',
    'skin_end': r'\bskin loaded\b',
    'skin_unload': r'\b(?:unloading old skin|unloaded skin)\b',
    'service_start': r'\bstart(?:ing|ed)? service\b|\bCServiceAddonManager: starting\b',
    'service_stop': r'\b(?:stopping service|service stopped|shutdown service)\b|\bCServiceAddonManager: stopping\b',
    'network_services_down': r'\b(?:stopping network services|services_down)\b',
    'network_services_up': r'\b(?:starting network services|services_up)\b',
    'network_failure': r'(?:ccurlfile|curl error|connection|network|https?).*(?:timed out|timeout|could not resolve|connection refused|failed to connect)',
    'database_lock': r'\b(?:database (?:is )?locked|sqlite_busy|sqlite_locked|database is busy)\b',
    'database_failure': r'\b(?:database disk image is malformed|sqlite_corrupt|sqlite_ioerr)\b',
    'directory_failure': r'(?:getdirectory.*(?:error|failed)|error getting directory)',
    'python_error': r'python callback/script returned the following error|python exception|python error',
}
EVENTS = tuple((name, re.compile(pattern, re.I)) for name, pattern in EVENTS.items())
ADDON_REF = re.compile(r'(?<![\w.])[a-zA-Z0-9_]+(?:\.[a-zA-Z0-9_-]+){2,}(?![\w.])')
INVOKER = re.compile(r'\bcpythoninvoker\(\s*(\d+)\s*,\s*([^\r\n]{1,2048}?)\):', re.I)
ENTRY = re.compile(r'(?:[a-zA-Z0-9_-]+/){0,8}[a-zA-Z0-9_-]+\.py\Z')
DEADLINE = re.compile(r"\bscript (?:didn't|did not) stop in (\d{1,3}) seconds\b", re.I)
PHASE = re.compile(r'^\[PETFLIX Service Phase\] (helper-(?:details-start|monitor)|movies-(?:service|monitor|local-server-stop)|youtube-(?:player-cleanup|http-stop|provider-teardown|context-teardown)|embuary-(?:tags|data-cleanup|monitor)) (begin|returned)$')
TRACE_MARK = '[PETFLIX Shutdown Trace] BEGIN native Guest attempt'
LOG_LIMIT = 4 * 1024 * 1024


def entry_point(source, known_ids):
    # Attribute only paths rooted within a recognized add-on. Never emit absolute
    # paths, query strings, media URLs or names from outside the add-on tree.
    parts = source.replace(chr(92), '/').split('/')
    for i, part in enumerate(parts[:-1]):
        if part in known_ids:
            relative = '/'.join(parts[i + 1:])
            if ENTRY.fullmatch(relative) and len(relative) <= 120:
                return {'addon': part, 'entry': relative}
    return None


def summarize_log(raw, known_ids, after_marker=False):
    # Extract only fixed category names, timestamp headers and exact installed IDs.
    # A worker label is local to this log. T: is the emitting thread, not an invoker ID.
    events = []
    workers = {}
    invokers = {}
    parsed = 0
    totals = Counter()
    lines = raw[-LOG_LIMIT:].decode('utf-8', 'replace').splitlines()
    scope = 'Unmarked session tail'
    if after_marker:
        markers = [i for i, line in enumerate(lines) if HEADER.match(line)
                   and '[PETFLIX Guest Diagnostic] BEGIN supervised Guest attempt' in line]
        if markers:
            lines = lines[markers[-1]:]
            scope = 'Latest supervised Guest marker'
    for line in lines:
        match = HEADER.match(line)
        if not match:
            continue
        parsed += 1
        message = line[match.end():]
        kinds = [name for name, regex in EVENTS if regex.search(message)]
        phase = PHASE.fullmatch(message.strip())
        if phase:
            kinds.append('service_phase')
        if message.strip() == TRACE_MARK:
            kinds.append('trace_attempt')
        if not kinds:
            continue
        thread = match['thread']
        logger = workers.setdefault(thread, len(workers) + 1) if thread else None
        totals.update(kinds)
        invocation = INVOKER.search(message)
        invoker = invokers.setdefault(invocation[1], len(invokers) + 1) if invocation else None
        event = {'invoker': invoker, 'time': match['time'], 'logger_thread': logger,
                 'events': kinds, 'addons': sorted(set(ADDON_REF.findall(message)) & known_ids)}
        if phase:
            event['phase'] = ' '.join(phase.groups())
        if invocation:
            entry = entry_point(invocation[2], known_ids)
            if entry:
                event.update(entry)
            deadline = DEADLINE.search(message, invocation.end())
            if deadline and 1 <= int(deadline[1]) <= 300:
                event['deadline_seconds'] = int(deadline[1])
        events.append(event)
    return {'scope': scope, 'bytes': len(raw), 'tail_limited': len(raw) > LOG_LIMIT,
            'parsed_headers': parsed, 'counts': dict(totals), 'events': events[-400:],
            'events_limited': len(events) > 400}
