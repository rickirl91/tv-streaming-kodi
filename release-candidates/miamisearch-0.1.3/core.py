"""Single snapshot; preserve original TMDb Helper routes; no network calls in row readers."""
from urllib.parse import urlsplit, parse_qs, urlencode
import re
import json
import os
import tempfile
from pathlib import Path

ADDON_ID = 'script.tvstreaming.miamisearch'
SKIN_ID = 'skin.arctic.fuse.3'
SKIN_VERSION = '3.5.11'
WINDOW = 'Custom_1196_TVStreaming_MiamiSearch.xml'
PREFIX = 'TVStreaming.Miami.'
HELPER = 'plugin.video.themoviedb.helper'
LIMIT = 100
TOKEN = re.compile(r'^[a-f0-9]{32}$')

def search_uri(query):
    return 'plugin://' + HELPER + '/?' + urlencode({'info':'search','tmdb_type':'both','query':query,'history':'true'})

def classify(item):
    if not isinstance(item,dict):
        return None
    path = item.get('file','')
    if not isinstance(path,str):
        return None
    p = urlsplit(path)
    if p.scheme != 'plugin' or p.netloc != HELPER:
        return None
    q = parse_qs(p.query)
    tmdb = q.get('tmdb_id',[''])[0]
    if not tmdb.isdecimal():
        return None
    if q.get('tmdb_type') == ['tv'] and q.get('info') == ['seasons'] and item.get('filetype') == 'directory' and item.get('type') == 'tvshow':
        return 'tv',tmdb
    if q.get('tmdb_type') == ['movie'] and q.get('info') == ['play'] and item.get('filetype') == 'file' and item.get('type') == 'movie':
        return 'movie',tmdb
    return None

def split(items):
    rows = {'tv':[], 'movie':[]}
    seen = set()
    for item in items:
        key = classify(item)
        if key is None or key in seen:
            continue
        if sum(map(len,rows.values())) >= LIMIT:
            break
        seen.add(key)
        art = item.get('art') or {}
        if not isinstance(art,dict):
            art = {}
        row = {k:item[k] for k in ('file','filetype','type','label','title','year','plot','rating','genre','thumbnail','mpaa','premiered','season','runtime') if k in item}
        row['art'] = {k:v for k,v in art.items() if k in ('poster','fanart','landscape','clearlogo','icon','thumb') and isinstance(v,str)}
        rows[key[0]].append(row)
    return rows

def atomic_write(path,data,expected=None):
    path = Path(path)
    path.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp = tempfile.mkstemp(prefix='.miamisearch-',dir=str(path.parent))
    try:
        with os.fdopen(fd,'wb') as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        if Path(tmp).read_bytes()!=data:
            raise RuntimeError('Temporary file verification failed')
        if expected is not None and path.read_bytes()!=expected:
            raise RuntimeError('File changed')
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)

def read_row(path,token,row):
    if not TOKEN.fullmatch(token) or row not in ('tv','movie'):
        return []
    try:
        data = json.loads(Path(path).read_text(encoding='utf-8'))
        if data['token']!=token:
            return []
        return [x for x in data['rows'][row] if classify(x) and classify(x)[0]==row]
    except (OSError,ValueError,KeyError,TypeError):
        return []

def window_state(current, new, old):
    if current is None: return 'absent'
    if current == new: return 'current'
    if current == old: return 'legacy'
    raise ValueError('Unknown skin window bytes. No changes made.')

def metadata(item):
    """Only display values provided by the directory; never invent ratings or seasons."""
    parts=[]
    year=item.get('year')
    if isinstance(year,int) and not isinstance(year,bool) and year>0:
        parts.append(str(year))
    mpaa=item.get('mpaa')
    if isinstance(mpaa,str) and mpaa.strip():
        parts.append(mpaa.strip())
    season=item.get('season')
    if item.get('type')=='tvshow' and isinstance(season,int) and not isinstance(season,bool) and season>0:
        parts.append(str(season)+(' season' if season==1 else ' seasons'))
    genre=item.get('genre')
    if isinstance(genre,list):
        genre=' / '.join(x for x in genre[:3] if isinstance(x,str) and x.strip())
    if isinstance(genre,str) and genre.strip():
        parts.append(genre.strip())
    return '  •  '.join(parts)
