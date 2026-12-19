"""Exact-request lock and experimental AST adaptation of list_sources.

The lock does NOT authorize streams or prove provider media identity. The
protected clone is compiled, never executed, with the installed backup source.
No original add-on file is patched, imported or distributed. A runtime adapter
must still isolate the provider client, avoid UI/cache side effects, acquire a
fresh parental grant and validate independent source identity before dispatch.
"""
import argparse
import ast
import copy
import hashlib
import re
import zipfile
from types import MappingProxyType
from urllib.parse import parse_qsl,urlsplit

from tmdbmovies_direct_contract import ADDON, bounded_read, safe_parts
from tmdbmovies_adult_playback import FIXTURES, load

PLAYER_PATH=('addons',ADDON,'resources','lib','playback','player.py')
PLAYER_SHA='bd28b8b053f69264'
FIELDS={'tmdb_id','imdb_id','season','episode','content_type','media_type','_alt_s','_alt_e'}
BASE_PARAM_FIELDS={'mode','type','tmdb_id','imdb_id','title','year','season','episode','tv_show_title'}
LOCK_NAME='_petflix_identity_lock'
MAX_FILE=1_000_000

class Hold(ValueError):
    """Fixed reason codes only."""


def need(ok,reason):
    if not ok:raise Hold(reason)


def number(value):
    if type(value) is int:return value
    if isinstance(value,str) and re.fullmatch(r'[1-9][0-9]{0,8}',value):return int(value)
    return None


class RequestLock:
    """Immutable original request, exact identity checks, no dispatch API."""
    __slots__=('_params','_identity','_authorized','_closed')
    abort_type=Hold
    def __init__(self,route,identity,kind,authorized):
        p=urlsplit(route)
        need(p.scheme=='plugin' and p.netloc==ADDON and p.path in ('','/') and not p.fragment,'INVALID_ORIGIN')
        pairs=parse_qsl(p.query,keep_blank_values=True,strict_parsing=True,max_num_fields=16)
        params=dict(pairs)
        need(len(params)==len(pairs) and set(params)<=BASE_PARAM_FIELDS
             and {'mode','type','tmdb_id','imdb_id','title'}<=set(params),'INVALID_REQUEST_FIELDS')
        need(kind in ('movie','episode') and callable(authorized),'INVALID_REQUEST_KIND')
        need(isinstance(identity,dict) and type(identity.get('tmdb')) is int
             and 1<=identity['tmdb']<=999999999
             and isinstance(identity.get('imdb'),str) and re.fullmatch(r'tt[0-9]{7,12}',identity['imdb'])
             and isinstance(identity.get('title'),str) and identity['title'],'INVALID_IDENTITY')
        need(number(params['tmdb_id'])==identity['tmdb'] and params['imdb_id']==identity['imdb']
             and params['title']==identity['title'],'REQUEST_IDENTITY_MISMATCH')
        if kind=='movie':
            need(params['type']=='movie' and not {'season','episode','tv_show_title'}&set(params)
                 and type(identity.get('year')) is int and number(params.get('year'))==identity['year'],'REQUEST_MOVIE_MISMATCH')
        else:
            need(params['type'] in ('episode','tv','tvshow') and 'year' not in params
                 and type(identity.get('season')) is int and 1<=identity['season']<=100
                 and type(identity.get('episode')) is int and 1<=identity['episode']<=1000
                 and isinstance(identity.get('showname'),str) and identity['showname']
                 and number(params.get('season'))==identity['season']
                 and number(params.get('episode'))==identity['episode']
                 and params.get('tv_show_title')==identity['showname'],'REQUEST_EPISODE_MISMATCH')
        self._params=MappingProxyType(params)
        self._identity=MappingProxyType({'kind':kind,'tmdb_id':identity['tmdb'],'imdb_id':identity['imdb'],
                                         'season':identity.get('season'),'episode':identity.get('episode')})
        self._authorized=authorized
        self._closed=False
        self._guard()

    def _guard(self):
        try:allowed=not self._closed and self._authorized() is True
        except Exception:allowed=False
        if not allowed:
            self._closed=True
            raise Hold('AUTHORIZATION_UNAVAILABLE')

    def check(self,field,value):
        self._guard()
        expected=self._identity
        ok=False
        if field=='tmdb_id':
            ok=number(value)==expected['tmdb_id']
        elif field=='imdb_id':
            ok=isinstance(value,str) and value==expected['imdb_id']
        elif field in ('season','episode','_alt_s','_alt_e'):
            canonical={'_alt_s':'season','_alt_e':'episode'}.get(field,field)
            ok=(value is None or type(value) is str and value=='') if expected['kind']=='movie' else number(value)==expected[canonical]
        elif field in ('content_type','media_type'):
            ok=isinstance(value,str) and value in (('movie',) if expected['kind']=='movie' else ('episode','tv','tvshow'))
        if not ok:
            self._closed=True
            raise Hold('IDENTITY_REWRITE_REJECTED')
        return value

    def deny_override(self):
        self._closed=True
        raise Hold('OVERRIDE_BLOCKED')

    def check_extra_arguments(self,positional,keywords):
        self._guard()
        if positional or keywords:
            self._closed=True
            raise Hold('UNREVIEWED_EXTRA_ARGUMENTS')

    def unpack(self,fields,values):
        # Never consume arbitrary iterators to inspect a simultaneous assignment.
        if not isinstance(values,(list,tuple)) or len(fields)!=len(values):
            self._closed=True;raise Hold('UNSUPPORTED_IDENTITY_UNPACK')
        for field,value in zip(fields,values):
            if field is not None:self.check(field,value)
        return values

    def bind(self,supplied,resolver_flag=None):
        self._guard()
        expected=dict(self._params)
        # Only the single source-reviewed resolver option may be present.
        if resolver_flag is not None:
            need(isinstance(resolver_flag,tuple) and len(resolver_flag)==2
                 and resolver_flag[0] in ('resolve_only','resolveonly','_resolve_only','__resolve_only','resolver_only')
                 and type(resolver_flag[1]) is str and resolver_flag[1] in ('true','1','yes'),'UNREVIEWED_RESOLVER_FLAG')
            need(resolver_flag[0] not in expected,'RESOLVER_FLAG_COLLISION')
            expected[resolver_flag[0]]=resolver_flag[1]
        if not isinstance(supplied,dict) or supplied!=expected:
            self._closed=True;raise Hold('PARAMETER_MUTATION_REJECTED')
        # Prevent local dictionary writes. This is a feasibility constraint,
        # not proof that downstream add-on globals or provider clients are isolated.
        return MappingProxyType(expected)

    def params(self):
        """For the reviewed test harness only; never a playable source."""
        self._guard();return dict(self._params)


def target_fields(target):
    return {n.id for n in ast.walk(target) if isinstance(n,ast.Name)
            and isinstance(n.ctx,ast.Store) and n.id in FIELDS}


def _call(method,*args):
    return ast.Call(func=ast.Attribute(value=ast.Name(id=LOCK_NAME,ctx=ast.Load()),
                                       attr=method,ctx=ast.Load()),args=list(args),keywords=[])


class IdentityRewrite(ast.NodeTransformer):
    """Wrap the actual identity assignments on a private clone, not the adult function."""
    def __init__(self):
        self.wrapped=[]
        self.unhandled=[]
    def visit_FunctionDef(self,node):return node
    visit_AsyncFunctionDef=visit_FunctionDef
    def visit_ClassDef(self,node):return node
    def visit_Lambda(self,node):return node

    def wrap(self,target,value,node):
        fields=target_fields(target)
        if not fields:return value
        if isinstance(target,ast.Name) and target.id in FIELDS:
            self.wrapped.append((node.lineno,target.id))
            return ast.copy_location(_call('check',ast.Constant(target.id),value),value)
        if isinstance(target,(ast.Tuple,ast.List)) and all(isinstance(x,ast.Name) for x in target.elts):
            names=[x.id if x.id in FIELDS else None for x in target.elts]
            self.wrapped.extend((node.lineno,name) for name in names if name is not None)
            return ast.copy_location(_call('unpack',ast.Tuple(elts=[ast.Constant(x) for x in names],ctx=ast.Load()),value),value)
        self.unhandled.append(node.lineno);return value

    def visit_Assign(self,node):
        self.generic_visit(node)
        if any(target_fields(x) for x in node.targets):
            if len(node.targets)!=1:self.unhandled.append(node.lineno)
            else:node.value=self.wrap(node.targets[0],node.value,node)
        return node

    def visit_AnnAssign(self,node):
        self.generic_visit(node)
        if node.value is not None:node.value=self.wrap(node.target,node.value,node)
        return node

    def visit_NamedExpr(self,node):
        self.generic_visit(node)
        node.value=self.wrap(node.target,node.value,node)
        return node

    def visit_AugAssign(self,node):
        if target_fields(node.target):self.unhandled.append(node.lineno)
        return self.generic_visit(node)

    def visit_For(self,node):
        if target_fields(node.target):self.unhandled.append(node.lineno)
        return self.generic_visit(node)
    visit_AsyncFor=visit_For

    def visit_With(self,node):
        for item in node.items:
            if item.optional_vars is not None and target_fields(item.optional_vars):
                self.unhandled.append(node.lineno)
        return self.generic_visit(node)
    visit_AsyncWith=visit_With

    def visit_Global(self,node):
        if set(node.names)&FIELDS:self.unhandled.append(node.lineno)
        return node
    visit_Nonlocal=visit_Global

    def visit_Try(self,node):
        self.generic_visit(node)
        if node.handlers:
            # The inherited add-on may catch Exception/ValueError. A guard
            # denial must instead unwind past its ordinary error handlers.
            node.handlers.insert(0,ast.ExceptHandler(
                type=ast.Attribute(value=ast.Name(id=LOCK_NAME,ctx=ast.Load()),attr='abort_type',ctx=ast.Load()),
                name=None,body=[ast.Raise(exc=None,cause=None)]))
        return node

    def visit_TryStar(self,node):
        # Exception-group semantics were not reviewed for this candidate.
        self.unhandled.append(node.lineno);return node

    def visit_Delete(self,node):
        if any(isinstance(n,ast.Name) and n.id in FIELDS for n in ast.walk(node)):
            self.unhandled.append(node.lineno)
        return node


def scope_nodes(fn):
    pending=list(reversed(fn.body))
    while pending:
        n=pending.pop()
        yield n
        if not isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef,ast.Lambda)):
            pending.extend(reversed(list(ast.iter_child_nodes(n))))


def resolver_flag(fn):
    """Read only the existing resolve_only input. Never guess its value."""
    found=[]
    for node in scope_nodes(fn):
        if not isinstance(node,ast.Assign) or len(node.targets)!=1 or not isinstance(node.targets[0],ast.Name) or node.targets[0].id!='resolve_only':continue
        comp=node.value
        if not isinstance(comp,ast.Compare) or len(comp.ops)!=1 or not isinstance(comp.ops[0],ast.Eq):continue
        get=comp.left
        if not (isinstance(get,ast.Call) and isinstance(get.func,ast.Attribute)
                and isinstance(get.func.value,ast.Name) and get.func.value.id=='params'
                and get.func.attr=='get' and get.args and isinstance(get.args[0],ast.Constant)
                and isinstance(comp.comparators[0],ast.Constant)):continue
        key,value=get.args[0].value,comp.comparators[0].value
        if key in ('resolve_only','resolveonly','_resolve_only','__resolve_only','resolver_only') and type(value) is str and value in ('true','1','yes'):
            found.append((key,value))
    return found[0] if len(found)==1 else None


def block_override_branches(fn,anchors):
    """Insert a denial ahead of the reviewed override UI/search statements."""
    sites=[]
    for group in anchors:
        candidates=[]
        for node in scope_nodes(fn):
            if not isinstance(node,ast.If):continue
            for body in (node.body,node.orelse):
                if not body:continue
                lines={n.lineno for statement in body for n in ast.walk(statement) if hasattr(n,'lineno')}
                if set(group)<=lines:candidates.append((len(lines),node.lineno,body))
        need(bool(candidates),'REVIEWED_OVERRIDE_BRANCH_UNAVAILABLE at '+','.join('L'+str(x) for x in group))
        candidates.sort(key=lambda x:(x[0],x[1]))
        _,line,body=candidates[0]
        body.insert(0,ast.copy_location(ast.Expr(value=_call('deny_override')),body[0]))
        sites.append(line)
    return sites


def clone(fn,flag=None,override_anchors=()):
    """Compile feasibility candidate; never exec real backup source.

    Deliberately only tests local identity writes. Even on a compatible source
    fingerprint, shared globals, provider calls, mutable nested state, broad
    exception handlers and final source provenance remain unaccepted.
    """
    need(isinstance(fn,ast.FunctionDef) and fn.name=='list_sources','UNREVIEWED_FUNCTION')
    # The source chain exposed a single named argument, but not decorators,
    # default expressions, positional/keyword-only syntax or variadic fields.
    # This is a private compile preview: the clone has an explicit, required
    # params and lock argument. Never evaluate inherited defaults/decorators.
    ordinary=[*fn.args.posonlyargs,*fn.args.args,*fn.args.kwonlyargs]
    need([a.arg for a in ordinary]==['params'],'UNREVIEWED_SIGNATURE')
    need(not any((isinstance(n,ast.Name) and n.id==LOCK_NAME) or
                 (isinstance(n,ast.arg) and n.arg==LOCK_NAME) for n in ast.walk(fn)),'GUARD_NAME_COLLISION')
    result=copy.deepcopy(fn)
    result.name='list_sources_locked'
    extra_pos=result.args.vararg.arg if result.args.vararg else None
    extra_kw=result.args.kwarg.arg if result.args.kwarg else None
    need(not ({extra_pos,extra_kw}&(FIELDS|{'params','list_sources_locked'})),'UNREVIEWED_VARIADIC_BINDING')
    # Preserve the variadic local names when present, but reject all supplied
    # extras before touching the request. The original source is unchanged.
    result.args=ast.arguments(posonlyargs=[],args=[ast.arg(arg='params'),ast.arg(arg=LOCK_NAME)],
                              vararg=ast.arg(arg=extra_pos) if extra_pos else None,
                              kwonlyargs=[],kw_defaults=[],
                              kwarg=ast.arg(arg=extra_kw) if extra_kw else None,
                              defaults=[])
    result.decorator_list=[]
    result.returns=None
    if hasattr(result,'type_params'):result.type_params=[]
    rewrite=IdentityRewrite()
    result.body=[rewrite.visit(n) for n in result.body]
    block_override_branches(result,override_anchors)
    literal=ast.Tuple(elts=[ast.Constant(x) for x in flag],ctx=ast.Load()) if flag is not None else ast.Constant(None)
    result.body.insert(0,ast.Assign(targets=[ast.Name(id='params',ctx=ast.Store())],
                                    value=_call('bind',ast.Name(id='params',ctx=ast.Load()),literal)))
    if extra_pos or extra_kw:
        result.body.insert(0,ast.Expr(value=_call('check_extra_arguments',
            ast.Name(id=extra_pos,ctx=ast.Load()) if extra_pos else ast.Tuple(elts=[],ctx=ast.Load()),
            ast.Name(id=extra_kw,ctx=ast.Load()) if extra_kw else ast.Dict(keys=[],values=[]))))
    # Nested functions or exception-handler/pattern targets can rebind names
    # without ordinary Assign nodes. Don't claim a complete local lock when
    # a protected Store or nonlocal declaration escaped our supported rewrite.
    original_stores={(n.lineno,n.id) for n in scope_nodes(fn) if isinstance(n,ast.Name)
                     and isinstance(n.ctx,ast.Store) and n.id in FIELDS}
    nested_nonlocal=any(isinstance(n,(ast.Global,ast.Nonlocal)) and set(n.names)&FIELDS for n in ast.walk(fn))
    special_stores=any((isinstance(n,ast.ExceptHandler) and n.name in FIELDS)
                       or (isinstance(n,(ast.MatchAs,ast.MatchStar)) and n.name in FIELDS)
                       or (isinstance(n,ast.MatchMapping) and n.rest in FIELDS)
                       for n in scope_nodes(fn))
    unsupported=sorted({*rewrite.unhandled,*(line for line,field in original_stores-set(rewrite.wrapped))})
    need(not unsupported and not nested_nonlocal and not special_stores,
         'UNHANDLED_IDENTITY_STORE'+(' at '+','.join('L'+str(n) for n in unsupported) if unsupported else ' (nested/special binding)'))
    module=ast.fix_missing_locations(ast.Module(body=[result],type_ignores=[]))
    compile(module,'<PETFLIX locked clone preview>','exec')
    return module,sorted(rewrite.wrapped)


def actual_source(z):
    members=[m for m in z.infolist() if (parts:=safe_parts(m.filename)) and not m.is_dir() and parts[-len(PLAYER_PATH):]==PLAYER_PATH]
    need(len(members)==1,'REVIEWED_PLAYER_SOURCE_UNAVAILABLE')
    raw=bounded_read(z,members[0],MAX_FILE)
    need(hashlib.sha256(raw).hexdigest().startswith(PLAYER_SHA),'PLAYER_SOURCE_FINGERPRINT_MISMATCH')
    tree=ast.parse(raw)
    functions=[f for f in tree.body if isinstance(f,ast.FunctionDef) and f.name=='list_sources']
    need(len(functions)==1 and functions[0].lineno==5187,'REVIEWED_LIST_SOURCES_UNAVAILABLE')
    return functions[0]


def signature_shape(fn):
    a=fn.args
    return {'ordinary_parameters':len(a.posonlyargs)+len(a.args)+len(a.kwonlyargs),
            'positional_only':len(a.posonlyargs),'keyword_only':len(a.kwonlyargs),
            'defaults':len(a.defaults)+sum(x is not None for x in a.kw_defaults),
            'decorators':len(fn.decorator_list),'variadic_positional':a.vararg is not None,
            'variadic_keyword':a.kwarg is not None}


def branch_summary(fn,flag):
    """Compact evidence for resolver-only branch and dispatch, never raw values."""
    branches=[]
    for node in scope_nodes(fn):
        if isinstance(node,ast.If) and any(isinstance(n,ast.Name) and n.id=='resolve_only' for n in ast.walk(node.test)):
            # We only publish source line numbers and fixed API categories.
            calls=[]
            for statement in node.body:
                for n in ast.walk(statement):
                    if isinstance(n,ast.Call):
                        name=n.func.attr if isinstance(n.func,ast.Attribute) else n.func.id if isinstance(n.func,ast.Name) else ''
                        if name in ('setResolvedUrl','play','ResultsWindow','show','doModal','close','play_stream','resolve_stream','select','resolve','ListItem'):
                            calls.append(name+'@'+str(n.lineno))
            branches.append((node.lineno,','.join(dict.fromkeys(calls)) or 'no recognised dispatch/UI call',any(isinstance(n,ast.Return) for s in node.body for n in ast.walk(s))))
    return branches[:15]


def selected_boundary_rows(fn):
    """Focus only on the confirmed resolver flag and source handoff.

    This is static source evidence. Do not equate resolver flag, source list,
    cache fields, provider label or selected index with provider media identity.
    """
    from tmdbmovies_source_chain import render
    rows={}
    selectors={'streams','new_streams','filtered_streams','sources','filtered_sources',
               'selected_stream','selected_source','chosen_stream','chosen_source','ret',
               'source','stream','result','results','resolved_url','play_url','url'}
    handoff_names={'ResultsWindow','setResolvedUrl','play_stream','resolve_stream',
                   'play_selected_stream','play','resolve','select','doModal',
                   'get_source_cache','set_source_cache','get_sources','scrape_sources'}
    def add(node,expr,role,priority):
        key=(node.lineno,role)
        if key not in rows or rows[key][0]<priority:
            rows[key]=(priority,render(expr))
    for node in scope_nodes(fn):
        if isinstance(node,ast.If) and any(isinstance(n,ast.Name) and n.id=='resolve_only' for n in ast.walk(node.test)):
            add(node,node.test,'resolver condition',5)
            for part in node.body[:8]:
                if isinstance(part,(ast.Assign,ast.AnnAssign,ast.Return)):
                    add(part,part,'resolver branch',5)
                elif isinstance(part,ast.Expr) and isinstance(part.value,ast.Call):
                    add(part,part.value,'resolver branch',5)
                elif isinstance(part,ast.If):
                    add(part,part.test,'resolver branch condition',5)
        if isinstance(node,(ast.Assign,ast.AnnAssign)):
            targets=node.targets if isinstance(node,ast.Assign) else [node.target]
            names={n.id for t in targets for n in ast.walk(t)
                   if isinstance(n,ast.Name) and isinstance(n.ctx,ast.Store)}
            if names&selectors and node.value is not None:
                # The actual selected stream and late handoff are higher
                # priority than initial list or cache setup.
                priority=4 if names&{'selected_stream','selected_source','chosen_stream','chosen_source','ret','resolved_url','play_url'} else 3
                add(node,node,'source assignment',priority)
        if isinstance(node,ast.Call):
            name=node.func.attr if isinstance(node.func,ast.Attribute) else node.func.id if isinstance(node.func,ast.Name) else ''
            if name in handoff_names:
                add(node,node,'handoff call',5 if name in ('ResultsWindow','setResolvedUrl','play_stream','resolve_stream','play_selected_stream','play','resolve','doModal') else 3)
        if isinstance(node,ast.Return) and node.value is not None:
            add(node,node.value,'return',4)
    chosen=sorted(rows.items(),key=lambda x:(-x[1][0],-x[0][0]))[:36]
    return [(line,role,expr) for (line,role),(_,expr) in sorted(chosen)]


def prove(z):
    fn=actual_source(z)
    flag=resolver_flag(fn)
    print('Exact player.py fingerprint: matches reviewed 1.1.382')
    print('Existing resolver-only input: '+('recognized '+flag[0] if flag else 'HOLD unreviewed flag shape'))
    for line,calls,returns in branch_summary(fn,flag):
        print(f'  resolver-only branch L{line}: {calls}; contains return: {returns}')
    print('Original signature shape: '+', '.join(k+'='+str(v) for k,v in signature_shape(fn).items()))
    print('Resolver/source handoff evidence (redacted, static):')
    for line,role,expr in selected_boundary_rows(fn):
        print(f'  L{line} {role}: {expr}')
    clone_ok=False
    try:
        _,wrapped=clone(fn,flag,override_anchors=((5220,5223,5224),(5231,5240)))
        need({(5223,'season'),(5224,'episode'),(5240,'tmdb_id')}<=set(wrapped),'REVIEWED_OVERRIDE_SITES_NOT_GUARDED')
        print('Private guarded clone: compiled only; not executed or saved')
        for line,field in wrapped:
            print(f'  identity assignment guarded: {field} L{line}')
        print('Reviewed title-search and custom-episode branches: blocked before their local side effects in private clone')
        print('Reviewed title search and episode renumbering assignment sites: GUARDED IN PRIVATE CLONE')
        clone_ok=True
    except Hold as exc:
        print('Private guarded clone: HOLD '+str(exc))
    except (SyntaxError,ValueError,TypeError,RecursionError):
        print('Private guarded clone: HOLD COMPILE_OR_TREE_FAILURE')
    routes=load(z)
    route_ok=True
    for kind in ('movie','episode'):
        if kind not in routes:
            print(kind+' exact request lock: HOLD no unique saved template')
            route_ok=False
            continue
        try:
            fixture=FIXTURES[kind]
            allowed=[True]
            guard=RequestLock(routes[kind],fixture,kind,lambda:allowed[0])
            params=guard.params()
            if flag:params[flag[0]]=flag[1]
            bound=guard.bind(params,flag)
            guard.check('tmdb_id',fixture['tmdb'])
            guard.check('imdb_id',fixture['imdb'])
            if kind=='episode':
                guard.check('season',fixture['season']);guard.check('episode',fixture['episode'])
            try:
                bound['tmdb_id']='999'
            except TypeError:pass
            else:raise Hold('READ_ONLY_PARAMS_FAILED')
            # A fresh lock per negative control, each closes permanently.
            def negative(field,value):
                g=RequestLock(routes[kind],fixture,kind,lambda:True)
                try:g.check(field,value)
                except Hold as exc:need(str(exc)=='IDENTITY_REWRITE_REJECTED','UNEXPECTED_NEGATIVE_RESULT')
                else:raise Hold('IDENTITY_REWRITE_ACCEPTED')
                try:g.check('tmdb_id',fixture['tmdb'])
                except Hold:pass
                else:raise Hold('LOCK_NOT_CLOSED')
            negative('tmdb_id',fixture['tmdb']+1)
            if kind=='episode':
                negative('season',fixture['season']+1);negative('episode',fixture['episode']+1)
            allowed[0]=False
            try:guard.check('tmdb_id',fixture['tmdb'])
            except Hold as exc:need(str(exc)=='AUTHORIZATION_UNAVAILABLE','UNEXPECTED_NEGATIVE_RESULT')
            else:raise Hold('REVOKED_AUTHORIZATION_ACCEPTED')
            print(kind+' exact request, rewrite rejection and revoked-guard fixture: PASS')
        except Hold as exc:
            print(kind+' exact request lock: HOLD '+str(exc))
            route_ok=False
    print('Provider source identity: NOT PROVEN. No child playback, actual add-on execution, provider request or installation.')
    return clone_ok and route_ok and flag is not None


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--backup',required=True)
    arg=parser.parse_args()
    print('PETFLIX private TMDb Movies identity-lock adaptation')
    try:
        with zipfile.ZipFile(arg.backup) as z:ok=prove(z)
    except Hold as exc:
        print('HOLD: '+str(exc));return 1
    except Exception:
        print('HOLD: adaptation could not be verified; no sensitive details exposed.');return 1
    return 0 if ok else 1


if __name__=='__main__':raise SystemExit(main())
