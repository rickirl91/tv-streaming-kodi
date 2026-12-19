"""Full-coverage cloud migration planner. No file writes or playback.
Build a replacement only after complete assessment and exact parental reconciliation.
"""
import hashlib,re
import catalogue as cat
from ross_media_cloud import integer,compact,need,CloudError,REGIONS

EVIDENCE=('schema','profile','regions','revision','coverage','checked','items','parent')
FIELDS=set(EVIDENCE)|{'generated_at','expires_at','version'}

def checksum(body):
    try:return hashlib.sha256(compact({k:body[k] for k in EVIDENCE})).hexdigest()
    except (ValueError,TypeError,KeyError,UnicodeError,RecursionError):raise CloudError('Invalid sync evidence encoding') from None

def validate(body,now,headers=None):
    need(isinstance(body,dict) and set(body)==FIELDS,'Invalid sync manifest')
    need(type(body['schema']) is int and body['schema']==1 and body['profile']=='ross' and body['regions']==REGIONS,'Wrong sync scope')
    g,x,r=body['generated_at'],body['expires_at'],body['revision']
    need(integer(now,1) and integer(g,1) and integer(x,1) and integer(r) and g<=now+5 and g<=x and now<x<=g+300,'Expired or invalid sync manifest')
    need(isinstance(body['version'],str) and re.fullmatch(r'[0-9a-f]{64}',body['version']) and checksum(body)==body['version'],'Sync manifest digest mismatch')
    if headers is not None:
        need(headers.get('ETag')=='"'+body['version']+'"' and headers.get('X-Catalogue-Revision')==str(r) and headers.get('X-Catalogue-Expires')==str(x),'Sync manifest header mismatch')
    coverage=body['coverage']
    need(isinstance(coverage,dict) and set(coverage)=={'total','reassessed','fresh'} and all(integer(v,1) for v in coverage.values()) and len(set(coverage.values()))==1 and coverage['total']<=cat.MAX_CHECKED,'Incomplete cloud assessment')
    need(isinstance(body['checked'],list) and len(body['checked'])==coverage['total'],'Incomplete assessment identities')
    checked={}
    for entry in body['checked']:
        need(isinstance(entry,list) and len(entry)==2 and cat.valid_key(entry[0]) and entry[0] not in checked and integer(entry[1],2) and entry[1]<=g and g-entry[1]<cat.TTL and x<=entry[1]+cat.TTL,'Stale or duplicate assessment identity')
        checked[entry[0]]=entry[1]
    p=body['parent']
    need(isinstance(p,dict) and set(p)=={'approved','blocked'} and all(isinstance(v,list) and len(v)<=1000 and all(cat.valid_key(k) for k in v) and len(set(v))==len(v) for v in p.values()) and not set(p['approved'])&set(p['blocked']),'Invalid cloud parent decisions')
    snapshot={'version':4,'profile':'ross','updated':g,'regions':REGIONS[:],'items':body['items'],'checked':checked,'approved':p['approved'],'blocked':p['blocked'],'favourites':[],'pending':[],'page':1}
    try:cat.validate_snapshot(snapshot)
    except (ValueError,TypeError,KeyError):raise CloudError('Sync items do not match installed catalogue schema') from None
    return snapshot

def plan(local,manifest,descriptions,now,headers=None):
    """Return a counts-only preflight plus a candidate only if every gate passes.
    The local catalogue, settings, approvals and descriptions are never mutated.
    """
    cat.validate_snapshot(local)
    need(local['version']==4 and local['regions']==REGIONS,'Wrong local policy scope')
    cloud=validate(manifest,now,headers)
    a={x['key']:x for x in local['items']};b={x['key']:x for x in cloud['items']}
    old_visible={x['key']:x for x in cat.visible(local,now=now)}
    new_visible={x['key']:x for x in cat.visible(cloud,now=now)}
    def missing_synopsis(items):
        return sum(not (isinstance(descriptions.get(k),dict) and descriptions[k].get('title')==x['title'] and descriptions[k].get('date')==x['date'] and bool(descriptions[k].get('plot'))) for k,x in items.items())
    old_missing=missing_synopsis(old_visible);new_missing=missing_synopsis(new_visible)
    report={
        'local_assessed':len(local['checked']),
        'cloud_assessed':len(cloud['checked']),
        'local_visible':len(old_visible),
        'cloud_visible':len(new_visible),
        'new_visible':len(set(new_visible)-set(old_visible)),
        'no_longer_visible':len(set(old_visible)-set(new_visible)),
        'missing_local_assessment':len(set(local['checked'])-set(cloud['checked'])),
        'older_cloud_assessments':sum(cloud['checked'][k]<t for k,t in local['checked'].items() if k in cloud['checked']),
        'approval_differences':len(set(local['approved'])^set(cloud['approved'])),
        'block_differences':len(set(local['blocked'])^set(cloud['blocked'])),
        'identity_conflicts':sum(any(a[k][f]!=b[k][f] for f in ('kind','title','date')) for k in set(a)&set(b)),
        'local_missing_synopses':old_missing,
        'cloud_missing_synopses':new_missing
    }
    gates=('missing_local_assessment','older_cloud_assessments','approval_differences','block_differences','identity_conflicts')
    # Never reduce existing synopsis coverage; a later metadata enrichment phase
    # can make new titles ready without reducing the family experience.
    synopsis_ok=bool(old_visible and new_visible and new_missing*len(old_visible)<=old_missing*len(new_visible))
    report['synopsis_coverage_preserved']=synopsis_ok
    report['ready_for_parent_review']=bool(old_visible and new_visible and synopsis_ok and not any(report[k] for k in gates))
    if not report['ready_for_parent_review']:return report,None
    candidate=dict(cloud,approved=list(local['approved']),blocked=list(local['blocked']),favourites=list(local['favourites']),pending=[k for k in local['pending'] if k not in cloud['checked']],page=local['page'])
    cat.validate_snapshot(candidate)
    return report,candidate
