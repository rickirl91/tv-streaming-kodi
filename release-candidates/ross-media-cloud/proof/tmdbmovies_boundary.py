"""Exact installed TMDb Movies resolution-boundary probe. Static, read-only, no add-on execution.
The report includes only bounded, redacted AST expressions and source fingerprints.
It deliberately does not attempt to resolve streams or expose source URLs or settings.
"""
import argparse,ast,copy,hashlib,re,zipfile
from pathlib import PurePosixPath
TARGETS={
 'resources/lib/entry.py':'bcf6ea1b40656c03',
 'resources/lib/cloud/debrid.py':'a7826504a5fac3b0',
 'resources/lib/cloud/detonate.py':'f0efc7d4d57442ff'
}
KEYS={'id','tmdb','tmdb_id','tmdbid','imdb','imdb_id','imdbid','tvdb','tvdb_id','tvdbid','movie','tv','show','episode','season','season_number','episode_number','episode_id','show_id','movie_id','video_id','mediatype','media_type','type','title','name','year','date','air_date','release_date','url','file','path','source','stream','info','video','listitem','handle','isplayable','IsPlayable','plugin','profile'}
SAFE_NAME=re.compile(r'[A-Za-z_][A-Za-z_0-9]{0,79}\Z')
MAX_SOURCE=1000000

def safe_name(v):return v if isinstance(v,str) and SAFE_NAME.fullmatch(v) else 'redacted_name'

class Redactor(ast.NodeTransformer):
    def visit_Constant(self,node):
        val=node.value
        if isinstance(val,str):return ast.copy_location(ast.Constant(val if val in KEYS else '<redacted>'),node)
        if val is None or type(val) is bool or type(val) is int and val in (-1,0,1,2):return node
        return ast.copy_location(ast.Constant('<redacted>'),node)
    def visit_Name(self,node):
        node.id=safe_name(node.id);return node
    def visit_Attribute(self,node):
        node.attr=safe_name(node.attr);return self.generic_visit(node)
    def visit_keyword(self,node):
        if node.arg is not None:node.arg=safe_name(node.arg)
        return self.generic_visit(node)

def render(node):
    # Never unparse an original node; string/byte and numeric secrets are redacted.
    try:
        text=ast.unparse(Redactor().visit(copy.deepcopy(node))).replace('\n',' ')
        return text[:260]+(' …' if len(text)>260 else '')
    except (ValueError,TypeError,RecursionError):return '<expression unavailable>'

def attr(call):
    f=call.func
    return f.attr if isinstance(f,ast.Attribute) else f.id if isinstance(f,ast.Name) else ''

def native(call):
    if attr(call)=='setResolvedUrl':return True
    f=call.func
    return isinstance(f,ast.Attribute) and f.attr=='play' and isinstance(f.value,ast.Call) and isinstance(f.value.func,ast.Attribute) and f.value.func.attr=='Player' and isinstance(f.value.func.value,ast.Name) and f.value.func.value.id=='xbmc'

def names(node,ctx=ast.Load):
    return {n.id for n in ast.walk(node) if isinstance(n,ast.Name) and isinstance(n.ctx,ctx)}

def probe(data):
    tree=ast.parse(data)
    parent={child:n for n in ast.walk(tree) for child in ast.iter_child_nodes(n)}
    def owner(n):
        while n in parent:
            n=parent[n]
            if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)):return n
        return tree
    def scope(n,s):return owner(n) is s
    def signature(f):
        if f is tree:return '<module>'
        args=f.args
        return safe_name(f.name)+'('+', '.join(safe_name(a.arg) for a in list(args.posonlyargs)+list(args.args)+list(args.kwonlyargs))+')'
    calls=sorted((n for n in ast.walk(tree) if isinstance(n,ast.Call)),key=lambda n:n.lineno)
    anchors=[n for n in calls if native(n)]
    lines=[f'Native dispatch anchors: {len(anchors)}']
    for n in anchors[:8]:
        f=owner(n);selected=names(n)
        # Backward dependency slice within this exact scope; includes alternative
        # branches but cannot establish execution or actual stream identity.
        assigns=[x for x in ast.walk(f) if isinstance(x,(ast.Assign,ast.AnnAssign,ast.NamedExpr)) and x.lineno<n.lineno and scope(x,f)]
        chain=[]
        for a in sorted(assigns,key=lambda x:x.lineno,reverse=True):
            if names(a,ast.Store)&selected:
                chain.append(a);selected|=names(a)
                if len(chain)>=8:break
        lines.append('  '+signature(f)+' line '+str(n.lineno)+': '+render(n))
        for a in reversed(chain):lines.append('    L'+str(a.lineno)+' '+render(a))
        related=[x for x in calls if scope(x,f) and x.lineno<=n.lineno and attr(x) in {'setPath','setInfo','setUniqueIDs','setProperty','getSetting','setSetting','Session'}]
        for x in related[-6:]:lines.append('    L'+str(x.lineno)+' '+render(x))
        fields=sorted({x.value for x in ast.walk(f) if isinstance(x,ast.Constant) and isinstance(x.value,str) and x.value in KEYS})
        if fields:lines.append('    Recognised field literals: '+', '.join(fields[:32]))
    # Scan function names/parameters only for route entry points; no function
    # bodies unrelated to final dispatch, no URL or scraping configuration.
    route_functions=[f for f in ast.walk(tree) if isinstance(f,(ast.FunctionDef,ast.AsyncFunctionDef)) and re.search(r'(?:movie|episode|play|resolv|source|dispatch|router)',f.name,re.I)]
    if route_functions:
        lines.append('Route-related function signatures (maximum 20):')
        for f in route_functions[:20]:lines.append('  L'+str(f.lineno)+' '+signature(f))
    return lines

def inspect(z,targets=TARGETS):
    lines=[]
    for rel,expected in targets.items():
        tail=('addons','plugin.video.tmdbmovies',*PurePosixPath(rel).parts)
        matches=[i for i in z.infolist() if not i.is_dir() and tuple(PurePosixPath(i.filename).parts[-len(tail):])==tail]
        if len(matches)!=1 or matches[0].file_size>MAX_SOURCE or matches[0].flag_bits&1:
            lines.append(rel+': HOLD exact source member unavailable');continue
        data=z.read(matches[0]);actual=hashlib.sha256(data).hexdigest()
        if not actual.startswith(expected):
            lines.append(rel+': HOLD fingerprint mismatch; actual '+actual[:16]);continue
        lines.append(rel+' sha256:'+actual[:16])
        try:lines.extend(probe(data))
        except (SyntaxError,ValueError,TypeError,RecursionError):lines.append('  HOLD source could not be statically analysed')
    return lines

def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--backup',required=True)
    args=parser.parse_args()
    try:
        with zipfile.ZipFile(args.backup) as z:lines=inspect(z)
    except Exception:print('HOLD: backup inspection unavailable');return 1
    print('PETFLIX exact TMDb Movies 1.1.382 boundary report')
    for line in lines:print(line)
    print('Static source evidence only. No stream resolution or playback attempted.')
    return 0 if all('HOLD' not in line for line in lines) else 1

if __name__=='__main__':raise SystemExit(main())
