"""One real, parent-supervised, exact-ID provider feasibility test on iMac.

Use only a lawful, already-authorized HTTPS provider's Stremio-compatible
manifest. No scraper aggregation, alternate episodes, title search, torrents,
YouTube, external playback, OAuth, Kodi dispatch or client configuration writes.
The provider may return an incorrectly labelled video: successful range
verification is transport evidence, NOT independently verified media identity.
Private URLs and settings remain in process memory; output is fixed statuses.
"""
import argparse, ast, getpass, hashlib, http.client, json, re, ssl, sys, time, zipfile
from dataclasses import dataclass
from urllib.parse import urlsplit, urlunsplit
import xml.etree.ElementTree as ET

class Hold(ValueError): pass
def need(ok,reason):
    if not ok: raise Hold(reason)

SCRAPER_SHA='0b9bb5ef03451900'
ADDON='plugin.video.tmdbmovies'
FIXTURES={
    'movie': ('Cars (2006)','tt0317219',None,None),
    'episode': ('Bluey S1E1 — Magic Xylophone','tt7678620',1,1)
}
HOST=re.compile(r'(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}\Z')
MAX_JSON=2_000_000
MAX_STREAMS=100
MAX_URI=8192

@dataclass(frozen=True)
class Media:
    kind:str
    imdb:str
    season:object=None
    episode:object=None
    def video(self):
        need(type(self.imdb) is str and re.fullmatch(r'tt[0-9]{7,12}',self.imdb),'INVALID_MEDIA_ID')
        if self.kind=='movie':
            need(self.season is None and self.episode is None,'INVALID_MOVIE_ID')
            return 'movie',self.imdb
        need(self.kind=='episode' and type(self.season) is int and 1<=self.season<=100 and
             type(self.episode) is int and 1<=self.episode<=1000,'INVALID_EPISODE_ID')
        return 'series',self.imdb+':'+str(self.season)+':'+str(self.episode)

def uri(value,manifest=False):
    need(type(value) is str and 0<len(value)<=MAX_URI and
         not any(ord(ch)<=32 or ord(ch)>=127 or ch in '|\\' for ch in value),'INVALID_HTTPS_URI')
    try:
        p=urlsplit(value);host=p.hostname
        ok=p.scheme=='https' and type(host) is str and HOST.fullmatch(host) and p.port in (None,443) and p.netloc in (host,host+':443') and p.username is None and p.password is None and not p.fragment and p.path.startswith('/')
    except ValueError:ok=False
    need(ok,'INVALID_HTTPS_URI')
    for part in p.path.split('/'):
        need(part not in ('.','..') and not re.search(r'%(?:2[eEfF]|5[cC]|00|0[aAdD])',part),'UNREVIEWED_URI_PATH')
    if manifest:need(not p.query and p.path.endswith('/manifest.json'),'MANIFEST_URL_REQUIRED')
    return p

def strict_json(data):
    def pairs(v):
        out={}
        for k,x in v:
            need(k not in out,'DUPLICATE_JSON_FIELD');out[k]=x
        return out
    try:return json.loads(data.decode('utf-8'),object_pairs_hook=pairs,parse_constant=lambda _:(_ for _ in ()).throw(Hold('INVALID_JSON')))
    except (ValueError,TypeError,UnicodeError,RecursionError):raise Hold('INVALID_JSON') from None

class HTTPS:
    """Fresh verified TLS connection per request; no cookies, proxy, redirects,
    TLS key logging or inherited auth. A private endpoint URL never leaves it."""
    def __init__(self,timeout=10):self.timeout=timeout
    def fetch(self,url,limit,range_request=False):
        p=uri(url);headers={'Accept':'video/mp4, video/x-matroska, video/webm' if range_request else 'application/json',
                            'User-Agent':'PETFLIX/ProtectedMediaProof','Accept-Encoding':'identity','Connection':'close'}
        if range_request:headers['Range']='bytes=0-4095'
        # Unlike create_default_context, this explicit context does not read
        # SSLKEYLOGFILE. Certificate validation and hostname checks remain on.
        ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT);ctx.load_default_certs()
        ctx.minimum_version=ssl.TLSVersion.TLSv1_2
        conn=http.client.HTTPSConnection(p.hostname,443,timeout=self.timeout,context=ctx)
        try:
            conn.set_debuglevel(0)
            path=p.path+('?' + p.query if p.query else '')
            conn.request('GET',path,headers=headers)
            r=conn.getresponse()
            need(r.status in ((206,) if range_request else (200,)),'MEDIA_RANGE_UNAVAILABLE' if range_request else 'PROVIDER_HTTP_UNAVAILABLE')
            fields={}
            for k,v in r.getheaders():
                k=k.lower()
                if k in ('content-type','content-range','content-length','content-encoding'):
                    need(k not in fields,'AMBIGUOUS_HTTP_RESPONSE');fields[k]=v
            need(fields.get('content-encoding','identity').lower()=='identity','UNREVIEWED_CONTENT_ENCODING')
            if range_request:
                content=fields.get('content-type','').split(';',1)[0].strip().lower()
                need(content in ('video/mp4','video/x-matroska','video/webm') and re.fullmatch(r'bytes 0-(?:[0-9]{1,4})/[1-9][0-9]{0,15}',fields.get('content-range','')),'DIRECT_VIDEO_RANGE_REQUIRED')
                end,total=map(int,re.fullmatch(r'bytes 0-([0-9]{1,4})/([1-9][0-9]{0,15})',fields['content-range']).groups())
                need(end<=4095 and end<total,'MEDIA_RANGE_INVALID')
                data=r.read(limit+1);need(len(data)==end+1 and 0<len(data)<=limit,'MEDIA_RANGE_INVALID')
                return data
            need(fields.get('content-type','').split(';',1)[0].strip().lower()=='application/json','PROVIDER_JSON_REQUIRED')
            data=r.read(limit+1);need(0<len(data)<=limit,'PROVIDER_RESPONSE_LIMIT');return data
        except Hold:raise
        except Exception:raise Hold('HTTPS_REQUEST_FAILED') from None
        finally:conn.close()

def route(manifest,media):
    p=uri(manifest,True);t,i=media.video()
    return urlunsplit((p.scheme,p.netloc,p.path[:-len('manifest.json')]+'stream/'+t+'/'+i+'.json','',''))

def manifest_supports(body,media):
    t,ident=media.video()
    need(type(body) is dict and type(body.get('resources')) is list and type(body.get('types')) is list and t in body['types'],'PROVIDER_MANIFEST_UNSUPPORTED')
    top=body.get('idPrefixes')
    need(top is None or type(top) is list and any(type(x) is str and ident.startswith(x) for x in top),'PROVIDER_ID_UNSUPPORTED')
    found=False
    for resource in body['resources']:
        if resource=='stream':found=True
        elif type(resource) is dict and resource.get('name')=='stream':
            types=resource.get('types',body['types']);prefixes=resource.get('idPrefixes',top)
            if type(types) is list and t in types and (prefixes is None or type(prefixes) is list and any(type(x) is str and ident.startswith(x) for x in prefixes)):found=True
    need(found,'PROVIDER_STREAM_RESOURCE_UNAVAILABLE')

def direct_candidates(body):
    need(type(body) is dict and set(body)=={'streams'} and type(body['streams']) is list and len(body['streams'])<=MAX_STREAMS,'UNREVIEWED_STREAM_ENVELOPE')
    result=[];seen=set()
    # Ignore informational records. Never execute embedded add-ons, torrents,
    # arbitrary headers, proxies, DRM, external URLs, YouTube or playlists.
    fields={'url','name','title','description','behaviorHints'}
    hints={'filename','bingeGroup','videoSize','notWebReady'}
    for row in body['streams']:
        if type(row) is not dict or set(row)-fields or 'url' not in row:continue
        h=row.get('behaviorHints',{})
        if type(h) is not dict or set(h)-hints or h.get('notWebReady',False) is not False:continue
        try:p=uri(row['url'])
        except Hold:continue
        if p.path.lower().endswith(('.m3u8','.m3u','.mpd','.pls','.strm','.php')):continue
        # No Kodi pipe-header syntax or source headers may be supplied. Query
        # tokens are kept strictly in memory, never dispatched to Kodi here.
        if row['url'] not in seen:
            seen.add(row['url']);result.append(row['url'])
    return result

def media_signature(data):
    # Minimal format envelope only, never infer movie identity from bytes.
    return (len(data)>=12 and data[4:8]==b'ftyp') or data.startswith(b'\x1aE\xdf\xa3')

def prove(manifest,media,transport,allow_host,guard,clock=time.monotonic):
    def active():need(guard() is True,'SUPERVISION_ENDED')
    active();start=clock()
    uri(manifest,True);media.video()
    metadata=strict_json(transport.fetch(manifest,MAX_JSON));active()
    manifest_supports(metadata,media)
    body=strict_json(transport.fetch(route(manifest,media),MAX_JSON));active()
    candidates=direct_candidates(body)
    need(bool(candidates),'NO_DIRECT_HTTPS_SOURCE')
    # One deterministic first suitable direct source; no retry or fallback
    # after denial or resource failure. Parent explicitly approves the host.
    selected=candidates[0];host=uri(selected).hostname
    need(allow_host(host) is True,'SOURCE_HOST_NOT_APPROVED');active()
    need(clock()-start<=90,'SUPERVISED_REQUEST_EXPIRED')
    clip=transport.fetch(selected,4096,range_request=True);active()
    need(clock()-start<=105 and media_signature(clip),'UNREVIEWED_VIDEO_CONTAINER')
    return {'direct_candidates':len(candidates),'range_verified':True,
            'exact_request':True,'independent_media_identity':False,'child_playback_authorized':False}

def saved_manifest(backup):
    """Optional narrow reuse of existing configuration, never printed or copied.
    Holds unless exactly one reviewed master-profile setting is a manifest URL.
    """
    if not backup:return None
    try:
        with zipfile.ZipFile(backup) as z:
            files=z.infolist()
            source=[m for m in files if m.filename.replace('\\','/').endswith('/addons/'+ADDON+'/resources/lib/playback/scraper.py') or m.filename=='addons/'+ADDON+'/resources/lib/playback/scraper.py']
            settings=[m for m in files if m.filename.replace('\\','/').lower().endswith('/userdata/addon_data/'+ADDON+'/settings.xml') or m.filename in ('userdata/addon_data/'+ADDON+'/settings.xml','addon_data/'+ADDON+'/settings.xml')]
            if len(source)!=1 or len(settings)!=1 or source[0].file_size>1_000_000 or settings[0].file_size>1_000_000:return None
            raw=z.read(source[0])
            if not hashlib.sha256(raw).hexdigest().startswith(SCRAPER_SHA):return None
            keys={n.value for n in ast.walk(ast.parse(raw)) if isinstance(n,ast.Constant) and type(n.value) is str and re.fullmatch(r'[A-Za-z0-9_.-]{1,100}',n.value) and 'aio' in n.value.lower() and any(x in n.value.lower() for x in ('url','manifest','endpoint'))}
            root=ET.fromstring(z.read(settings[0]));matches=[]
            for e in root.findall('setting'):
                if e.get('id') not in keys:continue
                value=e.get('value') or e.text or ''
                try:uri(value,True)
                except Hold:continue
                matches.append(value)
            return matches[0] if len(set(matches))==1 else None
    except Exception:return None

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--backup');p.add_argument('--kind',choices=FIXTURES,default='movie')
    args=p.parse_args()
    title,imdb,s,e=FIXTURES[args.kind];media=Media(args.kind,imdb,s,e)
    print('PETFLIX supervised provider proof — '+title)
    if not sys.stdin.isatty():print('HOLD: INTERACTIVE_PARENT_TERMINAL_REQUIRED');return 1
    print('Use only a provider and title you have lawful access to. No playback is launched.')
    if input('Confirm you are the parent and have authorized access [y/N]: ').strip().lower()!='y':return 1
    manifest=saved_manifest(args.backup)
    if manifest:
        if input('An existing reviewed HTTPS manifest setting was found. Use it without displaying it [y/N]: ').strip().lower()!='y':manifest=None
    if not manifest:manifest=getpass.getpass('Authorized provider HTTPS manifest URL (hidden): ').strip()
    try:
        uri(manifest,True)
        def host_approval(host):
            # Only hostname is shown to the local parent. Never reveal the URI.
            return input('Approve this returned media host for one bounded range test: '+host+' [y/N]: ').strip().lower()=='y'
        result=prove(manifest,media,HTTPS(),host_approval,lambda:True)
        print('PASS: EXACT_REQUEST_DIRECT_HTTPS_MEDIA')
        for k,v in result.items():print(k+': '+str(v))
        print('Transport only; no playback, credentials, permissions or Kodi settings changed.')
        return 0
    except Hold as exc:print('HOLD: '+str(exc));return 1
    except (EOFError,KeyboardInterrupt):print('HOLD: CANCELLED');return 1
    except Exception:print('HOLD: PROVIDER_PROOF_FAILED');return 1
    finally:manifest=None
if __name__=='__main__':raise SystemExit(main())
