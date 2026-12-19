import ast
import copy
import unittest

import tmdbmovies_identity_lock as identity
import tmdbmovies_exact_backend as p
from test_tmdbmovies_identity_lock import ROUTES, lock
from test_tmdbmovies_worker_execution import build as build_worker

BODY="""def get_stream_data(imdb_id, content_type, season, episode, progress_callback=None, target_providers=None, override_title=None, override_year=None, tmdb_id=None, _alt_tried=False):
    providers_map={'one':('one',lambda: scrape_one(imdb_id,content_type,season,episode)),
                   'two':('two',lambda: scrape_two(imdb_id,content_type,season,episode,tmdb_id=tmdb_id)),
                   'title':('title',lambda: scrape_title(imdb_id,content_type,season,episode,title_query=override_title)),
                   'alternate':('alt',lambda: scrape_alt(imdb_id,content_type,season,2)),
                   'unknown':('other',lambda: other.method(imdb_id,content_type,season,episode))}
    if content_type=='tv' and season and episode and tmdb_id and not _alt_tried:
        _map=get_episode_numbering_map(tmdb_id)
        _alt=_map.get((int(season),int(episode)))
        if _alt:
            _retry=get_stream_data(imdb_id,content_type,_alt[0],_alt[1],progress_callback,target_providers,override_title,override_year,tmdb_id,True)
            _s2,_f2,_e2,_c2=get_stream_data(imdb_id,content_type,_alt[0],_alt[1],progress_callback,target_providers,override_title,override_year,tmdb_id,True)
    return ([],[],[],False)
"""

def source(body=BODY):
    return ast.parse(body).body[0]

def plans(body=BODY):
    return p.provider_plans(source(body),map_line=2)

class Tests(unittest.TestCase):
    def test_map_only_exact_input_templates(self):
        found,held=plans()
        self.assertEqual([x.function for x in found],['scrape_one','scrape_two'])
        self.assertEqual([x.with_tmdb for x in found],[False,True])
        self.assertEqual(held,3)

    def test_both_retry_sites_removed_without_modifying_adult(self):
        fn=source(); before=ast.dump(fn,include_attributes=True)
        tree=p.without_alternate_branch(fn,branch_line=7,retry_lines=(11,12))
        calls={p.chain.dotted(n.func) for n in ast.walk(tree) if isinstance(n,ast.Call)}
        self.assertNotIn('get_stream_data',calls)
        self.assertNotIn('get_episode_numbering_map',calls)
        self.assertEqual(before,ast.dump(fn,include_attributes=True))

    def test_unknown_retry_path_fails(self):
        with self.assertRaisesRegex(identity.Hold,'ALTERNATE_RETRY_CONTRACT_UNREVIEWED'):
            p.without_alternate_branch(source(),branch_line=7,retry_lines=(11,13))
        body=BODY.replace("    return ([],[],[],False)","    get_stream_data()\n    return ([],[],[],False)")
        with self.assertRaisesRegex(identity.Hold,'ALTERNATE_RETRY_REMAINS'):
            p.without_alternate_branch(source(body),branch_line=7,retry_lines=(11,12))

    def test_exact_worker_and_each_provider_call_template(self):
        factory,key=build_worker()
        for plan in plans()[0]:
            for kind in ROUTES:
                cases=['eligible','wrong_title','wrong_target','override','aborted',
                       'revoked_before_scan','provider_failure','revoked_after_scan','empty','malformed']
                if kind=='episode':cases+=['wrong_episode','wrong_season']
                for scenario in cases:
                    with self.subTest(provider=plan.function,kind=kind,scenario=scenario):
                        p.exercise(plan,factory,key,ROUTES[kind],kind,scenario)

    def test_one_use_and_mutation_rejection(self):
        plan=plans()[0][0]
        g=lock('movie')
        calls=[]
        backend=p.ExactFixtureBackend(plan,g,lambda *a,**k:calls.append(a) or [])
        kwargs=dict(progress_callback=None,target_providers=(plan.key,),
                    override_title=None,override_year=None,tmdb_id='920')
        self.assertEqual(backend('tt0317219','movie',None,None,**kwargs),([],[],[],False))
        with self.assertRaisesRegex(identity.Hold,'BACKEND_ALREADY_USED'):
            backend('tt0317219','movie',None,None,**kwargs)
        self.assertEqual(len(calls),1)
        plan=copy.deepcopy(plan)
        plan.expression.body.args[3]=ast.Constant(2)
        backend=p.ExactFixtureBackend(plan,lock('movie'),lambda *a,**k:[])
        with self.assertRaisesRegex(identity.Hold,'PLAN_MUTATED'):
            backend('tt0317219','movie',None,None,**kwargs)

    def test_duplicate_provider_key_rejected(self):
        with self.assertRaisesRegex(identity.Hold,'PROVIDER_MAP_KEY_UNREVIEWED'):
            plans(BODY.replace("'two':","'one':"))

if __name__=='__main__':unittest.main(verbosity=2)
