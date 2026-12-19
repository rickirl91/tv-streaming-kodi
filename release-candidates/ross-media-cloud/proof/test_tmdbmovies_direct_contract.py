import io,json,unittest,zipfile
from urllib.parse import parse_qs,urlsplit
from tmdbmovies_direct_contract import contract,render,inspect,matching_dispatch,literal_dispatch_anchors,route_shape,param_read_anchors
BASE='plugin://plugin.video.tmdbmovies/'
MOV=BASE+'?action=play_movie&tmdb_id={tmdb}&title={title}'
EP=BASE+'?action=play_episode&tmdb_id={tmdb}&season={season}&episode={episode}'
class Tests(unittest.TestCase):
    def test_exact_movie_binding(self):
        c,status=contract(MOV,'movie')
        self.assertEqual(status,'DIRECT_ID_CANDIDATE')
        p=urlsplit(render(c,{'tmdb':29,'title':'example&action=search'}))
        self.assertEqual(p.netloc,'plugin.video.tmdbmovies')
        self.assertEqual(parse_qs(p.query),{'action':['play_movie'],'tmdb_id':['29'],'title':['example&action=search']})
    def test_exact_episode_binding(self):
        c,status=contract([{'path':EP,'is_folder':False}],'episode')
        self.assertEqual(status,'DIRECT_ID_CANDIDATE')
        self.assertEqual(parse_qs(urlsplit(render(c,{'tmdb':65,'season':2,'episode':8})).query),{'action':['play_episode'],'tmdb_id':['65'],'season':['2'],'episode':['8']})
    def test_reject_search_other_plugin_and_fallback(self):
        for route in [MOV.replace('play_movie','search_movie'),MOV.replace('tmdbmovies','youtube'),[MOV,'https://private.example/path'],{'path':MOV,'is_folder':True},BASE+'?action={title}&tmdb_id={tmdb}',BASE+'?mode=play&tmdb_id={tmdb}&next=https://private.example/path']:
            self.assertIsNone(contract(route,'movie')[0])
    def test_reject_ambiguous_and_missing_identity(self):
        for route in [EP.replace('&episode={episode}',''),EP.replace('{episode}','8'),EP.replace('{tmdb}','{title}'),EP+'&tmdb_id={tmdb}',EP+'&id={tmdb}']:
            self.assertIsNone(contract(route,'episode')[0])
    def test_render_reject_invalid_identity(self):
        c,_=contract(EP,'episode')
        for identity in [{'tmdb':True,'season':1,'episode':1},{'tmdb':2,'season':-1,'episode':1},{'tmdb':3,'season':1,'episode':'1&foo=evil'},{'tmdb':4,'season':1},{'tmdb':5,'season':1,'episode':1,'url':'https://secret'}]:
            with self.assertRaises(ValueError):render(c,identity)
    def test_no_secret_in_report(self):
        f=io.BytesIO()
        with zipfile.ZipFile(f,'w') as z:
            p='userdata/addon_data/plugin.video.themoviedb.helper/players/'
            z.writestr(p+'a.json',json.dumps({'play_movie':MOV,'play_episode':EP}))
            z.writestr(p+'b.json',json.dumps({'plugin':'plugin.video.tmdbmovies','play_movie':BASE+'?action=secret&tmdb_id={tmdb}&private=DO_NOT_PRINT'}))
            z.writestr('userdata/settings.xml','SHOULD_NEVER_READ')
        f.seek(0)
        with zipfile.ZipFile(f) as z:report='\n'.join(inspect(z))
        self.assertIn('movie exact synthetic request binding: PASS',report)
        self.assertIn('episode exact synthetic request binding: PASS',report)
        for literal in ('DO_NOT_PRINT','SHOULD_NEVER_READ','secret','plugin://'):
            self.assertNotIn(literal,report)
    def test_anchor_only_recognised_action(self):
        code=b"if params.get('action')=='play_movie':\n  token='private secret'\n  launch()\n"
        self.assertEqual(matching_dispatch(code,{'play_movie'}),[('play_movie',1)])
        c,_=contract(MOV,'movie')
        self.assertEqual(literal_dispatch_anchors(code,[c]),[('action',1)])
    def test_documented_movie_and_episode_id_semantics(self):
        c,status=contract(MOV.replace('{tmdb}','{id}'),'movie')
        self.assertEqual(status,'DIRECT_ID_CANDIDATE')
        self.assertIn('tmdb_id=123',render(c,{'tmdb':123,'title':'fixture'}))
        self.assertEqual(contract(EP.replace('{tmdb}','{id}'),'episode')[1],'AMBIGUOUS_PROVIDER_ID')
        self.assertEqual(contract(EP.replace('{tmdb}','{eptmdb}'),'episode')[1],'AMBIGUOUS_PROVIDER_ID')
        self.assertEqual(contract(EP.replace('{tmdb}','{tvdb}'),'episode')[1],'AMBIGUOUS_PROVIDER_ID')
    def test_documented_encoding_preserves_exact_title_and_id(self):
        for suffix,expected in [('_url','A%20%2B%20B%20%26%20C'),('_url+','A+%2B+B+%26+C')]:
            c,status=contract(MOV.replace('{title}','{title'+suffix+'}'),'movie')
            self.assertEqual(status,'DIRECT_ID_CANDIDATE')
            route=render(c,{'tmdb':42,'title':'A + B & C'})
            self.assertIn('title='+expected,route)
            self.assertEqual(parse_qs(urlsplit(route).query)['title'],['A + B & C'])
        c,status=contract(EP+'&title={showname_url}&year={showyear}','episode')
        self.assertEqual(status,'DIRECT_ID_CANDIDATE')
        route=render(c,{'tmdb':42,'season':1,'episode':2,'showname':'A + B','showyear':2024})
        self.assertEqual(parse_qs(urlsplit(route).query)['title'],['A + B'])
    def test_unreviewed_variables_and_static_secondary_identity_stay_held(self):
        for media,route in [('movie',MOV.replace('{title}','{title_escaped}')),
                            ('movie',MOV.replace('{title}','{poster_url}')),
                            ('movie',MOV.replace('{title}','{secret_key}')),
                            ('movie',MOV+'&episode_id=42'),('movie',MOV+'&imdb_id=tt1234567'),
                            ('movie',MOV.replace('play_movie','play_episode')),
                            ('episode',EP+'&movie_id={tmdb}'),('episode',EP.replace('{episode}','{episode_url}'))]:
            self.assertIsNone(contract(route,media)[0],route)
    def test_held_template_shape_never_exposes_unknown_names_or_literals(self):
        raw=BASE+'?action=PRIVATE_ACTION&tmdb_id={tmdb}&title={showname_url+}&SECRET_FIELD={SECRET_VALUE}'
        shape=route_shape(raw)
        self.assertIn('title=showname:plus',shape)
        self.assertIn('tmdb_id=tmdb',shape)
        for value in ('PRIVATE_ACTION','SECRET_FIELD','SECRET_VALUE','plugin://'):
            self.assertNotIn(value,shape)
        self.assertIsNone(contract(raw,'movie')[0])
    def test_custom_placeholder_substitution_is_not_trusted(self):
        f=io.BytesIO()
        with zipfile.ZipFile(f,'w') as z:
            p='userdata/addon_data/plugin.video.themoviedb.helper/players/'
            z.writestr(p+'a.json',json.dumps({'play_movie':MOV,'substitute':{'tmdb':{'string':'PRIVATE_OVERRIDE'}}}))
        f.seek(0)
        with zipfile.ZipFile(f) as z:report='\n'.join(inspect(z))
        self.assertIn('CUSTOM_SUBSTITUTION_REVIEW',report)
        self.assertIn('movie distinct direct identity candidates: 0',report)
        self.assertNotIn('PRIVATE_OVERRIDE',report)
    def test_installed_param_reads_only(self):
        code=b"params.get('tmdb_id')\nparams['title']\nother.get('tmdb_id')\nparams.get('PRIVATE_KEY')\n"
        self.assertEqual(param_read_anchors(code,{'tmdb_id','title'}),[('title',2),('tmdb_id',1)])
    def test_multiple_candidates_report_hold_count(self):
        f=io.BytesIO()
        with zipfile.ZipFile(f,'w') as z:
            p='userdata/addon_data/plugin.video.themoviedb.helper/players/'
            z.writestr(p+'a.json',json.dumps({'play_movie':MOV}))
            z.writestr(p+'b.json',json.dumps({'play_movie':MOV.replace('play_movie','play')}))
        f.seek(0)
        with zipfile.ZipFile(f) as z:out='\n'.join(inspect(z))
        self.assertIn('movie distinct direct identity candidates: 2',out)
        self.assertNotIn('movie exact synthetic request binding: PASS',out)
if __name__=='__main__':unittest.main(verbosity=2)
