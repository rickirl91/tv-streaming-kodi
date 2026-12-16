"""One guarded idle maintenance step; no autonomous service registration."""
import catalogue_cycle as cycle
import catalogue_cursor as cursor
import catalogue as cat
import core as c
import json

def step(root, cursor_path, guard, make_client, apply_checked, cancel, now, limit=40):
    def safe():
        if cancel():raise RuntimeError('Maintenance paused')
        guard()
    safe()
    if c.read(root,c.POLICY) is not None:
        raise ValueError('Conflicting child policy')
    raw=c.read(root,c.SNAP)
    if raw is None:raise ValueError('Saved catalogue required')
    snapshot=cat.validate_snapshot(c.load(raw))
    current=cursor.load(cursor_path)
    def commit(old,new,previous,next_cursor):
        def save():
            safe()
            if c.read(root,c.SNAP)!=raw:raise ValueError('Concurrent catalogue change')
            if new['regions']!=old['regions'] or new['blocked']!=old['blocked'] or new['favourites']!=old['favourites'] or not set(new['approved'])<=set(old['approved']):
                raise ValueError('Unexpected parental configuration change')
            cat.validate_snapshot(new)
            if new!=old:
                apply_checked(root,{c.SNAP:json.dumps(new,ensure_ascii=False,separators=(',',':')).encode('utf-8')},safe,{c.SNAP:c.tx.digest(raw)})
                if c.read_snapshot(root)!=new:raise ValueError('Maintenance read-back failed')
        cursor.advance(cursor_path,previous,next_cursor,safe,save)
    return cycle.cycle(snapshot,current,make_client,commit,cancel,now,limit)
