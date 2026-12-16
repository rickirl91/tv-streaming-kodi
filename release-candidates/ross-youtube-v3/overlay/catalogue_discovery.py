"""Discover recent titles without resetting existing assessments."""
import copy
import datetime as dt
import catalogue as cat

def discover(snapshot, client, provider, kind, region, page=1, cancel=lambda:False):
    cat.validate_snapshot(snapshot)
    if snapshot['version'] != 4 or provider not in cat.PROVIDERS or kind not in ('movie','tv') or region not in snapshot['regions'] or not 1 <= page <= cat.MAX_PAGE:
        raise ValueError('Invalid discovery scope')
    result=copy.deepcopy(snapshot)
    if cancel():
        return result,0
    _,ids=cat.PROVIDERS[provider]
    date_field='primary_release_date' if kind=='movie' else 'first_air_date'
    data=client.get('discover/'+kind,{
        'language':'en-IE','watch_region':region,
        'with_watch_providers':'|'.join(map(str,ids)),
        'with_watch_monetization_types':'|'.join(cat.MONETIZATION),
        'include_adult':'false','sort_by':date_field+'.desc',
        date_field+'.lte':dt.date.today().isoformat(),
        'with_genres':'|'.join(map(str,sorted(cat.GENRES[kind]))),
        'page':page})
    rows=data.get('results')
    if not isinstance(rows,list) or len(rows)>20:
        raise ValueError('Incomplete discovery response')
    seen=set(result['checked'])|set(result['pending'])
    added=0
    for row in rows:
        if cancel(): break
        if not isinstance(row,dict) or not cat.valid_id(row.get('id')) or row.get('adult') is True: continue
        key=cat.key(kind,row['id'])
        if key in seen: continue
        if len(result['pending'])>=cat.MAX_PENDING: break
        result['pending'].append(key)
        seen.add(key)
        added+=1
    return cat.validate_snapshot(result),added
