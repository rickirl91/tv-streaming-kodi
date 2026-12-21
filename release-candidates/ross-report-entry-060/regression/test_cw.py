"""Synthetic native feed and widget tests, never contacts Trakt."""
import sys,tempfile,zipfile,unittest,time,json
from pathlib import Path
from unittest.mock import Mock,patch
import build
TMP=tempfile.TemporaryDirectory()
with zipfile.ZipFile(build.build()) as z:z.extractall(TMP.name)
sys.path.insert(0,str(Path(TMP.name)/build.PREFIX))
import core as c
import ross_continue_watching as cw
import ross_catalogue_playback as cp
import ross_episode_browser as ep
MOVIE={'key':'movie:1','kind':'movie','title':'Example Movie','date':'2024-01-01','poster':'/poster.jpg','backdrop':'/hero.jpg'}
TV={'key':'tv:2','kind':'tv','title':'Example Show','date':'2024-01-01','poster':'/poster.jpg','backdrop':'/hero.jpg'}
M={'file':'plugin://plugin.video.themoviedb.helper/?info=play&tmdb_type=movie&tmdb_id=1','uniqueid':{'tmdb':'1'},'resume':{'position':125,'total':500}}
T={'file':'plugin://plugin.video.themoviedb.helper/?info=play&tmdb_type=tv&tmdb_id=2','uniqueid':{'tvshow.tmdb':'2'},'showtitle':'Example Show','season':1,'episode':2,'resume':{'position':42,'total':500}}
MR={'key':'movie:1','season':None,'episode':None,'position':125,'total':500}
TR={'key':'tv:2','season':1,'episode':2,'position':42,'total':500}
class TestCW(unittest.TestCase):
    def setUp(self):
        self.p=patch.object(cw.cat,'_visible_validated',return_value=[MOVIE,TV]);self.p.start();self.addCleanup(self.p.stop)
        self.root=Path('/synthetic/ross')
    def test_native_identity_and_resume_fields(self):
        self.assertEqual(cw.extract({},[M,T,M]),[MR,TR])
    def test_rejects_unapproved_mismatched_and_arbitrary_callbacks(self):
        rows=[dict(M,file=M['file'].replace('tmdb_id=1','tmdb_id=9'),uniqueid={'tmdb':'9'}),dict(M,uniqueid={'tmdb':'9'}),dict(M,file='https://example.invalid/video.mp4'),dict(T,showtitle='Different'),dict(T,episode=None)]
        self.assertEqual(cw.extract({},rows),[])
    def test_current_catalogue_filter_always_applies(self):
        with patch.object(cw.cat,'_visible_validated',return_value=[TV]):
            self.assertEqual(cw.allowed({},[MR,TR]),[(TR,TV)])
    def test_playback_refresh_uses_cache_only(self):
        xbmc=Mock();window=Mock()
        with patch.object(cw,'read',side_effect=[{'saved':0,'rows':[MR]},None]):
            self.assertEqual(cw.refresh(self.root,{},Mock(),xbmc,window,playing=True),[(MR,MOVIE)])
        xbmc.executeJSONRPC.assert_not_called()
    def test_idle_native_refresh_and_sanitized_cache(self):
        xbmc=Mock();window=Mock();xbmc.executeJSONRPC.return_value=json.dumps({'id':1,'result':{'files':[M,T]}})
        with patch.object(cw,'read',return_value=None),patch.object(cw,'write') as write:
            self.assertEqual(cw.refresh(self.root,{},Mock(),xbmc,window),[(MR,MOVIE),(TR,TV)])
            self.assertEqual(write.call_args.args[2],[MR,TR])
        window.setProperty.assert_called_once_with(cw.STATUS,'READY:2:2')
    def test_cached_on_feed_failure(self):
        xbmc=Mock();xbmc.executeJSONRPC.return_value='invalid'
        with patch.object(cw,'read',side_effect=[{'saved':0,'rows':[MR]},None]):
            self.assertEqual(cw.refresh(self.root,{},Mock(),xbmc,Mock()),[(MR,MOVIE)])
    def test_dismissal_local_and_changed_progress_reappears(self):
        with patch.object(cw,'read',return_value={'rows':[MR]}):
            self.assertEqual(cw.visible(self.root,{},[MR]),[])
            changed=dict(MR,position=130)
            self.assertEqual(cw.visible(self.root,{},[changed]),[(changed,MOVIE)])
    def test_routes_exact_and_not_arbitrary(self):
        self.assertEqual(cw.route('cwplay',cw.query('cwplay',TR)),('tv:2',1,2))
        for q in ('?cwplay=movie:1&source=x','?cwplay=tv:2','?cwplay=tv:2&season=1&episode=0','?cwplay=movie:1&season=1&episode=1'):
            with self.assertRaises(ValueError):cw.route('cwplay',q)
    def test_render_preserves_resume_and_only_own_routes(self):
        gui=Mock();plugin=Mock();plugin.addDirectoryItems.return_value=True
        with patch.object(c,'read_snapshot',return_value={}),patch.object(cw,'refresh',return_value=[(MR,MOVIE),(TR,TV)]):
            self.assertTrue(cw.render(1,self.root,Mock(),Mock(),gui,plugin))
        batch=plugin.addDirectoryItems.call_args.args[1]
        self.assertEqual(batch[0][0],c.URL+cw.query('cwplay',MR))
        self.assertEqual(batch[1][0],c.URL+cw.query('cwplay',TR))
        gui.ListItem.return_value.getVideoInfoTag.return_value.setResumePoint.assert_any_call(125.,500.)
    def test_movie_and_episode_dispatch_use_current_catalogue_selector(self):
        with patch.object(cw,'selected',return_value=(MR,MOVIE)),patch.object(cp,'enabled',return_value=True),patch.object(cp,'select') as select:
            cw.play(self.root,None,'',Mock(),Mock())
            self.assertIn('catalogueplay',select.call_args.args[2])
        cache={'show':{'key':'tv:2','title':'Example Show','date':'2024-01-01'},'seasons':[{'season':1,'episodes':[{'episode':2,'id':200}]}]}
        with patch.object(cw,'selected',return_value=(TR,TV)),patch.object(cp,'enabled',return_value=True),patch.object(ep,'read',return_value=cache),patch.object(cp,'select') as select:
            cw.play(self.root,None,'',Mock(),Mock())
            self.assertEqual(cp.route(select.call_args.args[2]),('tv:2',1,2,200))
    def test_parent_row_insert_is_idempotent(self):
        previous=[c.row('Movies',c.URL+'?row=movies&view=home')]
        with patch.object(c,'home_stage',return_value='personal'),patch.object(c,'check_home',return_value=previous):
            result=c.plan_continue_home(self.root)
        items=c.load(result[c.node('homewidgets')]);self.assertEqual(items,[c.CW_ROW]+previous)
        with patch.object(c,'home_stage',return_value='personal'),patch.object(c,'check_home',return_value=items):
            self.assertEqual(c.plan_continue_home(self.root),result)
        self.assertIn(c.CW_ROW,c.allowed_home_rows())
if __name__=='__main__':unittest.main()
