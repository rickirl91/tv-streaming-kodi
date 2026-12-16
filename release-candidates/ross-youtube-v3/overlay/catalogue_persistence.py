"""Reuse existing transaction machinery without regenerating skin configuration."""
import json
import catalogue as cat
import core as c

def save(root, old, new, guard):
    guard()
    cat.validate_snapshot(old)
    cat.validate_snapshot(new)
    if old['version']!=4 or new['version']!=4:
        raise ValueError('Version 4 required')
    if new['regions']!=old['regions'] or new['blocked']!=old['blocked'] or new['favourites']!=old['favourites']:
        raise ValueError('Unexpected parental configuration change')
    if not set(new['approved'])<=set(old['approved']):
        raise ValueError('Unexpected parental approval')
    if c.read(root,c.POLICY) is not None:
        raise ValueError('Conflicting child policy')
    raw=c.read(root,c.SNAP)
    if raw is None or c.load(raw)!=old:
        raise ValueError('Catalogue changed; retry from current snapshot')
    if old==new:
        return
    changes={c.SNAP:json.dumps(new,ensure_ascii=False,separators=(',',':')).encode('utf-8')}
    expected={c.SNAP:c.tx.digest(raw)}
    guard()
    c.apply_ross(root,changes,guard,expected)
    if c.read_snapshot(root)!=new:
        raise ValueError('Catalogue read-back failed')
