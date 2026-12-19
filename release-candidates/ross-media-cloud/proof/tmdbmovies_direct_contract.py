"""Read-only exact adult player route contract proof for TMDb Movies.

Uses only TMDb Helper player definitions and the reviewed TMDb Movies entry.py
from a local backup. Never executes installed code, prints a raw route or reads
settings. A direct identity-bearing request is not a verified stream and must
not itself authorize child playback.
"""
import argparse,ast,hashlib,json,re,zipfile
from dataclasses import dataclass
from pathlib import PurePosixPath
from urllib.parse import parse_qsl,urlencode,urlsplit,urlunsplit

HELPER='plugin.video.themoviedb.helper'
ADDON='plugin.video.tmdbmovies'
MAX_DEFS=500
MAX_TEMPLATE=4096
MAX_MEMBER=262144
ID_KEYS={'tmdb','tmdb_id','tmdbid','id'}
SEASON_KEYS={'season','season_number'}
EPISODE_KEYS={'episode','episode_number'}
FIELDS=ID_KEYS|SEASON_KEYS|EPISODE_KEYS|{'action','mode','info','type','mediatype','dbtype','movie','tv','show','title','name','year','imdb','imdb_id','tvdb','tvdb_id','play','playmode','islocal','episode_id','show_id','movie_id','originaltitle','original_title','language'}
# Only exact recognized literal actions are shown; unknown strings never leave the process.
ACTIONS={'play','play_movie','play_episode','playmovie','playepisode','movie','episode','tv','tvshow','movies','stream','resolve','play_tv','play_tvshow','search','search_movie','search_episode'}
KNOWN_PATHS={'','/','/play','/play_movie','/play_episode','/playmovie','/playepisode','/movie','/episode','/tv','/resolve'}
IDENTITY={'tmdb','tmdb_id','tmdbid','id'}
SEASONS={'season','season_number'}
EPISODES={'episode','episode_number'}
METADATA={'title','name','year','imdb','imdb_id','tvdb','tvdb_id','episode_id','show_id','movie_id','originaltitle','original_title','language'}
PH=re.compile(r'\{([A-Za-z_][A-Za-z_0-9]{0,40})\}\Z')
SAFE_LITERAL=re.compile(r'[A-Za-z0-9_.-]{1,48}\Z')
EXPECTED_ENTRY='bcf6ea1b40656c03'

@dataclass(frozen=True)
class Contract:
    media:str
    path:str
    pairs:tuple
    actions:tuple

def unique_pairs(items):
    result={}
    for k,v in items:
        if k in result:raise ValueError('Duplicate key')
        result[k]=v
    return result

def one_route(raw):
    # A direct string or one explicit non-folder path. Multi-step navigation,
    # selection dialogs or fallback definitions never qualify as direct routes.
    if isinstance(raw,list):
        if len(raw)!=1:return None
        raw=raw[0]
    if isinstance(raw,dict):
        if set(raw)=={'path'} or set(raw)=={'path','is_folder'} and raw['is_folder'] is False:
            raw=raw['path']
        else:return None
    return raw if isinstance(raw,str) else None

def contract(raw,media):
    if media not in ('movie','episode'):return None,'INVALID_KIND'
    uri=one_route(raw)
    if uri is None:return None,'MULTI_STEP_OR_COMPLEX'
    if len(uri)>MAX_TEMPLATE or any(c in uri for c in ('\r','\n','\x00','|')):return None,'INVALID_ROUTE'
    try:
        p=urlsplit(uri)
        if p.scheme!='plugin' or p.netloc!=ADDON:return None,'NOT_TMDB_MOVIES'
        if p.fragment or p.path not in KNOWN_PATHS:return None,'UNREVIEWED_PATH'
        pairs=tuple(parse_qsl(p.query,keep_blank_values=True,strict_parsing=True,max_num_fields=24))
        if not pairs or len(set(k for k,v in pairs))!=len(pairs):return None,'INVALID_FIELDS'
        ids=[];seasons=[];episodes=[];actions=[]
        for key,val in pairs:
            k=key.lower()
            if k not in FIELDS or key!=k:return None,'UNREVIEWED_FIELD'
            m=PH.fullmatch(val)
            if m:
                placeholder=m[1].lower()
                if k in ID_KEYS and placeholder in IDENTITY and (k!='id' or placeholder!='id'):ids.append(k)
                elif k in SEASON_KEYS and placeholder in SEASONS:seasons.append(k)
                elif k in EPISODE_KEYS and placeholder in EPISODES:episodes.append(k)
                elif k in METADATA and placeholder in METADATA:pass
                else:return None,'UNREVIEWED_PLACEHOLDER'
            elif k in ID_KEYS|SEASON_KEYS|EPISODE_KEYS:return None,'STATIC_IDENTITY'
            elif not SAFE_LITERAL.fullmatch(val):return None,'UNREVIEWED_LITERAL'
            if k in ('action','mode','info','type','mediatype','dbtype'):
                if m:return None,'DYNAMIC_ACTION'
                if 'search' in val.lower():return None,'SEARCH_ROUTE'
                if val.lower() in ACTIONS:actions.append(val.lower())
        if len(ids)!=1:return None,'EXACT_TMDB_BINDING_MISSING'
        if media=='episode' and (len(seasons)!=1 or len(episodes)!=1):return None,'EXACT_EPISODE_BINDING_MISSING'
        if media=='movie' and (seasons or episodes):return None,'MIXED_IDENTITY'
        # This is deliberately not a dispatch allowlist: numeric/custom modes
        # can be legitimate but need a review of the implementing function.
        return Contract(media,p.path,pairs,tuple(sorted(set(actions)))),'DIRECT_ID_CANDIDATE'
    except (ValueError,TypeError,UnicodeError,RecursionError):return None,'INVALID_ROUTE'

def render(c,identity):
    """Build a bounded candidate route for test fixtures, never dispatch it.

    A route validated against an actual source must also have a fresh parental
    authorization and verified final-source provenance before any child use.
    """
    required={'tmdb'}|({'season','episode'} if c.media=='episode' else set())
    if not isinstance(identity,dict) or not required.issubset(identity) or set(identity)-required-METADATA:raise ValueError('Identity fields missing')
    for k in required:
        n=identity[k]
        if type(n) is not int or not 1<=n<=(100 if k=='season' else 1000 if k=='episode' else 999999999):raise ValueError('Invalid identity')
    out=[]
    for k,v in c.pairs:
        m=PH.fullmatch(v)
        if m:
            ph=m[1].lower()
            source='tmdb' if k in ID_KEYS else 'season' if k in SEASON_KEYS else 'episode' if k in EPISODE_KEYS else ph
            value=identity.get(source)
            if source not in required:
                if type(value) not in (str,int) or not str(value) or len(str(value))>220 or any(ord(x)<32 or ord(x)==127 for x in str(value)):raise ValueError('Missing metadata')
            v=str(value)
        out.append((k,v))
    route=urlunsplit(('plugin',ADDON,c.path,urlencode(out),''))
    # Round-trip guards against a metadata value acquiring query syntax.
    p=urlsplit(route)
    if p.scheme!='plugin' or p.netloc!=ADDON or tuple(parse_qsl(p.query,keep_blank_values=True))!=tuple(out):raise ValueError('Route round-trip failure')
    return route

def safe_parts(filename):
    if '\\' in filename or filename.startswith('/') or any(p in ('.','..') for p in filename.split('/')):return None
    return PurePosixPath(filename).parts

def player_member(parts):
    if not parts or not parts[-1].endswith('.json'):return False
    if len(parts)>=3 and parts[-3]==HELPER and parts[-2] in ('players','reconfigured_players') and 'addon_data' in parts[:-3]:return True
    if 'addons' in parts and HELPER in parts:
        i=parts.index(HELPER)
        return i>0 and parts[i-1]=='addons' and parts[i+1:i+3]==('resources','players')
    return False

def bounded_read(z,m,limit):
    if m.file_size>limit or m.flag_bits&1:raise ValueError('Unsafe backup member')
    data=z.read(m)
    if len(data)>limit:raise ValueError('Oversized')
    return data

def refers_tmdb(value,depth=0):
    if depth>8:return False
    if isinstance(value,str):
        return value==ADDON or value.startswith('plugin://'+ADDON+'/') or value.startswith('plugin://'+ADDON+'?')
    if isinstance(value,list):return any(refers_tmdb(v,depth+1) for v in value[:100])
    if isinstance(value,dict):return any(refers_tmdb(v,depth+1) for v in list(value.values())[:100])
    return False

def print_contract(media,c,decision):
    if c is None:return media+': '+decision
    keys=','.join(sorted(k for k,v in c.pairs))
    actions=','.join(c.actions) or 'unreviewed literal mode'
    placeholders=','.join(sorted({PH.fullmatch(v)[1].lower() for k,v in c.pairs if PH.fullmatch(v)}))
    return f'{media}: {decision}; fields [{keys}]; recognised action labels [{actions}]; placeholders [{placeholders}]'

def matching_dispatch(entry,wanted):
    """Report source line anchors for recognised action labels only.
    No source bodies, constants, provider URL, credentials or arbitrary names.
    """
    tree=ast.parse(entry)
    parents={ch:n for n in ast.walk(tree) for ch in ast.iter_child_nodes(n)}
    result=set()
    for n in ast.walk(tree):
        if not isinstance(n,ast.Compare):continue
        literals={x.value.lower() for x in ast.walk(n) if isinstance(x,ast.Constant) and isinstance(x.value,str) and x.value.lower() in wanted}
        if not literals:continue
        # Only comparisons involving incoming parameter values, not unrelated strings.
        fields={x.value for x in ast.walk(n) if isinstance(x,ast.Constant) and isinstance(x.value,str) and x.value in ('action','mode','info','type','mediatype','dbtype')}
        names={x.id for x in ast.walk(n) if isinstance(x,ast.Name)}
        if not fields and not names&{'action','mode','info','params','param','media_type','dbtype','type'}:continue
        for action in literals:result.add((action,n.lineno))
    return sorted(result)[:30]

def literal_dispatch_anchors(entry,candidates):
    """Match exact route literals to source comparisons in memory; report field/line only."""
    pairs={(k,v) for c in candidates for k,v in c.pairs if k in ('action','mode','info') and not PH.fullmatch(v)}
    result=set()
    for node in ast.walk(ast.parse(entry)):
        if not isinstance(node,ast.Compare):continue
        names={x.id for x in ast.walk(node) if isinstance(x,ast.Name)}
        literals={x.value for x in ast.walk(node) if isinstance(x,ast.Constant) and isinstance(x.value,str)}
        numeric={str(x.value) for x in ast.walk(node) if isinstance(x,ast.Constant) and type(x.value) is int}
        for field,value in pairs:
            if (field in names or field in literals) and (value in literals or value in numeric):
                result.add((field,node.lineno))
    return sorted(result)[:30]

def inspect(z):
    definitions=[];entry=[];names=set()
    for m in z.infolist():
        parts=safe_parts(m.filename)
        if not parts or m.is_dir():continue
        if m.filename in names:raise ValueError('Duplicate backup member')
        names.add(m.filename)
        if player_member(parts):definitions.append(m)
        if parts[-5:]==('addons',ADDON,'resources','lib','entry.py'):entry.append(m)
    if len(definitions)>MAX_DEFS:raise ValueError('Too many definitions')
    found={'movie':set(),'episode':set()};reports=set();unreadable=0
    for m in definitions:
        try:
            d=json.loads(bounded_read(z,m,MAX_MEMBER),object_pairs_hook=unique_pairs)
            if not isinstance(d,dict):raise ValueError('Bad player definition')
            for media in ('movie','episode'):
                route=d.get('play_'+media)
                if route is None or not (refers_tmdb(route) or refers_tmdb(d.get('plugin'))):continue
                c,decision=contract(route,media)
                reports.add(print_contract(media,c,decision))
                if c:found[media].add(c)
        except (ValueError,TypeError,UnicodeError,RuntimeError,zipfile.BadZipFile,RecursionError):unreadable+=1
    lines=[f'Player definitions examined: {len(definitions)}; unreadable: {unreadable}']
    lines.extend(sorted(reports))
    for media,candidates in found.items():
        lines.append(f'{media} distinct direct identity candidates: {len(candidates)}')
        if len(candidates)==1:
            c=next(iter(candidates));sample={'tmdb':123456}
            if media=='episode':sample.update(season=2,episode=3)
            for k,v in c.pairs:
                m=PH.fullmatch(v)
                if m and m[1].lower() in METADATA:sample[m[1].lower()]='2000' if m[1].lower()=='year' else 'fixture'
            try:render(c,sample);lines.append(media+' exact synthetic request binding: PASS')
            except ValueError:lines.append(media+' exact synthetic request binding: HOLD')
    if len(entry)==1:
        data=bounded_read(z,entry[0],1000000)
        if hashlib.sha256(data).hexdigest().startswith(EXPECTED_ENTRY):
            lines.append('Installed backup entry.py fingerprint: matches reviewed 1.1.382')
            wanted={a for candidates in found.values() for c in candidates for a in c.actions}
            for action,line in matching_dispatch(data,wanted):lines.append(f'Recognised dispatcher comparison: {action}, line {line}')
            for field,line in literal_dispatch_anchors(data,[c for candidates in found.values() for c in candidates]):lines.append(f'Exact candidate literal dispatcher comparison: {field}, line {line}')
        else:lines.append('Installed backup entry.py fingerprint: differs; HOLD')
    else:lines.append('Installed backup entry.py fingerprint: unavailable; HOLD')
    lines.append('Request contract only: no stream resolution, playback or child permissions.')
    return lines

def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--backup',required=True)
    arg=parser.parse_args()
    try:
        with zipfile.ZipFile(arg.backup) as z:lines=inspect(z)
    except Exception:print('HOLD: backup inspection could not be completed.');return 1
    print('PETFLIX exact adult playback request contract')
    for line in lines:print(line)
    return 0
if __name__=='__main__':raise SystemExit(main())
