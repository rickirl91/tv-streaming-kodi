import io,json,unittest,zipfile
from urllib.parse import parse_qs,urlsplit
from tmdbmovies_direct_contract import contract,render,inspect,matching_dispatch,literal_dispatch_anchors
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
