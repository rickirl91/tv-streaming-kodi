"""One maintenance cycle; persistence and runtime guards supplied by caller."""
import catalogue as cat
import catalogue_maintenance as maintenance
import catalogue_pending as pending
import catalogue_discovery as discovery

def cycle(snapshot, cursor, make_client, commit, cancel, now, limit=40):
    cat.validate_snapshot(snapshot)
    scopes=[(p,k,r) for p in cat.PROVIDERS for k in ('movie','tv') for r in snapshot['regions']]
    if type(cursor) is not int or not 0<=cursor<len(scopes):
        raise ValueError('Invalid discovery cursor')
    if cancel(): return snapshot,cursor,'paused'
    new,count=maintenance.reassess(snapshot,make_client(),limit,now,cancel)
    if count:
        if cancel(): return snapshot,cursor,'paused'
        commit(snapshot,new,cursor,cursor)
        return new,cursor,'revalidated'
    if cancel(): return snapshot,cursor,'paused'
    if snapshot['pending']:
        new,count=pending.assess(snapshot,make_client(),limit,now,cancel)
        if count and not cancel():
            commit(snapshot,new,cursor,cursor)
            return new,cursor,'assessed'
        return snapshot,cursor,'paused or capacity reached'
    if len(snapshot['checked'])>=cat.MAX_CHECKED or len(snapshot['items'])>=cat.MAX_ITEMS:
        return snapshot,cursor,'capacity reached'
    new,count=discovery.discover(snapshot,make_client(),*scopes[cursor],cancel=cancel)
    if cancel(): return snapshot,cursor,'paused'
    next_cursor=(cursor+1)%len(scopes)
    commit(snapshot,new,cursor,next_cursor)
    return new,next_cursor,'discovered'
