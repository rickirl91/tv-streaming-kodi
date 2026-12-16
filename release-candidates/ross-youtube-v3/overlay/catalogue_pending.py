"""Bounded assessment of discovery candidates."""
import copy
import time
import catalogue as cat

def assess(snapshot,client,limit=40,now=None,cancel=lambda:False):
    cat.validate_snapshot(snapshot)
    now=int(time.time()) if now is None else now
    if snapshot['version']!=4 or now<snapshot['updated'] or not 1<=limit<=100:
        raise ValueError('Invalid assessment scope')
    result=copy.deepcopy(snapshot)
    count=0
    for k in snapshot['pending'][:limit]:
        if cancel() or len(result['checked'])>=cat.MAX_CHECKED or len(result['items'])>=cat.MAX_ITEMS:
            break
        kind,ident=k.split(':')
        d=client.get(kind+'/'+ident,{'language':'en-IE','append_to_response':('release_dates' if kind=='movie' else 'content_ratings')+',watch/providers'})
        if not isinstance(d,dict) or d.get('id')!=int(ident):
            raise ValueError('Incomplete metadata response')
        item=cat.detail_item(kind,int(ident),d,result['regions'])
        if item is not None:
            result['items'].append(item)
        result['checked'][k]=now
        count+=1
    if count:
        result['pending']=result['pending'][count:]
        result['updated']=now
    return cat.validate_snapshot(result),count
