"""Parent-controlled recovery using existing guarded transaction callback."""
import catalogue as cat
import catalogue_maintenance as maintenance
import core as c
import time
import json

def recover(root, guard, make_client, apply_checked, cancel, progress, batches=3, limit=40, deferred=None):
    if not 1<=batches<=20 or not 1<=limit<=100:
        raise ValueError('Invalid recovery budget')
    guard()
    if c.read(root,c.POLICY) is not None:
        raise ValueError('Conflicting child policy')
    deferred = set() if deferred is None else deferred
    total=0
    for _ in range(batches):
        if cancel(): break
        guard()
        raw=c.read(root,c.SNAP)
        if raw is None: raise ValueError('Saved catalogue required')
        old=cat.validate_snapshot(c.load(raw))
        new,count=maintenance.reassess(old,make_client(),limit,int(time.time()),cancel,deferred)
        if not count or cancel(): break
        guard()
        if c.read(root,c.SNAP)!=raw:
            raise ValueError('Concurrent catalogue change')
        changes={c.SNAP:json.dumps(new,ensure_ascii=False,separators=(',',':')).encode('utf-8')}
        apply_checked(root,changes,guard,{c.SNAP:c.tx.digest(raw)})
        if c.read_snapshot(root)!=new:
            raise ValueError('Recovery read-back failed')
        total+=count
        progress(total,len(cat.visible(new)))
    return total
