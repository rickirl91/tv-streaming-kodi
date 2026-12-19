import ast
import unittest

import tmdbmovies_identity_lock as identity
import tmdbmovies_worker_execution as p
from test_tmdbmovies_identity_lock import ROUTES, function

BODY="""imdb_id=params['imdb_id']
tmdb_id=params['tmdb_id']
c_type=params['type']
season=params.get('season')
episode=params.get('episode')
override_title=None
override_year=None
final_target=()
_mon=monitor
scan_result={}
scan_done=done
update_progress=progress
def _run_scan():
    if _mon.abortRequested():
        scan_result['private-key']=([],[],[],True)
        scan_done.set()
        return
    try:
        result=get_stream_data(imdb_id,c_type,season,episode,progress_callback=update_progress,target_providers=final_target,override_title=override_title,override_year=override_year,tmdb_id=tmdb_id)
        scan_result['private-key']=result
    except Exception as e:
        log(f'private error {e}')
        scan_result['private-key']=([],[],[],True)
    finally:
        scan_done.set()
scan_thread=threading.Thread(target=_run_scan, daemon=True)
scan_thread.start()
result=scan_result.get('private-key',([],[],[],True))
new_streams,new_error,new_empty,was_canceled=result
"""

def fixture(body=BODY):
    fn=function(body)
    thread=[n for n in identity.scope_nodes(fn) if isinstance(n,ast.Call)
            and p.chain.dotted(n.func)=='threading.Thread'][0]
    handoff=[n for n in identity.scope_nodes(fn) if isinstance(n,ast.Call)
             and p.chain.dotted(n.func)=='scan_result.get'][0]
    return fn,thread.lineno,handoff.lineno

def build(body=BODY):
    return p.audited_worker(*fixture(body))

class Tests(unittest.TestCase):
    def test_exact_worker_executes_fixture_controls(self):
        factory,key=build()
        for kind in ROUTES:
            for scenario in ['eligible','wrong_title','override','wrong_target','aborted',
                             'revoked_before_scan','provider_failure','revoked_after_scan','canceled','empty']+(['wrong_episode'] if kind=='episode' else []):
                with self.subTest(kind=kind,scenario=scenario):
                    self.assertTrue(p.exercise(factory,key,ROUTES[kind],kind,scenario))

    def test_fail_closed_on_unreviewed_code_even_with_known_dependencies(self):
        changes=[
            ('    if _mon.abortRequested():','    _mon.__class__\n    if _mon.abortRequested():'),
            ('    if _mon.abortRequested():','    open("private")\n    if _mon.abortRequested():'),
            ('    if _mon.abortRequested():','    while True:\n        pass\n    if _mon.abortRequested():'),
            ('    if _mon.abortRequested():','    import os\n    if _mon.abortRequested():'),
            ('        scan_result[\'private-key\']=result','        scan_result[\'other-key\']=result'),
            ('tmdb_id=tmdb_id)','tmdb_id=imdb_id)'),
            ("f'private error {e}'","f'private error {e.__class__}'"),
            ('        scan_done.set()\n        return','        scan_done.set()\n        return result'),
        ]
        for old,new in changes:
            with self.subTest(old=old,new=new),self.assertRaises(identity.Hold):
                build(BODY.replace(old,new))

    def test_unreviewed_handoff_or_target_rejected(self):
        for body in (BODY.replace("scan_result.get('private-key'","scan_result.get('other-key'"),
                     BODY.replace('target=_run_scan','target=other'),
                     BODY.replace('daemon=True','daemon=False')):
            with self.assertRaises(identity.Hold):build(body)

    def test_incomplete_worker_failure_cannot_pass(self):
        factory,key=build(BODY.replace('    finally:\n        scan_done.set()','    finally:\n        pass'))
        with self.assertRaisesRegex(identity.Hold,'WORKER_COMPLETION_UNREVIEWED'):
            p.exercise(factory,key,ROUTES['movie'],'movie','eligible')

    def test_no_builtins_or_module_execution(self):
        factory,key=build(BODY.replace('imdb_id=params[\'imdb_id\']','dangerous()\nimdb_id=params[\'imdb_id\']'))
        self.assertEqual(factory.__globals__['__builtins__'],{})
        self.assertTrue(p.exercise(factory,key,ROUTES['movie'],'movie','eligible'))

if __name__=='__main__':unittest.main(verbosity=2)
