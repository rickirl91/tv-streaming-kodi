"""Read-only exact adult player route contract proof for TMDb Movies.

Uses only TMDb Helper player definitions and the reviewed TMDb Movies entry.py
from a local backup. Never executes installed code, prints a raw route or reads
settings. A direct identity-bearing request is not a verified stream and must
not itself authorize child playback.
"""
import argparse,ast,hashlib,json,re,zipfile
from dataclasses import dataclass
from pathlib import PurePosixPath
from urllib.parse import parse_qsl,quote,quote_plus,urlsplit,urlunsplit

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
# TMDb Helper Player Function / Available Keys: {tmdb} is TMDb for
# both kinds; {id} is TMDb for movies but TVDb for episodes.
# Do not assume the provider ID system from the destination field name.
IDENTITY={'tmdb','id'}
# The backup has a distinct show-name parameter in its episode route. Only
# conventional show/title aliases are candidates; never allow arbitrary keys.
SHOW_TITLE_FIELDS={'show','tvshow','series'}|{prefix+sep+suffix for prefix in ('show','tvshow','tv_show','series','tv') for sep in ('','_') for suffix in ('title','name')}
TITLE_FIELDS={'title','name','originaltitle','original_title','showname','clearname','tvshowtitle'}|SHOW_TITLE_FIELDS
TITLE_KEYS={'title','name','originaltitle','showname','clearname','tvshowtitle'}
METADATA_KEYS=TITLE_KEYS|{'year','showyear','imdb','tvdb','language'}
FIELDS|=TITLE_FIELDS|{'showyear'}
PH=re.compile(r'\{([A-Za-z_][A-Za-z_0-9]{0,40}(?:\+)?)\}\Z')
# Only standard URL encodings; do not allow custom substitutions, double
# encoding, source URLs, artwork or action values derived from metadata.
ENCODABLE=TITLE_KEYS
def placeholder(value):
    m=PH.fullmatch(value)
    if not m:return None,None
    key=m[1]
    if key.endswith('_url+'):return key[:-5],'plus'
    if key.endswith('_url'):return key[:-4],'percent'
    return key,'plain'

def metadata_binding(field,key,encoding):
    if field in SHOW_TITLE_FIELDS:
        return key in {'showname','clearname','tvshowtitle','originaltitle'} and (encoding=='plain' or key in ENCODABLE)
    if field in TITLE_FIELDS:return key in TITLE_KEYS and (encoding=='plain' or key in ENCODABLE)
    if encoding!='plain':return False
    return key in {
        'year':{'year','showyear'}, 'showyear':{'showyear'},
        'imdb':{'imdb'}, 'imdb_id':{'imdb'},
        'tvdb':{'tvdb'}, 'tvdb_id':{'tvdb'},
        'language':{'language'},
    }.get(field,set())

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

def parse_direct(raw):
    """Return the bounded route shape, including HOLD routes, for private analysis."""
    uri=one_route(raw)
    if uri is None:return None,'MULTI_STEP_OR_COMPLEX'
    if len(uri)>MAX_TEMPLATE or any(ord(c)<32 or ord(c)==127 or c=='|' for c in uri):return None,'INVALID_ROUTE'
    try:
        p=urlsplit(uri)
        if p.scheme!='plugin' or p.netloc!=ADDON:return None,'NOT_TMDB_MOVIES'
        if p.fragment or p.path not in KNOWN_PATHS:return None,'UNREVIEWED_PATH'
        # '+' inside a literal {title_url+} is template syntax, not a
        # form-encoded space. All other '+' characters get normal decoding.
        query=re.sub(r'\{([A-Za-z_][A-Za-z_0-9]{0,40}_url)\+\}',r'{\1%2B}',p.query)
        pairs=tuple(parse_qsl(query,keep_blank_values=True,strict_parsing=True,max_num_fields=24,errors='strict'))
        if not pairs or len(set(k for k,v in pairs))!=len(pairs):return None,'INVALID_FIELDS'
        return (p.path,pairs),'PARSED'
    except (ValueError,TypeError,UnicodeError,RecursionError):return None,'INVALID_ROUTE'

def contract(raw,media):
    if media not in ('movie','episode'):return None,'INVALID_KIND'
    parsed,decision=parse_direct(raw)
    if parsed is None:return None,decision
    path,pairs=parsed
    try:
        ids=[];seasons=[];episodes=[];actions=[]
        for key,val in pairs:
            k=key.lower()
            if k not in FIELDS or key!=k:return None,'UNREVIEWED_FIELD'
            m=PH.fullmatch(val)
            if m:
                key,encoding=placeholder(val)
                if k in ID_KEYS and encoding=='plain':
                    if key=='tmdb' or (key=='id' and media=='movie'):ids.append(k)
                    else:return None,'AMBIGUOUS_PROVIDER_ID'
                elif k in SEASON_KEYS and encoding=='plain' and key=='season':seasons.append(k)
                elif k in EPISODE_KEYS and encoding=='plain' and key=='episode':episodes.append(k)
                elif metadata_binding(k,key,encoding) and (k not in SHOW_TITLE_FIELDS or media=='episode'):pass
                else:return None,'UNREVIEWED_PLACEHOLDER'
            elif k in ID_KEYS|SEASON_KEYS|EPISODE_KEYS|{'show_id','movie_id','episode_id','imdb','imdb_id','tvdb','tvdb_id'}:return None,'STATIC_IDENTITY'
            elif not SAFE_LITERAL.fullmatch(val):return None,'UNREVIEWED_LITERAL'
            if k in ('action','mode','info','type','mediatype','dbtype'):
                if m:return None,'DYNAMIC_ACTION'
                if 'search' in val.lower():return None,'SEARCH_ROUTE'
                if (media=='movie' and val.lower() in {'episode','tv','tvshow','play_episode','playepisode','play_tv','play_tvshow'}) or (media=='episode' and val.lower() in {'movie','movies','play_movie','playmovie'}):
                    return None,'MEDIA_KIND_MISMATCH'
                if val.lower() in ACTIONS:actions.append(val.lower())
        if len(ids)!=1:return None,'EXACT_TMDB_BINDING_MISSING'
        if media=='episode' and (len(seasons)!=1 or len(episodes)!=1):return None,'EXACT_EPISODE_BINDING_MISSING'
        if media=='movie' and (seasons or episodes):return None,'MIXED_IDENTITY'
        # This is deliberately not a dispatch allowlist: numeric/custom modes
        # can be legitimate but need a review of the implementing function.
        return Contract(media,path,pairs,tuple(sorted(set(actions)))),'DIRECT_ID_CANDIDATE'
    except (ValueError,TypeError,UnicodeError,RecursionError):return None,'INVALID_ROUTE'

def render(c,identity):
    """Build a bounded candidate route for test fixtures, never dispatch it.

    A route validated against an actual source must also have a fresh parental
    authorization and verified final-source provenance before any child use.
    """
    required={'tmdb'}|({'season','episode'} if c.media=='episode' else set())
    if not isinstance(identity,dict) or not required.issubset(identity) or set(identity)-required-METADATA_KEYS:raise ValueError('Identity fields missing')
    for k in required:
        n=identity[k]
        if type(n) is not int or not 1<=n<=(100 if k=='season' else 1000 if k=='episode' else 999999999):raise ValueError('Invalid identity')
    out=[];encoded=[]
    for k,v in c.pairs:
        encoding='plain'
        m=PH.fullmatch(v)
        if m:
            ph,encoding=placeholder(v)
            source='tmdb' if k in ID_KEYS else 'season' if k in SEASON_KEYS else 'episode' if k in EPISODE_KEYS else ph
            value=identity.get(source)
            if source not in required:
                if type(value) not in (str,int) or not str(value) or len(str(value))>220 or any(ord(x)<32 or ord(x)==127 for x in str(value)):raise ValueError('Missing metadata')
            v=str(value)
        out.append((k,v))
        enc=quote if encoding=='percent' else quote_plus
        # Encode metadata exactly once. Never interpolate a raw title into a route.
        encoded.append(quote(k,safe='')+'='+enc(v,safe=''))
    route=urlunsplit(('plugin',ADDON,c.path,'&'.join(encoded),''))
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

# No unknown names or literal parameter values are printed. A private token
# could be disguised as an arbitrary field name or placeholder identifier.
REPORT_KEYS=IDENTITY|{'season','episode'}|METADATA_KEYS|{'epid','eptmdb','epimdb','trakt','slug','poster','fanart','thumbnail','plot','now','tmdb_id','tmdbid','season_number','episode_number','type','mediatype','dbtype'}

def route_shape(raw):
    parsed,_=parse_direct(raw)
    if not parsed:return None
    path,pairs=parsed
    labels=[]
    for field,value in pairs:
        k=field if field in FIELDS else '(unknown field)'
        if PH.fullmatch(value):
            key,encoding=placeholder(value)
            if key not in REPORT_KEYS:key='(unknown variable)'
            label=key+(':'+encoding if encoding!='plain' else '')
        else:label='(literal withheld)'
        labels.append(k+'='+label)
    return ', '.join(labels)

def print_contract(media,c,decision):
    if c is None:return media+': '+decision
    keys=','.join(sorted(k for k,v in c.pairs))
    actions=','.join(c.actions) or 'unreviewed literal mode'
    placeholders=','.join(sorted({PH.fullmatch(v)[1] for k,v in c.pairs if PH.fullmatch(v)}))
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

def param_read_anchors(entry,fields):
    # Report only exact .get() or subscript access on the incoming params
    # mapping. This is a source anchor, not proof of actual media semantics.
    result=set()
    for node in ast.walk(ast.parse(entry)):
        value=None
        if isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute) and node.func.attr=='get' and isinstance(node.func.value,ast.Name) and node.func.value.id=='params' and node.args:
            value=node.args[0]
        elif isinstance(node,ast.Subscript) and isinstance(node.value,ast.Name) and node.value.id=='params':
            value=node.slice
        if isinstance(value,ast.Constant) and isinstance(value.value,str) and value.value in fields:
            result.add((value.value,node.lineno))
    return sorted(result)[:50]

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
    found={'movie':set(),'episode':set()};reports=set();unreadable=0;direct_shapes=set()
    for m in definitions:
        try:
            d=json.loads(bounded_read(z,m,MAX_MEMBER),object_pairs_hook=unique_pairs)
            if not isinstance(d,dict):raise ValueError('Bad player definition')
            for media in ('movie','episode'):
                route=d.get('play_'+media)
                if route is None or not (refers_tmdb(route) or refers_tmdb(d.get('plugin'))):continue
                c,decision=contract(route,media)
                if d.get('substitute'):
                    c=None;decision='CUSTOM_SUBSTITUTION_REVIEW'
                reports.add(print_contract(media,c,decision))
                shape=route_shape(route)
                if shape:reports.add(media+' direct template fields: '+shape)
                parsed,_=parse_direct(route)
                if parsed:direct_shapes.add(Contract(media,*parsed,()))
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
                if m:
                    key,_=placeholder(v)
                    if key in METADATA_KEYS:sample[key]='2000' if key in ('year','showyear') else 'fixture'
            try:render(c,sample);lines.append(media+' exact synthetic request binding: PASS')
            except ValueError:lines.append(media+' exact synthetic request binding: HOLD')
    if len(entry)==1:
        data=bounded_read(z,entry[0],1000000)
        if hashlib.sha256(data).hexdigest().startswith(EXPECTED_ENTRY):
            lines.append('Installed backup entry.py fingerprint: matches reviewed 1.1.382')
            wanted={a for candidates in found.values() for c in candidates for a in c.actions}
            for action,line in matching_dispatch(data,wanted):lines.append(f'Recognised dispatcher comparison: {action}, line {line}')
            for field,line in literal_dispatch_anchors(data,direct_shapes):lines.append(f'Exact template literal dispatcher comparison (source only): {field}, line {line}')
            keys={k for shape in direct_shapes for k,v in shape.pairs if k in FIELDS}
            for field,line in param_read_anchors(data,keys):lines.append(f'Installed entry parameter read: {field}, line {line}')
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
