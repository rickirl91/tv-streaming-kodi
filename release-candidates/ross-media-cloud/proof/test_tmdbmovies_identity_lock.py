import ast
import contextlib
import hashlib
import io
import unittest
import zipfile
from unittest.mock import patch

import tmdbmovies_identity_lock as p
from tmdbmovies_adult_playback import FIXTURES
from tmdbmovies_direct_contract import contract,render

BASE='plugin://plugin.video.tmdbmovies/'
MOV=BASE+'?mode=play&type=movie&tmdb_id={tmdb}&imdb_id={imdb}&title={title_url}&year={year}'
EP=BASE+'?mode=play&type=episode&tmdb_id={tmdb}&imdb_id={imdb}&season={season}&episode={episode}&title={title_url}&tv_show_title={showname_url}'
ROUTES={kind:render(contract(raw,kind)[0],FIXTURES[kind]) for kind,raw in [('movie',MOV),('episode',EP)]}

def lock(kind='episode',authorized=lambda:True,route=None):
    return p.RequestLock(route or ROUTES[kind],FIXTURES[kind],kind,authorized)

def function(body):
    return ast.parse('def list_sources(params):\n'+''.join('    '+x+'\n' for x in body.splitlines())).body[0]

class Tests(unittest.TestCase):
    def test_exact_identity_and_immutable_parameters(self):
        for kind in ROUTES:
            g=lock(kind)
            pms=g.params();view=g.bind(pms)
            self.assertEqual(g.check('tmdb_id',FIXTURES[kind]['tmdb']),FIXTURES[kind]['tmdb'])
            self.assertEqual(g.check('imdb_id',FIXTURES[kind]['imdb']),FIXTURES[kind]['imdb'])
            with self.assertRaises(TypeError):view['tmdb_id']='1'
            pms['tmdb_id']='1'
            with self.assertRaisesRegex(p.Hold,'PARAMETER_MUTATION_REJECTED'):g.bind(pms)

    def test_reject_request_override_fallback_other_addon_and_mismatches(self):
        for route in [ROUTES['movie']+'&override_title=other',ROUTES['movie']+'&season=1',
                      ROUTES['movie'].replace('tmdb_id=920','tmdb_id=921'),
                      ROUTES['movie'].replace('imdb_id=tt0317219','imdb_id=tt0317220'),
                      ROUTES['movie'].replace('type=movie','type=episode'),
                      ROUTES['movie'].replace('tmdbmovies','youtube'),
                      ROUTES['movie']+'&tmdb_id=920']:
            with self.assertRaises(p.Hold):lock('movie',route=route)
        with self.assertRaises(p.Hold):lock('episode',route=ROUTES['episode'].replace('episode=1','episode=2'))

    def test_identity_rewrites_close_guard(self):
        for field,value in [('tmdb_id',920),('tmdb_id',True),('tmdb_id','082728'),
                            ('season',2),('episode',2),('imdb_id','tt9999999'),
                            ('content_type','movie')]:
            g=lock()
            with self.assertRaisesRegex(p.Hold,'IDENTITY_REWRITE_REJECTED'):g.check(field,value)
            with self.assertRaisesRegex(p.Hold,'AUTHORIZATION_UNAVAILABLE'):g.check('tmdb_id',82728)
        g=lock()
        self.assertEqual(g.check('season','1'),'1')
        self.assertEqual(g.check('episode',1),1)
        self.assertEqual(g.check('content_type','tv'),'tv')

    def test_guard_checks_current_authorization(self):
        active=[True];g=lock(authorized=lambda:active[0])
        active[0]=False
        with self.assertRaisesRegex(p.Hold,'AUTHORIZATION_UNAVAILABLE'):g.check('tmdb_id',82728)
        active[0]=True
        with self.assertRaisesRegex(p.Hold,'AUTHORIZATION_UNAVAILABLE'):g.params()
        with self.assertRaisesRegex(p.Hold,'AUTHORIZATION_UNAVAILABLE'):lock(authorized=lambda:1)

    def test_resolver_flag_extracted_only_from_reviewed_shape(self):
        fn=function("resolve_only=params.get('resolve_only')=='true'\nreturn resolve_only")
        self.assertEqual(p.resolver_flag(fn),('resolve_only','true'))
        self.assertIsNone(p.resolver_flag(function("resolve_only=params.get('password')=='PRIVATE_TOKEN'")))
        self.assertIsNone(p.resolver_flag(function("resolve_only=params.get('resolve_only')=='PRIVATE_TOKEN'")))
        g=lock();params=g.params();params['resolve_only']='true'
        self.assertTrue(g.bind(params,('resolve_only','true'))['resolve_only']=='true')
        with self.assertRaisesRegex(p.Hold,'UNREVIEWED_RESOLVER_FLAG'):g.bind(params,('next','true'))

    def test_synthetic_clone_exec_and_identity_rewrite_denial(self):
        # Only synthetic fixtures are executed; never the backup source.
        fn=function("tmdb_id=params.get('tmdb_id')\nseason=params.get('season')\nepisode=params.get('episode')\ncontent_type='tv'\nreturn tmdb_id, season, episode")
        tree,wrapped=p.clone(fn)
        env={}
        exec(compile(tree,'<synthetic test>','exec'),env)
        g=lock()
        self.assertEqual(env['list_sources_locked'](g.params(),g),('82728','1','1'))
        self.assertEqual({field for _,field in wrapped},{'tmdb_id','season','episode','content_type'})
        for expression in ("tmdb_id='920'","season='2'","episode='2'","season,episode=(1,2)"):
            bad=function("tmdb_id=params['tmdb_id']\nseason=params['season']\nepisode=params['episode']\n"+expression+"\nreturn tmdb_id,season,episode")
            tree,_=p.clone(bad);env={};exec(compile(tree,'<synthetic test>','exec'),env)
            guard=lock()
            with self.assertRaisesRegex(p.Hold,'IDENTITY_REWRITE_REJECTED'):env['list_sources_locked'](guard.params(),guard)

    def test_nested_or_unsupported_rebinding_stays_held(self):
        constructs=["tmdb_id=1\ntmdb_id+=1","for season in [1,2]:\n    pass",
                    "tmdb_id=episode=1","with thing as season:\n    pass",
                    "tmdb_id=1\ndef inner():\n    nonlocal tmdb_id\n    tmdb_id=2",
                    "tmdb_id=1\ndel tmdb_id","match x:\n    case season:\n        pass"]
        for construct in constructs:
            with self.subTest(construct=construct),self.assertRaisesRegex(p.Hold,'UNHANDLED_IDENTITY_STORE'):
                p.clone(function(construct))
    def test_guard_failure_cannot_be_swallowed_by_ordinary_handler(self):
        for clause in ('except Exception:', 'except:'):
            fn=function("tmdb_id=params['tmdb_id']\ntry:\n    tmdb_id='920'\n"+clause+"\n    side_effect()\nreturn tmdb_id")
            tree,_=p.clone(fn);calls=[];env={'side_effect':lambda:calls.append('called')}
            exec(compile(tree,'<synthetic test>','exec'),env)
            g=lock()
            with self.assertRaisesRegex(p.Hold,'IDENTITY_REWRITE_REJECTED'):
                env['list_sources_locked'](g.params(),g)
            self.assertEqual(calls,[])

    def test_reviewed_override_is_blocked_before_search_or_dialog(self):
        fn=function("tmdb_id=params['tmdb_id']\nif alternate:\n    custom=dialog()\n    season=2\n    episode=2\nif alternate:\n    result=search()\n    tmdb_id=result\nreturn tmdb_id")
        # AST locations of the synthetic side-effecting branches.
        tree,_=p.clone(fn,override_anchors=((4,5,6),(8,9)))
        calls=[];env={'alternate':True,'dialog':lambda:calls.append('dialog'),'search':lambda:calls.append('search')}
        exec(compile(tree,'<synthetic test>','exec'),env)
        g=lock()
        with self.assertRaisesRegex(p.Hold,'OVERRIDE_BLOCKED'):env['list_sources_locked'](g.params(),g)
        self.assertEqual(calls,[])
        with self.assertRaisesRegex(p.Hold,'REVIEWED_OVERRIDE_BRANCH_UNAVAILABLE'):p.clone(fn,override_anchors=((4,999),))

    def test_alternate_episode_numbers_rejected(self):
        fn=function("season=params['season']\nepisode=params['episode']\n_alt_s,_alt_e=(season,episode)\n_alt_s='2'\nreturn _alt_s,_alt_e")
        tree,wrapped=p.clone(fn);env={}
        exec(compile(tree,'<synthetic test>','exec'),env)
        self.assertTrue(any(f=='_alt_e' for _,f in wrapped))
        g=lock()
        with self.assertRaisesRegex(p.Hold,'IDENTITY_REWRITE_REJECTED'):env['list_sources_locked'](g.params(),g)

    def test_guarded_clone_cannot_change_original_ast(self):
        fn=function("tmdb_id=params['tmdb_id']\nreturn tmdb_id")
        before=ast.dump(fn,include_attributes=True)
        p.clone(fn)
        self.assertEqual(ast.dump(fn,include_attributes=True),before)

    def test_signature_defaults_decorators_annotations_not_executed(self):
        for signature in ("params=secret_default()", "params: private_annotation()=secret_default()", "params, /", "*, params=secret_default()"):
            fn=ast.parse("@secret_decorator()\ndef list_sources("+signature+") -> secret_return():\n    tmdb_id=params['tmdb_id']\n    return tmdb_id").body[0]
            before=ast.dump(fn,include_attributes=True)
            tree,wrapped=p.clone(fn)
            self.assertEqual(p.signature_shape(fn)['decorators'],1)
            # Those function header expressions are absent, not evaluated.
            env={}
            exec(compile(tree,'<synthetic test>','exec'),env)
            guard=lock()
            self.assertEqual(env['list_sources_locked'](guard.params(),guard),'82728')
            self.assertEqual(ast.dump(fn,include_attributes=True),before)
            with self.assertRaises(TypeError):env['list_sources_locked']()
            names={n.id for n in ast.walk(tree) if isinstance(n,ast.Name)}
            self.assertFalse(names&{'secret_decorator','secret_default','private_annotation','secret_return'})

    def test_variadic_arguments_preserved_empty_and_rejected_when_supplied(self):
        fn=ast.parse("def list_sources(params=None,*options,**settings):\n    tmdb_id=params['tmdb_id']\n    return tmdb_id,options,settings").body[0]
        tree,_=p.clone(fn);env={}
        exec(compile(tree,'<synthetic test>','exec'),env)
        guard=lock()
        self.assertEqual(env['list_sources_locked'](guard.params(),guard),('82728',(),{}))
        for args,kwargs in [((1,),{}),((),{'override':True})]:
            guard=lock()
            with self.assertRaisesRegex(p.Hold,'UNREVIEWED_EXTRA_ARGUMENTS'):
                env['list_sources_locked'](guard.params(),guard,*args,**kwargs)
            with self.assertRaisesRegex(p.Hold,'AUTHORIZATION_UNAVAILABLE'):guard.params()

    def test_additional_named_arguments_still_held(self):
        for signature in ("params, extra=None","params, *, override=True","wrong","params, *_petflix_identity_lock"):
            fn=ast.parse("def list_sources("+signature+"):\n    return None").body[0]
            with self.assertRaises(p.Hold):p.clone(fn)

    def test_focused_boundary_report_is_redacted(self):
        fn=function("resolve_only=params.get('resolve_only')=='true'\nif resolve_only:\n    resume=0\nstreams=provider_search('PRIVATE_TOKEN')\nselected_stream=streams[0]\nurl=selected_stream['url']\nsetResolvedUrl(handle,True,ListItem(path=url))\nreturn url")
        rows=p.selected_boundary_rows(fn)
        report='\n'.join(expr for _,_,expr in rows)
        self.assertIn('resolve_only',report)
        self.assertIn('selected_stream',report)
        self.assertIn('setResolvedUrl',report)
        self.assertNotIn('PRIVATE_TOKEN',report)

    def test_clone_hold_still_checks_actual_template_fixtures(self):
        fn=function("resolve_only=params.get('resolve_only')=='true'\nreturn None")
        with patch.object(p,'actual_source',return_value=fn),patch.object(p,'clone',side_effect=p.Hold('UNHANDLED_IDENTITY_STORE at L7')),patch.object(p,'load',return_value=ROUTES),contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertFalse(p.prove(None))
        report=out.getvalue()
        self.assertIn('Private guarded clone: HOLD UNHANDLED_IDENTITY_STORE at L7',report)
        self.assertIn('movie exact request, rewrite rejection and revoked-guard fixture: PASS',report)
        self.assertIn('episode exact request, rewrite rejection and revoked-guard fixture: PASS',report)
        self.assertIn('Provider source identity: NOT PROVEN',report)

    def test_one_route_hold_does_not_skip_other_fixture(self):
        fn=function("resolve_only=params.get('resolve_only')=='true'\nreturn None")
        routes=dict(ROUTES,movie=ROUTES['movie'].replace('tmdb_id=920','tmdb_id=921'))
        with patch.object(p,'actual_source',return_value=fn),patch.object(p,'clone',return_value=(None,[(5223,'season'),(5224,'episode'),(5240,'tmdb_id')])),patch.object(p,'load',return_value=routes),contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertFalse(p.prove(None))
        self.assertIn('movie exact request lock: HOLD REQUEST_IDENTITY_MISMATCH',out.getvalue())
        self.assertIn('episode exact request, rewrite rejection and revoked-guard fixture: PASS',out.getvalue())

    def test_exact_fingerprint_and_source_scope(self):
        raw=('\n'*5186+'def list_sources(params):\n    tmdb_id=params.get("tmdb_id")\n    return tmdb_id\n').encode()
        f=io.BytesIO()
        with zipfile.ZipFile(f,'w') as z:
            z.writestr('root/'+'/'.join(p.PLAYER_PATH),raw)
            z.writestr('userdata/settings.xml','PRIVATE_DATA')
        f.seek(0)
        with zipfile.ZipFile(f) as z:
            with self.assertRaisesRegex(p.Hold,'PLAYER_SOURCE_FINGERPRINT_MISMATCH'):p.actual_source(z)
            with patch.object(p,'PLAYER_SHA',hashlib.sha256(raw).hexdigest()[:16]):
                fn=p.actual_source(z)
                self.assertEqual(fn.lineno,5187)
                p.clone(fn)

if __name__=='__main__':unittest.main(verbosity=2)
