"""Fixed parent-review suggestions; display selection is never playback permission."""
import json,re,unicodedata
# Title, first air year (exact artwork match only), description, home group.
SHOWS={
 'ms-rachel':('Ms. Rachel',2025,'Songs, sounds, words and simple play activities.','learning'),
 'peppa-pig':('Peppa Pig',2004,'Everyday adventures with Peppa and her family.','adventures'),
 'puffin-rock':('Puffin Rock',2015,'Oona and Baba explore their island home.','gentle'),
 'hey-duggee':('Hey Duggee',2014,'The Squirrels explore and learn new things.','adventures'),
 'sarah-duck':('Sarah & Duck',2013,'Small adventures in a whimsical world.','gentle'),
 'in-the-night-garden':('In the Night Garden',2007,'A colourful garden with familiar characters and songs.','gentle'),
 'teletubbies':('Teletubbies',1997,'Playful characters, repetition and music.','learning'),
 'twirlywoos':('Twirlywoos',2015,'Characters explore simple ideas through play.','learning'),
 'pocoyo':('Pocoyo',2005,'Pocoyo and friends explore their world.','adventures'),
 'clangers':('Clangers',2015,'A family of small creatures living on a distant planet.','gentle'),
 'bing':('Bing',2014,'Small everyday discoveries and feelings.','adventures'),
 'bluey':('Bluey',2018,'Family stories and imaginative play.','adventures'),
}
GROUPS={'learning':'Songs & learning','gentle':'Gentle stories','adventures':'Little adventures'}
DEFAULT=('ms-rachel','peppa-pig','puffin-rock','sarah-duck','in-the-night-garden','twirlywoos')
IMAGE=re.compile(r'/[A-Za-z0-9_-]{1,100}\.(?:jpg|jpeg|png)')
BASE='https://image.tmdb.org/t/p/'
LIMIT=32768
def strict_pairs(pairs):
    out={}
    for k,v in pairs:
        if k in out:raise ValueError('Duplicate field.')
        out[k]=v
    return out

def validate(data):
    if not isinstance(data,dict) or type(data.get('version')) is not int or data['version'] not in (1,2) or set(data)!=({'version','profile','visible','art'} | ({'hero'} if data['version']==2 else set())) or data['profile']!='Ria':
        raise ValueError('Invalid Ria catalogue.')
    visible=data['visible'];art=data['art']
    if (not isinstance(visible,list) or len(visible)>len(SHOWS) or
        any(not isinstance(k,str) or k not in SHOWS for k in visible) or len(set(visible))!=len(visible)):
        raise ValueError('Unknown or duplicate show.')
    if not isinstance(art,dict) or not set(art).issubset(visible):
        raise ValueError('Invalid artwork.')
    for k,v in art.items():
        if not isinstance(v,str) or not IMAGE.fullmatch(v):
            raise ValueError('Invalid artwork path.')
    hero=data.get('hero',{})
    if not isinstance(hero,dict) or not set(hero).issubset(visible) or any(not isinstance(v,str) or not IMAGE.fullmatch(v) for v in hero.values()):
        raise ValueError('Invalid hero artwork.')
    return data

def decode(raw):
    if not isinstance(raw,bytes) or len(raw)>LIMIT:raise ValueError('Catalogue unavailable.')
    return validate(json.loads(raw.decode('utf-8'),object_pairs_hook=strict_pairs))

def encode(data):
    return (json.dumps(validate(data),ensure_ascii=False,indent=2)+'\n').encode()

def selected(keys,art=None,hero=None):
    if not isinstance(keys,(tuple,list)):raise ValueError('Invalid selection.')
    return validate({'version':2,'profile':'Ria','visible':list(keys),'art':art or {},'hero':hero or {}})

def shown(data,group):
    validate(data)
    if group not in ('all',*GROUPS):raise ValueError('Unknown section.')
    return tuple(k for k in data['visible'] if group=='all' or SHOWS[k][3]==group)

def title(data,key):
    validate(data)
    if key not in data['visible']:raise ValueError('Show unavailable.')
    return SHOWS[key]

def poster(data,key):
    title(data,key)
    path=data['art'].get(key)
    return BASE+'w342'+path if path else ''

def backdrop(data,key):
    title(data,key)
    path=data.get('hero',{}).get(key)
    return BASE+'w780'+path if path else ''

def normalized(value):
    return ''.join(c for c in unicodedata.normalize('NFKC',value).casefold() if c.isalnum())

def match_images(key,response):
    """Exact title/year, explicit non-adult, unique result; no ratings/permission inference."""
    name,year,_,_=SHOWS[key]
    if not isinstance(response,dict) or response.get('page')!=1 or response.get('total_pages')!=1:return None
    results=response.get('results')
    if not isinstance(results,list) or len(results)>20:return None
    matches=[]
    for r in results:
        if not isinstance(r,dict) or type(r.get('id')) is not int or r['id']<=0:continue
        date=r.get('first_air_date');n=r.get('name')
        if not isinstance(n,str) or normalized(n)!=normalized(name) or not isinstance(date,str) or not re.fullmatch(str(year)+r'-\d{2}-\d{2}',date):continue
        matches.append(r)
    if len(matches)!=1 or matches[0].get('adult') is not False:return None
    return {f:matches[0][source] for f,source in (('poster','poster_path'),('hero','backdrop_path')) if isinstance(matches[0].get(source),str) and IMAGE.fullmatch(matches[0][source])}

def match_art(key,response):
    return (match_images(key,response) or {}).get('poster')
