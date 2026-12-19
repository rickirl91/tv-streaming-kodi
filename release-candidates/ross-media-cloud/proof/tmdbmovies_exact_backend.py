"""Private exact-identity backend adaptation of installed TMDb Movies.

Uses the reviewed provider-map call templates, not the adult scraper loop.
The experimental backend dispatches one explicit target to an injected fixture
callable. No installed scraper/provider implementation, settings, network,
cache, progress window or native playback executes. Raw sources are never
authorized: matching a request or attaching a provider label is not provenance.
"""
import argparse
import ast
import copy
from dataclasses import dataclass
import zipfile

import tmdbmovies_identity_lock as identity
import tmdbmovies_scanner_contract as scanner
import tmdbmovies_source_chain as chain
import tmdbmovies_worker_execution as worker
import tmdbmovies_discovery_boundary as discovery
from tmdbmovies_adult_playback import FIXTURES, load

ARGS=('imdb_id','content_type','season','episode')
IDENTITY_FIELDS=frozenset((*ARGS,'tmdb_id'))
MAX_MAP=128

@dataclass(frozen=True)
class Plan:
    key:str
    function:str
    line:int
    with_tmdb:bool
    expression:ast.Lambda


def exact_source(z,original):
    index=chain.Index(z)
    found=[n for n in identity.scope_nodes(scanner.scanner(original)) if isinstance(n,ast.Call)
           and chain.dotted(n.func)=='get_stream_data']
    identity.need(len(found)==1,'BACKEND_CALL_UNAVAILABLE')
    targets=index.resolve(scanner.PLAYER,original,found[0])
    identity.need(len(targets)==1 and targets[0][0]==worker.SCRAPER
                  and targets[0][1].lineno==8186,'BACKEND_BINDING_UNREVIEWED')
    identity.need(index.module(worker.SCRAPER)[1]==worker.SCRAPER_SHA,'BACKEND_FINGERPRINT_UNREVIEWED')
    return index,targets[0][1]


def provider_plans(fn,map_line=8278):
    matches=[n for n in identity.scope_nodes(fn) if isinstance(n,ast.Assign)
             and n.lineno==map_line and len(n.targets)==1
             and worker.is_name(n.targets[0],'providers_map') and isinstance(n.value,ast.Dict)]
    identity.need(len(matches)==1,'PROVIDER_MAP_UNAVAILABLE')
    table=matches[0].value
    identity.need(0<len(table.keys)<=MAX_MAP,'PROVIDER_MAP_BUDGET')
    seen=set(); plans=[]; held=0
    for key,value in zip(table.keys,table.values):
        identity.need(isinstance(key,ast.Constant) and type(key.value) is str
                      and 0<len(key.value)<=128 and key.value not in seen,'PROVIDER_MAP_KEY_UNREVIEWED')
        seen.add(key.value)
        if not (isinstance(value,(ast.Tuple,ast.List)) and len(value.elts)==2
                and isinstance(value.elts[0],ast.Constant) and isinstance(value.elts[1],ast.Lambda)):
            held+=1;continue
        expr=value.elts[1]
        a=expr.args
        c=expr.body
        # The unmodified map entry must be a zero-argument lambda with a
        # single direct call, exact request identity fields only. Title/year
        # discovery, alternate numbering, dynamic targets, extra literals,
        # configuration, and arbitrary expressions are not eligible.
        if (a.posonlyargs or a.args or a.kwonlyargs or a.vararg or a.kwarg
            or a.defaults or not isinstance(c,ast.Call) or not isinstance(c.func,ast.Name)
            or not chain.SAFE_NAME.fullmatch(c.func.id)
            or tuple(n.id if isinstance(n,ast.Name) else None for n in c.args)!=ARGS
            or not (not c.keywords or len(c.keywords)==1 and c.keywords[0].arg=='tmdb_id'
                    and worker.is_name(c.keywords[0].value,'tmdb_id'))):
            held+=1;continue
        plans.append(Plan(key.value,c.func.id,c.lineno,bool(c.keywords),copy.deepcopy(expr)))
    identity.need(bool(plans),'NO_EXACT_ID_PROVIDER_TEMPLATE')
    return plans,held


def without_alternate_branch(original,branch_line=8613,retry_lines=(8630,8642)):
    fn=copy.deepcopy(original)
    nodes=list(identity.scope_nodes(fn))
    branches=[n for n in nodes if isinstance(n,ast.If) and n.lineno==branch_line
              and any(isinstance(x,ast.Name) and x.id=='_alt_tried' for x in ast.walk(n.test))]
    identity.need(len(branches)==1,'ALTERNATE_BRANCH_UNAVAILABLE')
    branch=branches[0]
    inside=[n for n in ast.walk(branch) if isinstance(n,ast.Call)
            and chain.dotted(n.func)=='get_stream_data']
    identity.need(tuple(sorted(n.lineno for n in inside))==tuple(sorted(retry_lines))
                  and all(len(n.args)>=4 and all(isinstance(n.args[i],ast.Subscript)
                           and worker.is_name(n.args[i].value,'_alt') for i in (2,3))
                          for n in inside),'ALTERNATE_RETRY_CONTRACT_UNREVIEWED')
    # Only compile this comparison clone; the protected backend below does
    # not execute the adult aggregation code at all.
    branch.body=[ast.copy_location(ast.Pass(),branch)]
    branch.orelse=[]
    residual=[n for n in ast.walk(fn) if isinstance(n,ast.Call)
              and chain.dotted(n.func) in ('get_stream_data','get_episode_numbering_map')]
    identity.need(not residual,'ALTERNATE_RETRY_REMAINS')
    fn.name='get_stream_data_without_alternate'
    fn.decorator_list=[]
    mod=ast.fix_missing_locations(ast.Module(body=[fn],type_ignores=[]))
    compile(mod,'<PETFLIX no-alternate comparison clone>','exec')
    return mod


class ExactFixtureBackend:
    """One-use single-target fixture adapter with no production dispatch API."""
    def __init__(self,plan,guard,injected_fixture):
        identity.need(isinstance(plan,Plan) and isinstance(guard,identity.RequestLock)
                      and callable(injected_fixture),'INVALID_BACKEND_BINDING')
        self.plan=plan
        self.guard=guard
        self.fixture=injected_fixture
        self.attempted=False
        self.provider_calls=0

    def __call__(self,imdb_id,content_type,season,episode,*,progress_callback,
                 target_providers,override_title,override_year,tmdb_id):
        identity.need(not self.attempted,'BACKEND_ALREADY_USED')
        self.attempted=True
        for field,value in zip((*ARGS,'tmdb_id'),(imdb_id,content_type,season,episode,tmdb_id)):
            self.guard.check(field,value)
        if override_title is not None or override_year is not None:self.guard.deny_override()
        identity.need(type(target_providers) is tuple and target_providers==(self.plan.key,),
                      'EXACT_PROVIDER_TARGET_REQUIRED')
        # Execute precisely the reviewed direct-call template, with its one
        # callable replaced by the injected fixture. No parent module globals.
        expr=copy.deepcopy(self.plan.expression)
        c=expr.body
        identity.need(isinstance(c,ast.Call) and worker.is_name(c.func,self.plan.function)
                      and tuple(n.id if isinstance(n,ast.Name) else None for n in c.args)==ARGS
                      and (not c.keywords and not self.plan.with_tmdb or
                           self.plan.with_tmdb and len(c.keywords)==1 and
                           c.keywords[0].arg=='tmdb_id' and worker.is_name(c.keywords[0].value,'tmdb_id')),
                      'PLAN_MUTATED')
        args=expr.args
        identity.need(not (args.posonlyargs or args.args or args.kwonlyargs or args.vararg
                           or args.kwarg or args.defaults),'PLAN_MUTATED')
        def dispatch(*supplied,**kw):
            self.guard._guard()
            identity.need(supplied==(imdb_id,content_type,season,episode)
                          and kw==({'tmdb_id':tmdb_id} if self.plan.with_tmdb else {}),
                          'PROVIDER_IDENTITY_ARGUMENT_MISMATCH')
            self.provider_calls+=1
            identity.need(self.provider_calls==1,'PROVIDER_RETRY_REJECTED')
            return self.fixture(*supplied,**kw)
        c.func=ast.Name(id='_fixture_dispatch',ctx=ast.Load())
        env={'__builtins__':{},'_fixture_dispatch':dispatch,
             'imdb_id':imdb_id,'content_type':content_type,'season':season,
             'episode':episode,'tmdb_id':tmdb_id}
        callback=eval(compile(ast.fix_missing_locations(ast.Expression(body=expr)),
                              '<PETFLIX exact provider fixture template>','eval'),env)
        rows=callback()
        self.guard._guard()
        identity.need(type(rows) is list and len(rows)<=discovery.MAX_RECORDS
                      and all(type(r) is dict for r in rows),'PROVIDER_RECORDS_UNREVIEWED')
        # No synthetic or real row is playback authority here. Return only the
        # existing worker's four-field handoff; capture discards all values.
        return (rows,[],[],False)


def exercise(plan,factory,key,route,kind,scenario):
    active=[True]
    guard=identity.RequestLock(route,FIXTURES[kind],kind,lambda:active[0])
    params=guard.params()
    monitor=worker.Monitor(scenario=='aborted')
    done=worker.Done(); result={}
    def synthetic(*args,**kw):
        if scenario=='provider_failure':raise RuntimeError('fixture failure')
        if scenario=='revoked_after_scan':active[0]=False
        if scenario=='empty':return []
        if scenario=='malformed':return ['unreviewed']
        return [{'provider_id':'fixture','tmdb_id':FIXTURES[kind]['tmdb'],
                 'url':'https://example.invalid/fixture-only'}]
    backend=ExactFixtureBackend(plan,guard,synthetic)
    inp=dict(_mon=monitor,c_type='movie' if kind=='movie' else 'tv',
             episode=params.get('episode'),final_target=(plan.key,),
             imdb_id=params['imdb_id'],override_title=None,override_year=None,
             scan_done=done,scan_result=result,season=params.get('season'),
             tmdb_id=params['tmdb_id'],update_progress=lambda *a,**k:None,
             Exception=Exception,get_stream_data=backend,log=lambda *a,**k:None)
    if scenario=='wrong_title':inp['tmdb_id']=str(FIXTURES[kind]['tmdb']+1)
    if scenario=='wrong_episode':inp['episode']='2'
    if scenario=='wrong_season':inp['season']='2'
    if scenario=='wrong_target':inp['final_target']=('unreviewed',plan.key)
    if scenario=='override':inp['override_title']='other'
    if scenario=='revoked_before_scan':active[0]=False
    factory(**inp)()
    identity.need(done.count==1 and set(result)=={key},'WORKER_COMPLETION_UNREVIEWED')
    r=result[key]
    identity.need(type(r) is tuple and len(r)==4,'WORKER_RESULT_UNREVIEWED')
    expected=int(scenario in ('eligible','provider_failure','revoked_after_scan','empty','malformed'))
    identity.need(backend.provider_calls==expected,'UNEXPECTED_PROVIDER_CALL')
    if scenario not in ('eligible','empty'):
        identity.need(r==([],[],[],True),'WORKER_FAILURE_NOT_CLOSED')
    boundary=discovery.DiscoveryBoundary(guard)
    try:out=boundary.capture(r[0],r[3])
    except identity.Hold:identity.need(scenario!='eligible','ELIGIBLE_FIXTURE_HELD')
    else:
        identity.need(scenario=='eligible' and out['records']==1
                      and out['provider_identity_proven'] is False
                      and out['playback_authorized'] is False,'UNEXPECTED_CAPTURE')


def provider_identity_evidence(index,plans):
    """Report source shape, never promote ID comparisons into verified media."""
    for plan in plans[:24]:
        options=index.functions(worker.SCRAPER,plan.function)
        if len(options)!=1:
            print(f'  L{plan.line} {plan.function}: exact template; local binding unavailable')
            continue
        fn=options[0]
        comparisons=[]
        for n in identity.scope_nodes(fn):
            if not isinstance(n,ast.Compare):continue
            names={x.id for x in ast.walk(n) if isinstance(x,ast.Name)}
            fields={x.value for x in ast.walk(n) if isinstance(x,ast.Constant)
                    and isinstance(x.value,str) and x.value in IDENTITY_FIELDS}
            if names&IDENTITY_FIELDS and fields:comparisons.append(n)
        print(f'  L{plan.line} {plan.function}: definition L{fn.lineno}; '
              f'possible response/identity comparisons={len(comparisons)}')
        for n in comparisons[:4]:print(f'    L{n.lineno}: {chain.render(n)}')
    if len(plans)>24:print('  Additional exact templates omitted: '+str(len(plans)-24))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--backup',required=True)
    arg=parser.parse_args()
    print('PETFLIX exact-provider backend adaptation')
    try:
        with zipfile.ZipFile(arg.backup) as z:
            original=identity.actual_source(z)
            index,fn=exact_source(z,original)
            plans,held=provider_plans(fn)
            print('Exact scraper.py fingerprint: matches reviewed 1.1.382')
            print(f'Provider map: {len(plans)} exact-input templates; {held} other templates excluded')
            provider_identity_evidence(index,plans)
            alternate_ok=True
            try:
                without_alternate_branch(fn)
                print('PASS: both alternate episode retry sites removed in private comparison clone')
            except identity.Hold as exc:
                print('HOLD: comparison clone '+str(exc));alternate_ok=False
            except Exception:
                print('HOLD: comparison clone unavailable');alternate_ok=False
            # The protected single-target adapter does not invoke that clone,
            # so the independent template execution still provides evidence.
            factory,key=worker.audited_worker(original)
            routes=load(z)
            identity.need(set(routes)==set(FIXTURES),'SAVED_REQUEST_ROUTES_UNAVAILABLE')
            # Exercise each reviewed actual template with its own single-target
            # fixture on both movie and episode flows. No live provider.
            total=0
            for plan in plans:
                for kind in ('movie','episode'):
                    cases=['eligible','wrong_title','wrong_target','override','aborted',
                           'revoked_before_scan','provider_failure','revoked_after_scan',
                           'empty','malformed']
                    if kind=='episode':cases+=['wrong_episode','wrong_season']
                    for case in cases:
                        exercise(plan,factory,key,routes[kind],kind,case)
                        total+=1
            print(f'PASS: {total}/{total} actual worker + exact installed provider-template fixture executions')
    except identity.Hold as exc:
        print('HOLD: '+str(exc));return 1
    except Exception:
        print('HOLD: exact backend adaptation unavailable; details suppressed');return 1
    print('No alternate numbering, title override, multi-provider fallback, or real provider call in this proof.')
    print('Provider media identity: NOT PROVEN. No child playback, Kodi changes, source URLs, or permissions.')
    return 0 if alternate_ok else 1

if __name__=='__main__':raise SystemExit(main())
