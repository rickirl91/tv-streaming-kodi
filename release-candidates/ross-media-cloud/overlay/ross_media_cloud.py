"""Read-only Ross cloud shadow and movie lease protocol proof; no playback dispatch.
Neither an authenticated catalogue nor a grant establishes actual stream identity.
"""
import hashlib,json,re,secrets,time
from urllib.request import Request,build_opener,HTTPRedirectHandler,ProxyHandler,HTTPSHandler
from urllib.error import HTTPError
import ssl
import catalogue as cat

MAX_BYTES=8_000_000
REGIONS=list(cat.REGIONS)
FIELDS={'profile','regions','generated_at','revision','epoch','expires_at','items','version'}
MAX_INT=2**53-1

class CloudError(ValueError):
    pass

def need(ok,reason):
    if not ok:raise CloudError(reason)

def integer(v,minimum=0):return type(v) is int and minimum<=v<=MAX_INT

def strict_json(raw):
    def unique(pairs):
        d={}
        for k,v in pairs:
            need(k not in d,'Duplicate JSON key')
            d[k]=v
        return d
    try:return json.loads(raw.decode('utf-8'),object_pairs_hook=unique,parse_constant=lambda _:(_ for _ in ()).throw(CloudError('Invalid JSON number')))
    except (UnicodeError,ValueError,TypeError,RecursionError):raise CloudError('Invalid cloud JSON') from None

def compact(value):return json.dumps(value,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode('utf-8')

def catalogue_hash(body):
    try:return hashlib.sha256(compact({k:body[k] for k in ('profile','regions','items')})).hexdigest()
    except (ValueError,TypeError,UnicodeError,RecursionError,KeyError):raise CloudError('Invalid catalogue encoding') from None

def validate_catalogue(body,now,headers=None):
    need(isinstance(body,dict) and set(body)==FIELDS,'Invalid catalogue envelope')
    need(body['profile']=='ross' and body['regions']==REGIONS,'Wrong catalogue scope')
    g,r,e,x=(body[k] for k in ('generated_at','revision','epoch','expires_at'))
    need(integer(now,1) and integer(g,1) and integer(r) and integer(e) and integer(x,1),'Invalid catalogue clock')
    need(g<=now+5 and g<=x and now<x<=g+300 and e==g//300,'Expired or inconsistent catalogue')
    need(isinstance(body['version'],str) and re.fullmatch(r'[0-9a-f]{64}',body['version']) and catalogue_hash(body)==body['version'],'Catalogue digest mismatch')
    if headers is not None:
        need(headers.get('ETag')=='"'+body['version']+'"' and headers.get('X-Catalogue-Revision')==str(r) and headers.get('X-Catalogue-Epoch')==str(e) and headers.get('X-Catalogue-Expires')==str(x),'Catalogue header mismatch')
    need(isinstance(body['items'],list) and len(body['items'])<=cat.MAX_ITEMS,'Invalid catalogue item count')
    checked={};items=[];approved=[]
    for entry in body['items']:
        need(isinstance(entry,dict) and cat.valid_key(entry.get('key')) and entry['key'] not in checked,'Invalid catalogue item identity')
        t=entry.get('checked_at');need(integer(t,1) and t<=g and g-t<cat.TTL and x<=t+cat.TTL,'Expired item assessment')
        item={k:v for k,v in entry.items() if k!='checked_at'}
        checked[item['key']]=t;items.append(item)
        if item.get('grade')=='unrated':approved.append(item['key'])
    # Reuse the exact installed v4 validator. Cloud-visible unrated items are
    # structurally represented for validation only, not imported as approvals.
    snapshot={'version':4,'profile':'ross','updated':g,'regions':REGIONS[:],'items':items,'checked':checked,'approved':approved,'blocked':[],'favourites':[],'pending':[],'page':1}
    try:cat.validate_snapshot(snapshot)
    except (ValueError,TypeError,KeyError):raise CloudError('Cloud items do not match installed catalogue schema') from None
    return snapshot

def compare(local,cloud,descriptions,now):
    cat.validate_snapshot(local);cat.validate_snapshot(cloud)
    need(local['version']==4 and local['regions']==REGIONS,'Local catalogue policy mismatch')
    a={x['key']:x for x in cat.visible(local,now=now)};b={x['key']:x for x in cloud['items']}
    common=set(a)&set(b)
    return {'local_eligible':len(a),'cloud_visible':len(b),'common':len(common),'cloud_only':len(set(b)-set(a)),'local_only':len(set(a)-set(b)),
            'local_blocks_present_in_cloud':len(set(local['blocked'])&set(b)),
            'cloud_unrated_without_local_approval':sum(x['grade']=='unrated' and k not in local['approved'] for k,x in b.items()),
            'identity_conflicts':sum(any(a[k][f]!=b[k][f] for f in ('kind','title','date')) for k in common),
            'cloud_without_matching_local_synopsis':sum(not (isinstance(descriptions.get(k),dict) and descriptions[k].get('title')==x['title'] and descriptions[k].get('date')==x['date'] and bool(descriptions[k].get('plot'))) for k,x in b.items())}

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*a,**kw):return None

class Reader:
    def __init__(self,origin,token):
        # Explicit exact HTTPS origin; no URL userinfo, path, port, proxy, redirect or implicit adult credentials.
        need(isinstance(origin,str) and len(origin)<=253 and re.fullmatch(r'https://(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}',origin),'Enter the verified dedicated HTTPS Worker origin')
        need(isinstance(token,str) and re.fullmatch(r'[A-Za-z0-9_-]{43,128}',token),'Invalid dedicated reader token')
        self.origin=origin;self.token=token
        self.opener=build_opener(ProxyHandler({}),NoRedirect(),HTTPSHandler(context=ssl.create_default_context()))
    def _request(self,path,body=None):
        need(path in ('/v1/catalogue','/v1/movie-grant','/v1/sync-preview'),'Invalid cloud route')
        headers={'Accept':'application/json','Authorization':'Bearer '+self.token}
        if body is not None:headers['Content-Type']='application/json'
        start=time.monotonic();limit=MAX_BYTES if path in ('/v1/catalogue','/v1/sync-preview') else 2048
        try:
            with self.opener.open(Request(self.origin+path,headers=headers,data=compact(body) if body is not None else None),timeout=5) as res:
                need(res.status==200 and res.geturl()==self.origin+path and res.headers.get_content_type()=='application/json','Unexpected cloud response')
                raw=res.read(limit+1);need(len(raw)<=limit and time.monotonic()-start<=8,'Cloud response exceeded budget')
                return strict_json(raw),res.headers
        except HTTPError as exc:
            code=exc.code
            exc.close()
            raise CloudError('Cloud HTTP '+str(code) if code in (400,401,403,404,409,429,503) else 'Unexpected cloud HTTP status') from None
        except CloudError:raise
        except Exception:raise CloudError('Cloud connection unavailable') from None
    def catalogue(self):
        body,headers=self._request('/v1/catalogue');return validate_catalogue(body,int(time.time()),headers)
    def grant(self,payload):return self._request('/v1/movie-grant',payload)[0]
    def sync_preview(self):return self._request('/v1/sync-preview')

class MovieLease:
    """One exact local binding, monotonic expiry, one use per request. No player."""
    def __init__(self,identity,clock=time.monotonic):
        need(isinstance(identity,dict) and cat.valid_key(identity.get('key')) and identity['key'].startswith('movie:') and cat.clean_text(identity.get('title'),220) and cat.date_ok(identity.get('date')),'Exact movie identity required')
        self.identity={k:identity[k] for k in ('key','title','date')};self.clock=clock;self.pending=None;self.deadline=None;self.revision=-1;self.closed=False
    def begin(self):
        need(not self.closed and self.pending is None,'Movie grant session unavailable')
        if self.deadline is not None and not self.valid():self.closed=True;raise CloudError('Movie grant expired')
        n=secrets.token_urlsafe(32);self.pending=(n,self.clock());return {'key':self.identity['key'],'nonce':n}
    def valid(self):return not self.closed and self.deadline is not None and self.clock()<self.deadline
    def accept(self,body):
        p=self.pending;self.pending=None
        previous=self.deadline;self.deadline=None;self.closed=True
        if p is None or (previous is not None and self.clock()>=previous) or not isinstance(body,dict) or set(body)!={'profile','key','nonce','title','date','authorized','revision','issuedAt','expiresAt'}:return False
        n,start=p;v=body['revision'];issued=body['issuedAt'];expires=body['expiresAt']
        if body['profile']!='ross' or body['nonce']!=n or body['authorized'] is not True or any(body[k]!=self.identity[k] for k in self.identity) or not integer(v) or v<self.revision or not integer(issued,1) or not integer(expires,1) or not 0<expires-issued<=15000:return False
        deadline=start+(expires-issued)/1000
        if self.clock()>=deadline:return False
        self.revision=v;self.deadline=deadline;self.closed=False;return True

def parent_probe(root,master,guard,dialog,gui):
    """Cricky-only report. No files written, no reader credential persisted."""
    import core as c
    import synopses
    import playback_pilot as pilot
    guard();raw=c.read(root,c.SNAP);local=c.read_snapshot(root);descriptions,descriptions_raw=synopses.read(root)
    need(local is not None and local['version']==4,'Existing Ross catalogue required')
    origin=dialog.input('Verified Ross content Worker HTTPS origin').strip()
    if not origin:return
    guard();token=dialog.input('Dedicated Ross media reader token',type=gui.INPUT_ALPHANUM,option=gui.ALPHANUM_HIDE_INPUT)
    if not token:return
    try:
        reader=Reader(origin,token);token=None;guard();cloud=reader.catalogue();guard()
        need(c.read(root,c.SNAP)==raw and synopses.read(root)[1]==descriptions_raw,'Local catalogue changed; no comparison')
        report=compare(local,cloud,descriptions,int(time.time()))
        lines=['Cloud shadow validated. No catalogue or approvals changed.']+[k.replace('_',' ').capitalize()+': '+str(v) for k,v in report.items()]
        if dialog.yesno('Cloud comparison','\n'.join(lines)+'\n\nCheck the existing local movie binding against the separate movie grant (no playback)?'):
            guard();config,_=pilot.read(master);item=pilot.eligible(root,config['key']) if config else None
            if not pilot.match(config,item):lines.append('Movie grant: no eligible local pilot binding')
            else:
                lease=MovieLease(item)
                try:lines.append('Movie grant: '+('verified (no playback)' if lease.accept(reader.grant(lease.begin())) else 'denied or invalid'))
                except CloudError as exc:lines.append('Movie grant: '+str(exc))
        guard()
        if dialog.yesno('Full catalogue migration preflight','Check whether all cloud assessments, parent decisions and synopsis coverage are ready? Read-only; no catalogue replacement.'):
            import ross_media_sync
            try:
                manifest,headers=reader.sync_preview();guard()
                need(c.read(root,c.SNAP)==raw and synopses.read(root)[1]==descriptions_raw,'Local catalogue changed; no comparison')
                migration,_=ross_media_sync.plan(local,manifest,descriptions,int(time.time()),headers)
                lines.extend(['','Full migration preflight:']+[k.replace('_',' ').capitalize()+': '+str(v) for k,v in migration.items()])
            except CloudError as exc:
                lines.append('Full migration preflight: '+('Cloud reassessment incomplete' if str(exc)=='Cloud HTTP 409' else str(exc)))
        guard();dialog.textviewer('Ross cloud shadow report','\n'.join(lines))
    finally:token=None
