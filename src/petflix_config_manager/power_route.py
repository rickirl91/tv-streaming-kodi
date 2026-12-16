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
