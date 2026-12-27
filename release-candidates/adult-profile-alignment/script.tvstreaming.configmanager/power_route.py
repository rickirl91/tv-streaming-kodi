"""Pure saved-menu inspection; no Kodi calls or writes."""
import json

DIRECT = 'runscript(script.tvstreaming.switchselector)'
ROUTE = 'runscript(script.tvstreaming.switchroute,power)'
NATIVE = ('activatewindow(1195)', 'activatewindow(1195,return)')
LABELS = ('switch user', '$localize[31359]')

def inspect(raw):
    if not isinstance(raw, bytes) or len(raw) > 2 * 1024 * 1024:
        return 'HOLD: unavailable menu'
    try:
        rows = json.loads(raw)
    except (ValueError, UnicodeError):
        return 'HOLD: invalid JSON'
    if not isinstance(rows, list) or len(rows) > 500 or not all(isinstance(r, dict) for r in rows):
        return 'HOLD: unexpected menu format'
    matches = [r for r in rows if str(r.get('label', '')).strip().casefold() in LABELS]
    if len(matches) != 1:
        return 'HOLD: missing or ambiguous switch row'
    row = matches[0]
    if str(row.get('disabled', '')).lower() in ('true', '1') or row.get('target'):
        return 'HOLD: disabled or targeted switch row'
    action = str(row.get('path', '')).strip().lower().replace(' ', '')
    if action == DIRECT:
        return 'Direct selector'
    if action == ROUTE:
        return 'Cricky-only launcher'
    if action in NATIVE:
        return 'AF3 selector'
    if action == 'activatewindow(1196)':
        return 'Native trial: adult only'
    return 'HOLD: unreviewed action'

def plan(raw, profile):
    """Return original and proposed bytes; caller must verify live route and locks.
    Never change child or reference profiles, or native trial actions.
    """
    if profile not in ('Ricky', 'Christine', 'Guest'):
        raise ValueError('Protected profile')
    status = inspect(raw)
    if status == 'Direct selector':
        return raw, raw
    if status not in ('AF3 selector', 'Cricky-only launcher'):
        raise ValueError('Unsupported route')
    rows = json.loads(raw)
    # Reject competing selector actions, even if they use a different label.
    def route(row):
        return str(row.get('path', '')).strip().lower().replace(' ', '')
    known = (DIRECT, ROUTE, *NATIVE, 'activatewindow(1196)')
    if sum(route(row) in known for row in rows) != 1:
        raise ValueError('Competing selector actions')
    for row in rows:
        if str(row.get('label', '')).strip().casefold() in LABELS:
            row['path'] = 'RunScript(script.tvstreaming.switchselector)'
    proposed = (json.dumps(rows, ensure_ascii=False, indent=2) + '\n').encode('utf-8')
    if inspect(proposed) != 'Direct selector':
        raise ValueError('Verification failed')
    return raw, proposed

def restore(current, original, proposed, profile):
    """Return exact original bytes only if the planned edit is still present."""
    if plan(original, profile) != (original, proposed):
        raise ValueError('Invalid rollback checkpoint')
    if current not in (original, proposed):
        raise ValueError('Menu changed since repair')
    return original
