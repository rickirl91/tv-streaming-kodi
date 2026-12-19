import ast
import unittest

import tmdbmovies_identity_lock as identity
import tmdbmovies_discovery_boundary as discovery
import tmdbmovies_scanner_contract as p
from test_tmdbmovies_identity_lock import function, lock
from test_tmdbmovies_discovery_boundary import BODY, ANCHORS

# Only the authored synthetic scanner executes. Actual backup code compiles only.
WORKER_BODY = """tmdb_id=params['tmdb_id']
scan_result={}
dialog=make_dialog()
def _run_scan():
    def callback(value):
        return dialog.update(value)
    try:
        scan_result['secret-key']=provider.scan(tmdb_id, callback)
    except Exception:
        return
    return True
scan_thread=threading.Thread(target=_run_scan, daemon=True)
scan_thread.start()
return scan_result"""

def fixture(body=WORKER_BODY):
    fn=function(body)
    launch=[n for n in identity.scope_nodes(fn) if isinstance(n,ast.Call)
            and p.chain.dotted(n.func)=='threading.Thread'][0]
    return fn,launch.lineno

class Tests(unittest.TestCase):
    def test_explicit_worker_has_no_ambient_global_binding(self):
        fn,line=fixture()
        tree,detail=p.dependency_factory(fn,line)
        self.assertEqual(detail['closure'],['dialog','scan_result','tmdb_id'])
        self.assertEqual(detail['module_names'],['Exception','provider'])
        self.assertEqual(detail['remaining_global_loads'],0)
        self.assertEqual(detail['direct_imports'],0)
        calls=[]
        class Dialog:
            def update(self,value):calls.append(value)
        class Provider:
            def scan(self,tmdb_id,callback):
                self_id=tmdb_id
                callback(1)
                return [{'tmdb_id':self_id}]
        env={'provider':object()}
        exec(compile(tree,'<synthetic worker factory>','exec'),env)
        result={}
        worker=env['bind_private_scanner'](dialog=Dialog(),scan_result=result,
                                           tmdb_id='82728',Exception=Exception,provider=Provider())
        self.assertTrue(worker())
        self.assertEqual(result,{'secret-key':[{'tmdb_id':'82728'}]})
        self.assertEqual(calls,[1])
        with self.assertRaises(TypeError):env['bind_private_scanner']()
        self.assertNotEqual(env['provider'].__class__,Provider)

    def test_original_not_modified(self):
        fn,line=fixture()
        before=ast.dump(fn,include_attributes=True)
        p.dependency_factory(fn,line)
        self.assertEqual(before,ast.dump(fn,include_attributes=True))

    def test_explicit_global_write_denied(self):
        fn,line=fixture(WORKER_BODY.replace('    def callback(value):','    global provider\n    def callback(value):'))
        with self.assertRaisesRegex(identity.Hold,'SCANNER_GLOBAL_MUTATION_UNREVIEWED'):
            p.dependency_factory(fn,line)

    def test_wrong_thread_target_and_unknown_signature(self):
        fn,line=fixture(WORKER_BODY.replace('target=_run_scan','target=other'))
        with self.assertRaisesRegex(identity.Hold,'SCANNER_TARGET_UNAVAILABLE'):
            p.dependency_factory(fn,line)
        fn,line=fixture(WORKER_BODY.replace('def _run_scan():','def _run_scan(secret=make_secret()):'))
        with self.assertRaisesRegex(identity.Hold,'SCANNER_SIGNATURE_UNREVIEWED'):
            p.dependency_factory(fn,line)

    def test_worker_redaction(self):
        fn,line=fixture(WORKER_BODY.replace("'secret-key'","'https://secret.example/private-token'"))
        rows=p.worker_rows(p.scanner(fn,line))
        self.assertNotIn('private-token',str(rows))
        self.assertNotIn('secret.example',str(rows))

    def test_nested_callback_return_preserved_and_outer_cutoff_still_enforced(self):
        body=BODY.replace("    scan_result=scan(tmdb_id)",
                          "    def helper():\n        return scan(tmdb_id)\n    scan_result=helper()")
        anchors=discovery.Anchors(3,4,13,14)
        module,detail=discovery.adapt(function(body),None,anchors)
        self.assertEqual(detail['nested_helper_returns'],1)
        outer=module.body[0]
        self.assertEqual(sum(isinstance(n,ast.Return) for n in identity.scope_nodes(outer)),1)
        # A nested dispatch is still forbidden, even though its returns do not
        # count as outer exits.
        bad=body.replace('return scan(tmdb_id)','return play()')
        with self.assertRaisesRegex(identity.Hold,'UNREVIEWED_DIRECT_CALL'):
            discovery.adapt(function(bad),None,anchors)
        calls=[]
        class Cache:
            def get_source_cache(self,*a):self.fail('cache accessed')
        env={'enabled':True,'deny':False,'cache_db':Cache(),
             'scan':lambda tid: {'private':([{'tmdb_id':tid}],[],[],False)}}
        exec(compile(module,'<synthetic nested return>','exec'),env)
        g=lock()
        report=env['list_sources_discovery'](g.params(),g,discovery.DiscoveryBoundary(g))
        self.assertEqual(report['records'],1)
        self.assertFalse(report['playback_authorized'])

    def test_direct_local_import_reported_not_claimed_isolated(self):
        fn,line=fixture(WORKER_BODY.replace('    def callback(value):','    import math\n    def callback(value):'))
        _,detail=p.dependency_factory(fn,line)
        self.assertEqual(detail['direct_imports'],1)

if __name__=='__main__':unittest.main(verbosity=2)
