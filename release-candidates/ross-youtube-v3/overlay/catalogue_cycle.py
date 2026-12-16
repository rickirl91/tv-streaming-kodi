"""Bounded maintenance step; caller owns durable cursor and guarded commits."""
import catalogue as cat
import catalogue_maintenance as maintenance
import catalogue_pending as pending
import catalogue_discovery as discovery

def cycle(snapshot, cursor, make_client, commit, cancel, now, limit=40):
    cat.validate_snapshot(snapshot)
    scopes=[(p,k,r) for p in cat.PROVIDERS for k in ('movie','tv') for r in snapshot['regions']]
    # Three refresh slots, one pending assessment, one discovery slot.
    if type(cursor) is int:
        cursor={'scope':cursor,'page':1,'phase':0}
    if not isinstance(cursor,dict) or set(cursor)!={'scope','page','phase'}:
        raise ValueError('Invalid maintenance cursor')
    if any(type(v) is not int for v in cursor.values()) or not (0<=cursor['scope']<len(scopes) and 1<=cursor['page']<=cat.MAX_PAGE and 0<=cursor['phase']<5):
        raise ValueError('Invalid maintenance cursor')
    if cancel(): return snapshot,cursor,'paused'
    nxt=dict(cursor)
    nxt['phase']=(cursor['phase']+1)%5
    new=snapshot
    status='idle'
    if cursor['phase']<3:
        new,count=maintenance.reassess(snapshot,make_client(),limit,now,cancel)
        status='revalidated' if count else 'no completed reassessments'
    elif cursor['phase']==3:
        if snapshot['pending']:
            new,count=pending.assess(snapshot,make_client(),limit,now,cancel)
            status='assessed' if count else 'no completed pending assessments'
    elif len(snapshot['checked'])<cat.MAX_CHECKED and len(snapshot['items'])<cat.MAX_ITEMS and len(snapshot['pending'])<cat.MAX_PENDING:
        new,count=discovery.discover(snapshot,make_client(),*scopes[cursor['scope']],page=cursor['page'],cancel=cancel)
        nxt['scope']=(cursor['scope']+1)%len(scopes)
        if nxt['scope']==0:nxt['page']=cursor['page']%min(5,cat.MAX_PAGE)+1
        status='discovered'
    else:
        status='capacity reached'
    if cancel():return snapshot,cursor,'paused'
    commit(snapshot,new,cursor,nxt)
    return new,nxt,status
