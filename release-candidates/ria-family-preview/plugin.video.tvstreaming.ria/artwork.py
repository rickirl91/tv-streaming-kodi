"""Public artwork only, bounded parent-only exact matching. No child token or playback."""
import json,re,ssl,urllib.request,urllib.parse,urllib.error
import catalogue as cat
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None
KEY='addon_data/plugin.video.tvstreaming.curated/parent-tmdb.key'
SNAP='addon_data/plugin.video.tvstreaming.curated/ross-catalogue.json'
def key_existing(master):
    from layout import read,target
    raw=read(target(master,KEY,{KEY}),2048)
    if raw is None:return None
    tok=raw.decode('ascii')
    return tok if re.fullmatch(r'[A-Za-z0-9_.-]{24,2048}',tok) else None

def cached_images(raw,keys):
    """Reuse only unambiguous exact-title/year public poster and backdrop paths.
    Never copy a policy, IDs, exception lists, history, provider data or credentials."""
    if raw is None:return {}
    doc=json.loads(raw.decode('utf-8'),object_pairs_hook=cat.strict_pairs)
    if not isinstance(doc,dict) or doc.get('profile')!='ross' or doc.get('version')!=4:return {}
    items=doc.get('items')
    if not isinstance(items,list) or len(items)>15000:return {}
    out={}
    for k in keys:
        title,year,_,_=cat.SHOWS[k]
        matches=[i for i in items if isinstance(i,dict) and i.get('kind')=='tv' and
                 isinstance(i.get('key'),str) and re.fullmatch(r'tv:[1-9][0-9]{0,8}',i['key']) and
                 isinstance(i.get('title'),str) and cat.normalized(i['title'])==cat.normalized(title) and
                 isinstance(i.get('date'),str) and re.fullmatch(str(year)+r'-\d{2}-\d{2}',i['date'])]
        if len(matches)==1:
            i=matches[0]
            out[k]={f:i[source] for f,source in (('poster','poster'),('hero','backdrop')) if isinstance(i.get(source),str) and cat.IMAGE.fullmatch(i[source])}
    return out

def cache(root,keys):
    from layout import read,target
    if root is None:return {}
    return cached_images(read(target(root,SNAP,{SNAP}),16_000_000),keys)

def search(token,key):
    title,year,_,_=cat.SHOWS[key]
    params={'query':title,'first_air_date_year':year,'include_adult':'false','language':'en-IE','page':1}
    headers={'Accept':'application/json','User-Agent':'PETFLIX-Ria/0.1'}
    if len(token)==32 and re.fullmatch('[a-fA-F0-9]{32}',token):params['api_key']=token
    else:headers['Authorization']='Bearer '+token
    url='https://api.themoviedb.org/3/search/tv?'+urllib.parse.urlencode(params)
    tls=ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    tls.load_default_certs()
    if hasattr(tls,'keylog_filename'):tls.keylog_filename=None
    op=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect(),urllib.request.HTTPSHandler(context=tls))
    with op.open(urllib.request.Request(url,headers=headers),timeout=7) as r:
        if r.status!=200 or r.geturl()!=url:return None
        raw=r.read(524289)
    if len(raw)>524288:return None
    return cat.match_images(key,json.loads(raw.decode('utf-8'),object_pairs_hook=cat.strict_pairs))

def collect(master,keys,old,guard,stop,progress,ross_root=None,old_hero=None):
    """Return artwork maps and redacted status, never exceptions or request URL."""
    art={k:v for k,v in old.items() if k in keys}
    hero={k:v for k,v in (old_hero or {}).items() if k in keys}
    guard()
    try:local=cache(ross_root,keys)
    except Exception:local={}
    for k,img in local.items():
        if img.get('poster'):art.setdefault(k,img['poster'])
        if img.get('hero'):hero.setdefault(k,img['hero'])
    guard()
    try:token=key_existing(master)
    except Exception:token=None
    status='Local TMDb key unavailable' if not token else 'TMDb lookup completed'
    if token:
        for i,k in enumerate(keys):
            guard()
            if stop():break
            if k in art and k in hero:continue
            progress(i,len(keys))
            try:
                img=search(token,k) or {}
                if img.get('poster'):art[k]=img['poster']
                if img.get('hero'):hero[k]=img['hero']
            except urllib.error.HTTPError as error:
                status='TMDb request failed (HTTP '+str(error.code)+')' if error.code in (401,403,429) else 'TMDb request failed'
                if error.code in (401,403,429):break
            except Exception:
                status='TMDb connection or response unavailable'
    guard()
    return art,hero,status
