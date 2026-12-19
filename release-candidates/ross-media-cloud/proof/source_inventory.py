"""Read-only, bounded backup source inventory. Reports add-on IDs and source anchors, never player URLs or settings."""
import ast,hashlib,json,re,xml.etree.ElementTree as ET,zipfile
from collections import defaultdict
from pathlib import PurePosixPath
from urllib.parse import urlsplit

ADDON=re.compile(r'(?:plugin|script)\.[A-Za-z0-9._-]{1,100}\Z')
SAFE_PATH=re.compile(r'[A-Za-z0-9_.\-/]{1,200}\Z')
ROUTES=('play_movie','play_episode','search_movie','search_episode')
HELPER='plugin.video.themoviedb.helper'
EXCLUDE={'settings.xml','profiles.xml','sources.xml','passwords.xml'}
MAX_DEFS=500
MAX_SOURCE_FILES=300

def member(z,info,limit):
    if info.file_size>limit or info.flag_bits&1:raise ValueError('Unsafe backup member')
    return z.read(info)

def values(v,depth=0):
    if depth>8:return
    if isinstance(v,str):yield v
    elif isinstance(v,list):
        for x in v[:100]:yield from values(x,depth+1)
    elif isinstance(v,dict):
        for x in list(v.values())[:100]:yield from values(x,depth+1)

def plugin_id(s):
    if not isinstance(s,str) or len(s)>4096:return None
    if ADDON.fullmatch(s):return s
    if not s.startswith('plugin://'):return None
    try:
        # Everything except the add-on host is discarded. Never emit path/query credentials.
        host=urlsplit(s).netloc
        return host if ADDON.fullmatch(host) else None
    except ValueError:return None

def paths(name):
    if '\\' in name or name.startswith('/') or any(p in ('.','..') for p in name.split('/')):return None
    return PurePosixPath(name).parts

def source_anchors(data):
    try:tree=ast.parse(data)
    except (SyntaxError,ValueError,TypeError,UnicodeError,RecursionError):return set()
    anchors=set()
    for node in ast.walk(tree):
        if not isinstance(node,ast.Call):continue
        f=node.func
        if isinstance(f,ast.Attribute) and f.attr=='setResolvedUrl':anchors.add('setResolvedUrl')
        if isinstance(f,ast.Name) and f.id=='setResolvedUrl':anchors.add('setResolvedUrl')
        if isinstance(f,ast.Attribute) and f.attr=='play':
            # Only literal Kodi Player().play calls; generic .play is ambiguous.
            p=f.value
            if isinstance(p,ast.Call) and isinstance(p.func,ast.Attribute) and p.func.attr=='Player' and isinstance(p.func.value,ast.Name) and p.func.value.id=='xbmc':anchors.add('xbmc.Player.play')
    return anchors

def inspect_backup(z):
    definitions=[];addons=defaultdict(list);seen=set()
    for info in z.infolist():
        parts=paths(info.filename)
        if not parts or info.is_dir():continue
        if info.filename in seen:raise ValueError('Duplicate backup member')
        seen.add(info.filename)
        if len(parts)>=3 and parts[-1].endswith('.json') and parts[-3]==HELPER and parts[-2] in ('players','reconfigured_players') and 'addon_data' in parts[:-3]:
            definitions.append(info)
        elif len(parts)>=4 and parts[-1].endswith('.json') and HELPER in parts and 'players' in parts and 'addons' in parts:
            # Include bundled player definitions, not arbitrary userdata or settings.
            idx=parts.index(HELPER)
            if idx>0 and parts[idx-1]=='addons' and parts[idx+1:idx+3]==('resources','players'):definitions.append(info)
        if 'addons' in parts:
            i=parts.index('addons')
            if i+2<len(parts) and ADDON.fullmatch(parts[i+1]):
                addons[parts[i+1]].append((info,parts[i+2:]))
    if len(definitions)>MAX_DEFS:raise ValueError('Player definition capacity')
    routes=defaultdict(set);bad=0;unresolved=0
    for info in definitions:
        try:
            d=json.loads(member(z,info,262144))
            if not isinstance(d,dict):raise ValueError()
            declared=set(filter(None,(plugin_id(v) for v in values(d.get('plugin')))))
            found=False
            for field in ROUTES:
                if field not in d:continue
                route=set(filter(None,(plugin_id(v) for v in values(d[field]))))
                for aid in route|declared:
                    routes[aid].add(field)
                found|=bool(route|declared)
            if not found:unresolved+=1
        except (ValueError,TypeError,UnicodeError,RuntimeError,zipfile.BadZipFile,RecursionError):bad+=1
    lines=[f'Player definitions: {len(definitions)}; unreadable: {bad}; no recognised route: {unresolved}',f'Player add-on dependencies: {len(routes)}']
    for aid,fields in sorted(routes.items()):
        members=addons.get(aid,[]);xml=[m for m,p in members if p==('addon.xml',)]
        version='unknown'
        if len(xml)==1:
            try:
                root=ET.fromstring(member(z,xml[0],262144))
                v=root.get('version','')
                if root.get('id')==aid and re.fullmatch(r'[A-Za-z0-9.+~_-]{1,80}',v):version=v
            except (ValueError,ET.ParseError,RuntimeError,zipfile.BadZipFile):pass
        lines.append(f'{aid} {version}: '+', '.join(sorted(fields)))
        python=[(m,p) for m,p in members if p[-1].endswith('.py') and SAFE_PATH.fullmatch('/'.join(p)) and m.file_size<=512000]
        if len(python)>MAX_SOURCE_FILES:
            lines.append('  Source scan bounded; more than 300 Python files.');python=python[:MAX_SOURCE_FILES]
        matches=0
        for info,p in python:
            try:
                data=member(z,info,512000);anchors=source_anchors(data)
            except (ValueError,RuntimeError,zipfile.BadZipFile):continue
            if anchors:
                matches+=1
                if matches<=5:lines.append('  '+ '/'.join(p)+' ['+', '.join(sorted(anchors))+'] sha256:'+hashlib.sha256(data).hexdigest()[:16])
        lines.append(f'  Native resolution anchors: {matches} (source evidence only, not provenance or permission)')
    return lines
