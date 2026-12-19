"""Execute only the fingerprinted, structurally audited _run_scan worker.

The installed scraper is NOT imported or executed. The worker receives only
fixture objects, an exact request lock and a synthetic backend. No network,
Kodi, settings, credentials, or actual media sources are used. This is a real
installed-worker integration test, not a provider or playback acceptance.
"""
import argparse
import ast
import zipfile

import tmdbmovies_identity_lock as identity
import tmdbmovies_scanner_contract as contract
import tmdbmovies_discovery_boundary as discovery
import tmdbmovies_source_chain as chain
from tmdbmovies_adult_playback import FIXTURES, load

SCRAPER='resources/lib/playback/scraper.py'
SCRAPER_SHA='0b9bb5ef03451900'
DEPENDENCIES=frozenset(('_mon','c_type','episode','final_target','imdb_id','override_title',
                        'override_year','scan_done','scan_result','season','tmdb_id',
                        'update_progress','Exception','get_stream_data','log'))
POSITIONAL=('imdb_id','c_type','season','episode')
KEYWORDS={'progress_callback':'update_progress','target_providers':'final_target',
          'override_title':'override_title','override_year':'override_year','tmdb_id':'tmdb_id'}
ATTRIBUTES={'_mon.abortRequested','scan_done.set'}
CALLS=ATTRIBUTES|{'get_stream_data','log'}
NODES=(ast.FunctionDef,ast.arguments,ast.If,ast.Try,ast.ExceptHandler,ast.Assign,
       ast.Return,ast.Expr,ast.Call,ast.Name,ast.Load,ast.Store,ast.keyword,ast.Constant,
       ast.Subscript,ast.List,ast.Tuple,ast.Attribute,ast.JoinedStr,ast.FormattedValue,ast.Pass)
TARGET=('fixture-provider',)


def is_name(node,value):
    return isinstance(node,ast.Name) and node.id==value


def ast_failure(value):
    return (isinstance(value,ast.Tuple) and len(value.elts)==4
            and all(isinstance(n,ast.List) and not n.elts for n in value.elts[:3])
            and isinstance(value.elts[3],ast.Constant) and value.elts[3].value is True)


def key_at_handoff(original,line):
    matches=[n for n in identity.scope_nodes(original) if isinstance(n,ast.Call)
             and n.lineno==line and chain.dotted(n.func)=='scan_result.get']
    identity.need(len(matches)==1 and len(matches[0].args)==2 and not matches[0].keywords
                  and isinstance(matches[0].args[0],ast.Constant)
                  and type(matches[0].args[0].value) is str
                  and ast_failure(matches[0].args[1]),'WORKER_RESULT_CONTRACT_UNREVIEWED')
    return matches[0].args[0].value


def backend_call(node):
    return (len(node.args)==len(POSITIONAL)
            and all(is_name(n,v) for n,v in zip(node.args,POSITIONAL))
            and len(node.keywords)==len(KEYWORDS)
            and {k.arg for k in node.keywords}==set(KEYWORDS)
            and all(is_name(k.value,KEYWORDS[k.arg]) for k in node.keywords))


def audited_worker(original,thread_line=5552,handoff_line=5582):
    """Fingerprint is checked by actual_source before this structural gate.

    This is deliberately not a generic Python sandbox. Only the small known
    worker's bounded syntax, calls and assignments can reach fixture execution.
    """
    worker=contract.scanner(original,thread_line)
    key=key_at_handoff(original,handoff_line)
    nodes=list(ast.walk(worker))
    identity.need(len(nodes)<=250 and all(isinstance(n,NODES) for n in nodes),
                  'WORKER_SYNTAX_UNREVIEWED')
    identity.need(sum(isinstance(n,ast.FunctionDef) for n in nodes)==1,
                  'WORKER_NESTED_CODE_UNREVIEWED')
    identity.need(not worker.returns and not worker.decorator_list,
                  'WORKER_HEADER_UNREVIEWED')
    known_names=DEPENDENCIES|{'result','e'}
    backend_sites=0
    success_writes=0
    fail_writes=0
    for node in nodes:
        if isinstance(node,ast.Name):
            identity.need(node.id in known_names and
                          (not isinstance(node.ctx,ast.Store) or node.id=='result'),
                          'WORKER_NAME_UNREVIEWED')
        elif isinstance(node,ast.Attribute):
            identity.need(chain.dotted(node) in ATTRIBUTES and isinstance(node.ctx,ast.Load),
                          'WORKER_ATTRIBUTE_UNREVIEWED')
        elif isinstance(node,ast.Call):
            label=chain.dotted(node.func)
            identity.need(label in CALLS,'WORKER_CALL_UNREVIEWED')
            if label=='get_stream_data':
                identity.need(backend_call(node),'WORKER_BACKEND_ARGUMENTS_UNREVIEWED')
                backend_sites+=1
            elif label in ATTRIBUTES:
                identity.need(not node.args and not node.keywords,'WORKER_CALLBACK_ARGUMENTS_UNREVIEWED')
            elif label=='log':
                identity.need(len(node.args)==1 and not node.keywords
                              and isinstance(node.args[0],(ast.JoinedStr,ast.Constant)),
                              'WORKER_LOG_ARGUMENTS_UNREVIEWED')
        elif isinstance(node,ast.Assign):
            identity.need(len(node.targets)==1,'WORKER_ASSIGNMENT_UNREVIEWED')
            target=node.targets[0]
            if is_name(target,'result'):
                identity.need(isinstance(node.value,ast.Call) and
                              chain.dotted(node.value.func)=='get_stream_data',
                              'WORKER_ASSIGNMENT_UNREVIEWED')
            else:
                identity.need(isinstance(target,ast.Subscript) and is_name(target.value,'scan_result')
                              and isinstance(target.slice,ast.Constant) and target.slice.value==key,
                              'WORKER_RESULT_WRITE_UNREVIEWED')
                if is_name(node.value,'result'):success_writes+=1
                else:
                    identity.need(ast_failure(node.value),'WORKER_FAILURE_TUPLE_UNREVIEWED')
                    fail_writes+=1
        elif isinstance(node,ast.Subscript):
            identity.need(isinstance(node.ctx,ast.Store) and is_name(node.value,'scan_result')
                          and isinstance(node.slice,ast.Constant) and node.slice.value==key,
                          'WORKER_SUBSCRIPT_UNREVIEWED')
        elif isinstance(node,ast.If):
            identity.need(isinstance(node.test,ast.Call) and
                          chain.dotted(node.test.func)=='_mon.abortRequested',
                          'WORKER_CONDITION_UNREVIEWED')
        elif isinstance(node,ast.ExceptHandler):
            identity.need(is_name(node.type,'Exception') and node.name in (None,'e'),
                          'WORKER_HANDLER_UNREVIEWED')
        elif isinstance(node,ast.Return):
            identity.need(node.value is None or isinstance(node.value,ast.Constant)
                          and node.value.value is None,'WORKER_RETURN_UNREVIEWED')
        elif isinstance(node,ast.FormattedValue):
            identity.need(is_name(node.value,'e') and node.format_spec is None,
                          'WORKER_FORMAT_UNREVIEWED')
        elif isinstance(node,ast.Constant):
            identity.need(type(node.value) in (str,bool,type(None))
                          and (not isinstance(node.value,str) or len(node.value)<=1024),
                          'WORKER_LITERAL_UNREVIEWED')
    identity.need(backend_sites==1 and success_writes==1 and fail_writes>=1,
                  'WORKER_RESULT_PATH_UNREVIEWED')
    module,detail=contract.dependency_factory(original,thread_line)
    identity.need(set(detail['dependencies'])==DEPENDENCIES
                  and detail['direct_imports']==0 and detail['remaining_global_loads']==0,
                  'WORKER_DEPENDENCIES_UNREVIEWED')
    # Only the audited worker and generated factory are compiled/executed.
    # No parent code, module import, builtins, or original decorator is run.
    env={'__builtins__':{}}
    exec(compile(module,'<PETFLIX audited installed worker fixture>','exec'),env)
    return env['bind_private_scanner'],key


class Monitor:
    def __init__(self,aborted=False):self.aborted=aborted
    def abortRequested(self):return self.aborted


class Done:
    def __init__(self):self.count=0
    def set(self):self.count+=1


def exercise(factory,key,route,kind,scenario):
    active=[True]
    guard=identity.RequestLock(route,FIXTURES[kind],kind,lambda:active[0])
    p=guard.params()
    monitor=Monitor(scenario=='aborted')
    done=Done()
    result={}
    backend_calls=[]
    log_calls=[]
    def progress(*args,**kwargs):pass
    def silent_log(*args,**kwargs):log_calls.append(True)
    def guarded_fixture(imdb_id,content_type,season,episode,*,progress_callback,
                        target_providers,override_title,override_year,tmdb_id):
        # The source call must cross the exact identity boundary before the
        # injected fixture provider can be invoked. No override or fallback.
        for field,value in (('imdb_id',imdb_id),('content_type',content_type),
                            ('season',season),('episode',episode),('tmdb_id',tmdb_id)):
            guard.check(field,value)
        if override_title is not None or override_year is not None:
            guard.deny_override()
        identity.need(type(target_providers) is tuple and target_providers==TARGET
                      and progress_callback is progress,'FIXTURE_TARGET_REJECTED')
        backend_calls.append(True)
        if scenario=='provider_failure':raise RuntimeError('synthetic private failure')
        if scenario=='revoked_after_scan':active[0]=False
        if scenario=='canceled':return ([],[],[],True)
        if scenario=='empty':return ([],[],[],False)
        return ([{'provider_id':'fixture-provider','tmdb_id':FIXTURES[kind]['tmdb'],
                  'url':'https://example.invalid/synthetic-never-playable'}],[],[],False)
    inputs=dict(_mon=monitor,c_type='movie' if kind=='movie' else 'tv',
                episode=p.get('episode'),final_target=TARGET,imdb_id=p['imdb_id'],
                override_title=None,override_year=None,scan_done=done,scan_result=result,
                season=p.get('season'),tmdb_id=p['tmdb_id'],update_progress=progress,
                Exception=Exception,get_stream_data=guarded_fixture,log=silent_log)
    if scenario=='wrong_title':inputs['tmdb_id']=str(FIXTURES[kind]['tmdb']+1)
    if scenario=='wrong_episode':inputs['episode']='2'
    if scenario=='override':inputs['override_title']='other'
    if scenario=='wrong_target':inputs['final_target']=('unreviewed',)
    if scenario=='revoked_before_scan':active[0]=False
    factory(**inputs)()
    identity.need(done.count==1 and set(result)=={key},'WORKER_COMPLETION_UNREVIEWED')
    item=result[key]
    identity.need(type(item) is tuple and len(item)==4,'WORKER_RESULT_UNREVIEWED')
    expected_calls=0 if scenario in ('aborted','wrong_title','wrong_episode','override',
                                      'wrong_target','revoked_before_scan') else 1
    identity.need(len(backend_calls)==expected_calls,'WORKER_UNEXPECTED_BACKEND_CALL')
    if scenario in ('aborted','wrong_title','wrong_episode','override','wrong_target',
                    'revoked_before_scan','provider_failure'):
        identity.need(item==([],[],[],True),'WORKER_FAILURE_NOT_CLOSED')
    boundary=discovery.DiscoveryBoundary(guard)
    try:
        shape=boundary.capture(item[0],item[3])
    except identity.Hold:
        identity.need(scenario!='eligible','WORKER_ELIGIBLE_FIXTURE_HELD')
    else:
        identity.need(scenario=='eligible' and shape['records']==1
                      and shape['provider_identity_proven'] is False
                      and shape['playback_authorized'] is False,'WORKER_UNEXPECTED_CAPTURE')
    return True


def backend_evidence(z,original,worker):
    index=chain.Index(z)
    calls=[n for n in identity.scope_nodes(worker) if isinstance(n,ast.Call)
           and chain.dotted(n.func)=='get_stream_data']
    identity.need(len(calls)==1,'BACKEND_CALL_UNAVAILABLE')
    targets=index.resolve(contract.PLAYER,original,calls[0])
    identity.need(len(targets)==1 and targets[0][0]==SCRAPER
                  and targets[0][1].lineno==8186,'BACKEND_BINDING_UNREVIEWED')
    fn=targets[0][1]
    identity.need(index.module(SCRAPER)[1]==SCRAPER_SHA,'BACKEND_FINGERPRINT_UNREVIEWED')
    print('Exact scraper.py fingerprint: matches reviewed 1.1.382')
    print('Backend signature: '+chain.signature(fn))
    print('Backend handoff evidence (redacted, static):')
    rows,omitted=chain.expression_rows(fn,65)
    for line,role,expr in rows:print(f'  L{line} {role}: {expr}')
    if omitted:print('  Additional expressions omitted: '+str(omitted))
    bindings=[]
    for n in identity.scope_nodes(fn):
        if not isinstance(n,ast.Call):continue
        targets=index.resolve(SCRAPER,fn,n)
        if len(targets)==1:
            path,target=targets[0]
            bindings.append((n.lineno,path,target.lineno,chain.signature(target),index.module(path)[1]))
    print('Direct backend dependency bindings (static only):')
    for line,path,defline,sig,fp in sorted(set(bindings))[:28]:
        print(f'  L{line}: {path} L{defline} {sig} sha256:{fp}')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--backup',required=True)
    arg=parser.parse_args()
    print('PETFLIX installed-worker execution with isolated fixtures')
    try:
        with zipfile.ZipFile(arg.backup) as z:
            fn=identity.actual_source(z)
            worker=contract.scanner(fn)
            # Binding evidence remains useful even if the worker gate holds.
            backend_ok=True
            try:backend_evidence(z,fn,worker)
            except Exception:
                print('HOLD: backend source binding/evidence unavailable');backend_ok=False
            routes=load(z)
            identity.need(set(routes)==set(FIXTURES),'SAVED_REQUEST_ROUTES_UNAVAILABLE')
            factory,key=audited_worker(fn)
            print('PASS: exact installed worker passed restricted syntax and dependency audit')
            cases=0
            for kind in ('movie','episode'):
                scenarios=['eligible','wrong_title','override','wrong_target','aborted',
                           'revoked_before_scan','provider_failure','revoked_after_scan','canceled','empty']
                if kind=='episode':scenarios.append('wrong_episode')
                for scenario in scenarios:
                    exercise(factory,key,routes[kind],kind,scenario)
                    print(f'  {kind} {scenario}: PASS')
                    cases+=1
            print(f'PASS: {cases}/{cases} actual worker executions with isolated synthetic backend')
    except identity.Hold as exc:
        print('HOLD: '+str(exc));return 1
    except Exception:
        print('HOLD: worker fixture execution unavailable; details suppressed');return 1
    print('Actual _run_scan executed; actual get_stream_data/provider code NOT executed.')
    print('No network, native playback, child permission, real source URL or configuration changed.')
    return 0 if backend_ok else 1


if __name__=='__main__':raise SystemExit(main())
