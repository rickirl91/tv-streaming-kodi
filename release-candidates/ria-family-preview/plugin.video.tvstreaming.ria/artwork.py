"""Optional bounded parent-only official TMDb artwork search. No child token or URL."""
import json,re,ssl,urllib.request,urllib.parse,urllib.error
import catalogue as cat
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None
KEY='addon_data/plugin.video.tvstreaming.curated/parent-tmdb.key'
def key_existing(master):
    from layout import read,target
    raw=read(target(master,KEY,{KEY}),2048)
    if raw is None:return None
    tok=raw.decode('ascii')
    return tok if re.fullmatch(r'[A-Za-z0-9_.-]{24,2048}',tok) else None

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
    return cat.match_art(key,json.loads(raw.decode('utf-8'),object_pairs_hook=cat.strict_pairs))

def collect(master,keys,old,guard,stop,progress):
    try:token=key_existing(master)
    except Exception:token=None
    if not token:return {k:v for k,v in old.items() if k in keys}
    art={k:v for k,v in old.items() if k in keys}
    for i,k in enumerate(keys):
        guard()
        if stop():break
        progress(i,len(keys))
        try:
            p=search(token,k)
            if p:art[k]=p
        except urllib.error.HTTPError as error:
            if error.code in (401,403,429):break
            continue
        except Exception:
            # Do not log exceptions or URLs containing the parent credential.
            continue
    guard()
    return art
