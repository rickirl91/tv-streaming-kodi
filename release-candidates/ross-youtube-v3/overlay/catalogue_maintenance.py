"""Pure catalogue maintenance; caller owns guarded persistence and scheduling."""
import copy
import time
import catalogue as cat

def reassess(snapshot, client, limit=40, now=None, cancel=lambda: False, deferred=None):
    cat.validate_snapshot(snapshot)
    if snapshot['version'] != 4:
        raise ValueError('Version 4 required')
    now = int(time.time()) if now is None else now
    if now < snapshot['updated'] or not 1 <= limit <= 100:
        raise ValueError('Invalid maintenance clock or batch size')
    result = copy.deepcopy(snapshot)
    items = {x['key']: x for x in result['items']}
    due = sorted((k for k,t in result['checked'].items()
                  if now-t >= 5*86400),
                 key=lambda k: (result['checked'][k], k))
    deferred = set() if deferred is None else deferred
    due = [k for k in due if k not in deferred]
    completed = 0
    for k in due[:limit]:
        if cancel():
            break
        kind, ident = k.split(':')
        try:
            details = client.get(kind+'/'+ident, {
                'language':'en-IE',
                'append_to_response': ('release_dates' if kind=='movie'
                                       else 'content_ratings')+',watch/providers'})
        except ValueError as exc:
            if str(exc) == 'TMDb request failed (HTTP 404); previous catalogue retained':
                details = None
            elif str(exc) in ('TMDb request failed (HTTP 429); previous catalogue retained','TMDb request failed (HTTP 401); previous catalogue retained','TMDb request failed (HTTP 403); previous catalogue retained'):
                raise
            elif cancel():
                break
            else:
                deferred.add(k)
                continue
        if details is None:
            item = None
        else:
            if not isinstance(details, dict) or details.get('id') != int(ident):
                raise ValueError('Incomplete reassessment response')
            item = cat.detail_item(kind, int(ident), details, result['regions'])
        if item is None:
            items.pop(k, None)
        else:
            if k not in items and len(items) >= cat.MAX_ITEMS:
                raise ValueError('Catalogue capacity reached')
            items[k] = item
        if item is None or item['grade'] != 'unrated':
            if k in result['approved']:
                result['approved'].remove(k)
        result['checked'][k] = now
        completed += 1
    if completed:
        result['updated'] = now
        result['items'] = list(items.values())
    return cat.validate_snapshot(result), completed
