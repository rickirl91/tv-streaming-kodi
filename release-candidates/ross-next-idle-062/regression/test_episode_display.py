"""Presentation-only tests, no network/player access."""
import sys,tempfile,zipfile,unittest,time
from pathlib import Path
from unittest.mock import Mock,patch
import build
TMP=tempfile.TemporaryDirectory()
with zipfile.ZipFile(build.build()) as z:z.extractall(TMP.name)
sys.path.insert(0,str(Path(TMP.name)/build.PREFIX))
import ross_episode_browser as ep
import ross_catalogue_playback as cp
import core as c
ITEM={'key':'tv:1','kind':'tv','title':'Example Show','date':'2024-01-01','poster':'/show.jpg','backdrop':'/hero.jpg'}
SHOW={'id':1,'adult':False,'name':'Example Show','first_air_date':'2024-01-01','seasons':[{'season_number':1,'air_date':'2024-01-01','poster_path':'/season.jpg','overview':'Season summary'}]}
DETAIL={'season_number':1,'poster_path':'/season.jpg','overview':'Season summary','episodes':[{'show_id':1,'season_number':1,'episode_number':1,'id':100,'name':'First episode','air_date':'2024-01-02','still_path':'/still.jpg','overview':'Episode summary','runtime':7}]}
class TestDisplay(unittest.TestCase):
    def setUp(self):
        self.cache=ep.normalize(ITEM,SHOW,1,DETAIL)
        self.root=Path('/synthetic/ross')
    def test_artwork_is_safe_path_only(self):
        for v in ('https://untrusted.invalid/image.jpg','/../secret.jpg','/a.jpg?token=x','/a|b.jpg','//x.jpg'):
            self.assertEqual(ep.image_path(v),'')
        self.assertEqual(ep.image_path('/known.jpg'),'/known.jpg')
    def test_season_uses_real_art_and_native_metadata(self):
        li=Mock()
        ep.season_item(li,ITEM,1,SHOW['seasons'][0],{'logo':'/logo.png'})
        info=li.setInfo.call_args.args[1];art=li.setArt.call_args.args[0]
        self.assertEqual(info['mediatype'],'season')
        self.assertEqual(info['tvshowtitle'],'Example Show')
        self.assertEqual(art['poster'],'https://image.tmdb.org/t/p/w342/season.jpg')
        self.assertEqual(art['fanart'],'https://image.tmdb.org/t/p/w780/hero.jpg')
        self.assertEqual(art['clearlogo'],'https://image.tmdb.org/t/p/w500/logo.png')
    def test_episode_metadata_art_and_fallback(self):
        li=Mock();episode=self.cache['seasons'][0]['episodes'][0]
        display={'season_poster':'/season.jpg','episodes':{'100':ep.display_entry(DETAIL['episodes'][0])}}
        ep.episode_item(li,ITEM,1,episode,display,{})
        info=li.setInfo.call_args.args[1];art=li.setArt.call_args.args[0]
        self.assertEqual((info['mediatype'],info['season'],info['episode'],info['duration']),('episode',1,1,420))
        self.assertEqual(info['plot'],'Episode summary')
        self.assertEqual(art['thumb'],'https://image.tmdb.org/t/p/w780/still.jpg')
        self.assertEqual(art['fanart'],'https://image.tmdb.org/t/p/w780/hero.jpg')
        ep.episode_item(li,ITEM,1,episode,{},{})
        self.assertEqual(li.setArt.call_args.args[0]['thumb'],'https://image.tmdb.org/t/p/w780/hero.jpg')
    def test_display_cache_exact_binding_and_no_arbitrary_url(self):
        with patch.object(ep,'read',return_value=self.cache),patch.object(c,'path',return_value='synthetic'),patch.object(c.tx,'write') as write:
            ep.save_display(self.root,self.cache,DETAIL,Mock())
            raw=write.call_args.args[1]
        with patch.object(c,'_read',return_value=raw):
            data=ep.read_display(self.root,self.cache)
            self.assertEqual(data['episodes']['100']['still'],'/still.jpg')
            self.assertIsNone(ep.read_display(self.root,dict(self.cache,generated_at=self.cache['generated_at']-1)))
        data['episodes']['100']['still']='https://untrusted.invalid/image.jpg'
        with patch.object(c,'_read',return_value=c.dump(data)):
            self.assertIsNone(ep.read_display(self.root,self.cache))
    def test_unmatched_episode_display_is_not_saved(self):
        details=dict(DETAIL,episodes=[dict(DETAIL['episodes'][0],show_id=2)])
        with patch.object(ep,'read',return_value=self.cache),patch.object(c,'path',return_value='synthetic'),patch.object(c.tx,'write') as write:
            ep.save_display(self.root,self.cache,details,Mock())
            self.assertEqual(c.load(write.call_args.args[1])['episodes'],{})
    def test_warm_cache_does_not_refetch(self):
        with patch.object(cp,'enabled',return_value=True),patch.object(ep,'eligible',return_value=ITEM),patch.object(ep,'read',return_value=self.cache),patch.object(ep,'read_display',return_value={}),patch.object(ep,'render',return_value=True),patch.object(ep,'fetch_metadata') as fetch:
            self.assertTrue(cp.render_episodes(1,'?episodes=tv:1&season=1',self.root,None,Mock(),Mock(),Mock()))
            fetch.assert_not_called()
    def test_old_cache_migrates_or_falls_back_without_playback_change(self):
        with patch.object(cp,'enabled',return_value=True),patch.object(ep,'eligible',return_value=ITEM),patch.object(ep,'read',return_value=self.cache),patch.object(ep,'read_display',return_value=None),patch.object(ep,'render',return_value=True),patch.object(cp.cred,'load',return_value='a'*32),patch.object(ep,'fetch_metadata',return_value=DETAIL) as fetch,patch.object(ep,'save_display') as save:
            self.assertTrue(cp.render_episodes(1,'?episodes=tv:1&season=1',self.root,None,Mock(),Mock(),Mock()))
            self.assertEqual(fetch.call_count,1);save.assert_called_once()
            fetch.side_effect=ValueError('network')
            self.assertTrue(cp.render_episodes(1,'?episodes=tv:1&season=1',self.root,None,Mock(),Mock(),Mock()))
    def test_render_uses_exact_existing_stream_target(self):
        gui=Mock();plugin=Mock()
        with patch.object(ep,'eligible',return_value=ITEM),patch.object(ep,'read',return_value=self.cache),patch.object(ep,'read_display',return_value=None),patch.object(ep,'series_display',return_value={}):
            self.assertTrue(ep.render(1,'?episodes=tv:1&season=1',self.root,Mock(),gui,plugin,local_url=lambda _: 'local',stream_url=cp.url))
        args=plugin.addDirectoryItem.call_args.args
        self.assertEqual(args[1],cp.url(('tv:1',1,1,100)))
        self.assertFalse(plugin.addDirectoryItem.call_args.kwargs['isFolder'])
        self.assertEqual(gui.ListItem.return_value.setInfo.call_args.args[1]['mediatype'],'episode')
if __name__=='__main__':unittest.main()
