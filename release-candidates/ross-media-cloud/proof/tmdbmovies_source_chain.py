"""Bounded, redacted source-chain extraction from the installed backup.

Follows the exact adult list_sources call, local imports and static callback
modes. Never imports/executes backup code, reads userdata/settings, resolves
streams or prints arbitrary literals. Static evidence is NOT source provenance.
"""
import argparse
import ast
import copy
import hashlib
import re
import zipfile
from pathlib import PurePosixPath

from tmdbmovies_direct_contract import ADDON, EXPECTED_ENTRY, bounded_read, safe_parts
from tmdbmovies_adult_playback import mode_matches

MAX_FILE = 1_000_000
MAX_FILES = 1200
MAX_BYTES = 16_000_000
MAX_FUNCTIONS = 12
MAX_DEPTH = 4
ENTRY = 'resources/lib/entry.py'
IDENTITY_KEYS = {
    'id','tmdb','tmdb_id','tmdbid','imdb','imdb_id','imdbid','tvdb','tvdb_id',
    'movie','tv','show','episode','season','season_number','episode_number',
    'episode_id','show_id','movie_id','title','name','tv_show_title','tvshow_title',
    'showname','year','date','air_date','release_date','type','mediatype',
    'media_type','provider','provider_id','source','source_id','stream','stream_id',
    'file','file_id','path','url','link','info','video','listitem','handle',
    'mode','action','params','sources','streams','files','results','items',
    'filename','size','selected','playable','IsPlayable','uniqueid','uniqueids',
}
SAFE_NAME = re.compile(r'[A-Za-z_][A-Za-z_0-9]{0,62}\Z')
RELEVANT = re.compile(
    r'(?:source|stream|resolv|play|select|provider|search|scrap|episode|season|movie|'
    r'tmdb|imdb|title|file|link|meta|identity|result|match|url|mode|callback|'
    r'addDirectoryItem|setPath|setInfo|setUniqueIDs|listitem|dispatch|params)',
    re.I,
)

class Hold(ValueError):
    pass


def label(value):
    return value if isinstance(value,str) and SAFE_NAME.fullmatch(value) else 'redacted_name'


class Redact(ast.NodeTransformer):
    """No literal source/credential values, arbitrary strings, or numeric tokens."""
    def visit_Constant(self,node):
        value=node.value
        if isinstance(value,str) and value in IDENTITY_KEYS:
            return node
        if value is None or type(value) is bool or type(value) is int and value in (-1,0,1,2):
            return node
        return ast.copy_location(ast.Constant('<redacted>'),node)
    def visit_Name(self,node):
        node.id=label(node.id)
        return node
    def visit_Attribute(self,node):
        node.attr=label(node.attr)
        return self.generic_visit(node)
    def visit_keyword(self,node):
        if node.arg is not None:node.arg=label(node.arg)
        return self.generic_visit(node)


def render(node,limit=260):
    try:
        # Redact before unparsing (including f-string literals).
        text=ast.unparse(Redact().visit(copy.deepcopy(node))).replace('\n',' ')
        return text[:limit]+(' …' if len(text)>limit else '')
    except (ValueError,TypeError,RecursionError):
        return '<unavailable expression>'


def dotted(node):
    if isinstance(node,ast.Name):return node.id
    if isinstance(node,ast.Attribute):
        base=dotted(node.value)
        return base+'.'+node.attr if base else None
    return None


def local_nodes(fn):
    """Walk only this function's scope; do not include an unrelated nested body."""
    stack=list(reversed(fn.body))
    while stack:
        node=stack.pop()
        yield node
        if not isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef,ast.Lambda)):
            stack.extend(reversed(list(ast.iter_child_nodes(node))))


class Index:
    def __init__(self,z):
        self.z=z
        self.members={}
        self.cache={}
        self.bytes=0
        self.prefix=None
        entry=[]
        for m in z.infolist():
            parts=safe_parts(m.filename)
            if parts and not m.is_dir() and parts[-5:]==('addons',ADDON,'resources','lib','entry.py'):
                entry.append((parts,m))
        if len(entry)!=1:
            raise Hold('EXACT_ENTRY_UNAVAILABLE')
        parts,member=entry[0]
        self.prefix=parts[:-3]
        for m in z.infolist():
            parts=safe_parts(m.filename)
            if not parts or m.is_dir() or parts[:len(self.prefix)]!=self.prefix:continue
            local=parts[len(self.prefix):]
            if local[:2]!=('resources','lib') or len(local)>9 or not local[-1].endswith('.py'):continue
            # Restrict output and import lookup to ordinary module names.
            if not all(SAFE_NAME.fullmatch(p) for p in (*local[:-1],local[-1][:-3])):continue
            path='/'.join(local)
            if path in self.members:raise Hold('DUPLICATE_SOURCE_MEMBER')
            self.members[path]=m
        # The backup is parsed lazily and only inside the installed add-on.
        if len(self.members)>MAX_FILES:raise Hold('SOURCE_FILE_COUNT_BUDGET')
        raw=bounded_read(z,member,MAX_FILE)
        if not hashlib.sha256(raw).hexdigest().startswith(EXPECTED_ENTRY):
            raise Hold('ENTRY_FINGERPRINT_MISMATCH')
        self.bytes=len(raw)
        self.cache[ENTRY]=(ast.parse(raw),hashlib.sha256(raw).hexdigest()[:16])

    def module(self,path):
        if path not in self.members:return None
        if path in self.cache:return self.cache[path]
        m=self.members[path]
        if m.file_size>MAX_FILE or self.bytes+m.file_size>MAX_BYTES:
            raise Hold('SOURCE_READ_BUDGET')
        data=bounded_read(self.z,m,MAX_FILE)
        self.bytes+=len(data)
        try:tree=ast.parse(data)
        except (SyntaxError,ValueError,RecursionError):
            return None
        result=(tree,hashlib.sha256(data).hexdigest()[:16])
        self.cache[path]=result
        return result

    def functions(self,path,name):
        mod=self.module(path)
        if mod is None:return []
        return [f for f in mod[0].body if isinstance(f,(ast.FunctionDef,ast.AsyncFunctionDef)) and f.name==name]

    def module_paths(self,current,name,level=0):
        chunks=name.split('.') if name else []
        if not all(SAFE_NAME.fullmatch(x) for x in chunks):return []
        if level:
            base=current.split('/')[:-1]
            if level-1>len(base):return []
            names=[base[:len(base)-(level-1)]+chunks]
        else:
            names=[chunks]
            if chunks[:2]!=['resources','lib']:
                names.append(['resources']+chunks)
                names.append(['resources','lib']+chunks)
                names.append(current.split('/')[:-1]+chunks)
        paths=set()
        for parts in names:
            if not parts:continue
            base='/'.join(parts)
            for path in (base+'.py',base+'/__init__.py'):
                if path in self.members:paths.add(path)
        return sorted(paths)

    def imports(self,path,fn):
        tree=self.module(path)[0]
        # Include module-level imports, imports inside top-level conditionals
        # and the selected local scope; not imports in unrelated functions.
        def module_nodes(nodes):
            for n in nodes:
                if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)):continue
                yield n
                yield from module_nodes(ast.iter_child_nodes(n))
        for n in list(module_nodes(tree.body))+list(local_nodes(fn)):
            if isinstance(n,(ast.Import,ast.ImportFrom)):yield n

    def resolve(self,path,fn,call):
        name=dotted(call.func)
        if not name:return []
        bits=name.split('.')
        targets=set()
        if len(bits)==1:
            for f in self.functions(path,name):targets.add((path,f))
        for imp in self.imports(path,fn):
            if isinstance(imp,ast.ImportFrom):
                for a in imp.names:
                    alias=a.asname or a.name
                    if alias!=bits[0]:continue
                    mod=imp.module or ''
                    if len(bits)==1:
                        for target in self.module_paths(path,mod,imp.level):
                            for f in self.functions(target,a.name):targets.add((target,f))
                    elif len(bits)>1:
                        child='.'.join(filter(None,[mod,a.name,*bits[1:-1]]))
                        for target in self.module_paths(path,child,imp.level):
                            for f in self.functions(target,bits[-1]):targets.add((target,f))
            else:
                for a in imp.names:
                    alias=a.asname or a.name.split('.')[0]
                    if alias!=bits[0] or len(bits)<2:continue
                    remaining=bits[1:-1]
                    if not a.asname:
                        prefix=a.name.split('.')[1:]
                        if remaining[:len(prefix)]!=prefix:continue
                        remaining=remaining[len(prefix):]
                    child='.'.join([a.name,*remaining])
                    for target in self.module_paths(path,child):
                        for f in self.functions(target,bits[-1]):targets.add((target,f))
        return sorted(targets,key=lambda x:(x[0],x[1].lineno))

    def unique_definition(self,name):
        found=[]
        # Fallback only when exact imported binding was not found. Such a
        # definition is reported as an unbound candidate, not an actual call.
        for path in self.members:
            for f in self.functions(path,name):found.append((path,f))
            if len(found)>1:break
        return found


def signature(fn):
    args=fn.args
    return label(fn.name)+'('+', '.join(label(a.arg) for a in (*args.posonlyargs,*args.args,*args.kwonlyargs))+')'


def keywords(node):
    return {n.value for n in ast.walk(node) if isinstance(n,ast.Constant)
            and isinstance(n.value,str) and n.value in IDENTITY_KEYS}


def interesting(node):
    return bool(keywords(node) or any(
        RELEVANT.search(n.id if isinstance(n,ast.Name) else n.attr)
        for n in ast.walk(node) if isinstance(n,(ast.Name,ast.Attribute))))


def expression_rows(fn,limit):
    rows=[]
    for node in local_nodes(fn):
        level=None;expr=None
        if isinstance(node,ast.If):level='if';expr=node.test
        elif isinstance(node,(ast.For,ast.AsyncFor)):level='for';expr=node.iter
        elif isinstance(node,ast.Return):level='return';expr=node.value
        elif isinstance(node,(ast.Assign,ast.AnnAssign,ast.AugAssign)):
            level='assign';expr=node
        elif isinstance(node,ast.Expr) and isinstance(node.value,ast.Call):
            level='call';expr=node.value
        if expr is not None and (level=='return' or interesting(expr)):
            rows.append((node.lineno,level,render(expr)))
    # Prioritize the final return and source/URL/identity expressions, but
    # preserve source order for reading the actual selected function.
    if len(rows)>limit:
        def score(row):
            _,role,expr=row
            if re.search(r'setResolvedUrl|\.play\(|setPath|setUniqueIDs|source_id|file_id|provider_id|stream_id|episode_id',expr,re.I):return 4
            if re.search(r'tmdb|imdb|season|episode|source|stream|resolv|callback|mode|url',expr,re.I):return 3
            if role=='return':return 2
            return 1
        chosen=sorted(rows,key=lambda row:(-score(row),row[0]))[:limit]
        return sorted(chosen),len(rows)-limit
    return rows,0


def callback_modes(fn):
    # Only static values associated with a mode field. Values remain in memory
    # and are never printed; match exact comparisons in the verified entry.
    result=set()
    for node in local_nodes(fn):
        pairs=[]
        if isinstance(node,ast.Dict):
            pairs=zip(node.keys,node.values)
        elif isinstance(node,ast.Call):
            pairs=[(ast.Constant(k.arg),k.value) for k in node.keywords if k.arg]
        # Also recognize a literal query fragment used in a callback. Do not
        # print or return that fragment, only match the mode locally.
        if isinstance(node,ast.Constant) and isinstance(node.value,str) and len(node.value)<=4096:
            for m in re.finditer(r'(?:[?&])mode=([A-Za-z0-9_-]{1,48})(?=[&#]|$)',node.value):
                result.add(m[1])
        for k,v in pairs:
            if (isinstance(k,ast.Constant) and k.value=='mode' and isinstance(v,ast.Constant)
                    and type(v.value) in (str,int) and 0<len(str(v.value))<=64):
                result.add(str(v.value))
    return result


def trace(z):
    index=Index(z)
    entry,fp=index.module(ENTRY)
    roots=index.functions(ENTRY,'run_plugin')
    if len(roots)!=1:raise Hold('RUN_PLUGIN_NOT_UNIQUE')
    run=roots[0]
    # The actual saved template was already matched to entry branch line 1806.
    # Require the list_sources invocation inside that exact branch; never
    # choose a different same-named search function by guesswork.
    branch=[n for n in local_nodes(run) if isinstance(n,ast.If) and n.lineno==1806]
    if len(branch)!=1:raise Hold('REVIEWED_MODE_BRANCH_UNAVAILABLE')
    calls=[c for stmt in branch[0].body for c in ast.walk(stmt)
           if isinstance(c,ast.Call) and (dotted(c.func) or '').split('.')[-1]=='list_sources']
    if len(calls)!=1:raise Hold('REVIEWED_LIST_SOURCES_CALL_UNAVAILABLE')
    roots=index.resolve(ENTRY,run,calls[0])
    binding='exact local definition/import'
    if not roots:
        roots=index.unique_definition('list_sources')
        binding='unique definition candidate; import binding NOT proven'
    if len(roots)!=1:raise Hold('LIST_SOURCES_DEFINITION_NOT_UNIQUE')
    queue=[(roots[0][0],roots[0][1],0,binding)]
    seen=set()
    mapped_modes=set()
    lines=['Entry fingerprint: '+fp,
           'Reviewed mode branch L1806: '+render(calls[0]),
           'list_sources binding: '+binding]
    while queue and len(seen)<MAX_FUNCTIONS:
        path,fn,depth,via=queue.pop(0)
        key=(path,fn.lineno,fn.name)
        if key in seen:continue
        seen.add(key)
        digest=index.module(path)[1]
        lines.append('')
        lines.append(path+' sha256:'+digest+' L'+str(fn.lineno)+' '+signature(fn))
        lines.append('  reached via '+via)
        fields=sorted({key for n in local_nodes(fn) if isinstance(n,ast.Constant)
                       and isinstance(n.value,str) and n.value in IDENTITY_KEYS for key in [n.value]})
        lines.append('  field labels: '+(', '.join(fields) or 'none'))
        rows,omitted=expression_rows(fn,34 if depth==0 else 16)
        for lineno,role,expr in rows:
            lines.append('  L'+str(lineno)+' '+role+' '+expr)
        if omitted:lines.append('  '+str(omitted)+' other relevant statements omitted')
        if depth>=MAX_DEPTH:continue
        unresolved=set()
        for call in (n for n in local_nodes(fn) if isinstance(n,ast.Call)):
            name=dotted(call.func)
            if not name or not RELEVANT.search(name):continue
            targets=index.resolve(path,fn,call)
            if len(targets)==1:
                other,target=targets[0]
                if (other,target.lineno,target.name) not in seen:
                    queue.append((other,target,depth+1,'call L'+str(call.lineno)+' '+label(name.split('.')[-1])))
            elif name.split('.')[-1] not in {'get','append','setProperty','setInfo','setPath','ListItem','urlencode'}:
                unresolved.add((call.lineno,label(name.split('.')[-1]),len(targets)))
        if unresolved:
            lines.append('  other/dynamic calls (not traced): '+', '.join(
                f'{name}@{line}' for line,name,_ in sorted(unresolved)[:12]))
        for mode in callback_modes(fn):
            if mode in mapped_modes:continue
            mapped_modes.add(mode)
            matches=[n for n in local_nodes(run) if isinstance(n,ast.If) and mode_matches(n.test,mode)]
            if len(matches)!=1:continue
            cb=matches[0]
            lines.append('  static callback mode -> entry branch L'+str(cb.lineno))
            for stmt in cb.body:
                for call in ast.walk(stmt):
                    if not isinstance(call,ast.Call):continue
                    targets=index.resolve(ENTRY,run,call)
                    if len(targets)==1:
                        other,target=targets[0]
                        queue.append((other,target,depth+1,'callback branch L'+str(cb.lineno)))
    lines.extend(['','Functions traced: '+str(len(seen)),
                  'Additional queued functions: '+str(len({(p,f.lineno,f.name) for p,f,d,v in queue if (p,f.lineno,f.name) not in seen})),
                  'Static source evidence only. No stream identity, authorization or child playback inferred.'])
    return lines


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--backup',required=True)
    arg=parser.parse_args()
    print('PETFLIX exact TMDb Movies source chain (read-only)')
    try:
        with zipfile.ZipFile(arg.backup) as z:lines=trace(z)
    except Hold as exc:
        print('HOLD: '+str(exc));return 1
    except Exception:
        print('HOLD: source chain could not be inspected; no backup contents exposed.');return 1
    for line in lines:print(line)
    return 0


if __name__=='__main__':raise SystemExit(main())
