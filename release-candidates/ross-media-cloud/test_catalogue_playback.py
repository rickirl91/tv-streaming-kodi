"""Regression cases for the new path, using synthetic installed player data."""
import ast, json, time, unittest, zipfile, tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch
from urllib.parse import parse_qs,urlsplit
from test_candidate import SupervisedStreaming as Base
import ross_catalogue_playback as cp
import ross_supervised_media as sm
import ross_local_media as local
import ross_episode_browser as episodes
import core,build

# Reuse fixture initialization, not the inherited test set.
class CataloguePlayback(unittest.TestCase):
    setUp=Base.setUp
    write_snapshot=Base.write_snapshot
    saved_template=Base.saved_template
    def enable(self):
        core.tx.write(core.path(self.master,cp.REL),cp.ENABLED)
    def install(self):
        home=self.master/'home';home.mkdir()
        lib=home/'addons'/sm.contract.ADDON/'resources'/'lib';lib.mkdir(parents=True)
        p=lib/'entry.py';p.write_text('def run_plugin():\n    if mode == "synthetic":\n        list_sources(params)\n')
        self.saved_template(home,'movie.json','plugin://'+sm.contract.ADDON+'/?mode=synthetic&type=movie&tmdb_id={tmdb}&imdb_id={imdb}&title={title_url}&year={year}')
        f=home/'addons'/sm.contract.HELPER/'resources/players/episode.json'
        f.write_text(json.dumps({'play_episode':'plugin://'+sm.contract.ADDON+'/?mode=synthetic&type=tv&tmdb_id={tmdb}&imdb_id={imdb}&title={title_url}&tv_show_title={showname_url}&season={season}&episode={episode}'}))
        return home,p
    def test_policy_defaults_off_and_rejects_bad_record(self):
        self.assertFalse(cp.enabled(self.master))
        self.enable();self.assertTrue(cp.enabled(self.master))
        core.tx.write(core.path(self.master,cp.REL),b'{"enabled":true}')
        self.assertFalse(cp.enabled(self.master))
    def test_dynamic_selector_rejects_arbitrary_and_duplicate_fields(self):
        for selection in [('movie:920',None,None,None),('tv:82728',1,1,900)]:
            self.assertEqual(cp.route('?'+urlsplit(cp.url(selection)).query),selection)
        for query in ('?catalogueplay=movie:920&source=https://example.invalid','?catalogueplay=movie:920&catalogueplay=movie:1','?catalogueplay=tv:82728&season=1','?local=movie:920'):
            with self.assertRaises((ValueError,TypeError)):cp.route(query)
    def test_current_catalogue_required_before_mailbox(self):
        w=Mock();w.getProperty.return_value=str(self.now)
        query='?catalogueplay=movie:920'
        with self.assertRaises(ValueError):cp.select(self.master,self.root,query,self.guard,w)
        self.enable();cp.select(self.master,self.root,query,self.guard,w)
        w.setProperty.assert_called_once();w.reset_mock()
        self.snap['blocked']=['movie:920'];self.write_snapshot()
        with self.assertRaises(ValueError):cp.select(self.master,self.root,query,self.guard,w)
        w.setProperty.assert_not_called()
    def test_metadata_identity_is_dynamic_and_verified(self):
        i=local.current_identity(self.root,('movie:920',None,None,None),self.guard,self.now)
        d={'id':920,'adult':False,'title':'Cars','release_date':self.movie['date'],'external_ids':{'imdb_id':'tt0317219'}}
        self.assertEqual(cp.metadata_fields(d,i)['imdb'],'tt0317219')
        for field,value in [('id',999),('adult',True),('title','Other'),('release_date','2000-01-01'),('external_ids',{'imdb_id':'bad'})]:
            with self.assertRaises(ValueError):cp.metadata_fields(dict(d,**{field:value}),i)
        e=local.current_identity(self.root,('tv:82728',1,1,900),self.guard,self.now)
        fields=cp.metadata_fields({'id':82728,'adult':False,'name':'Bluey','first_air_date':self.tv['date'],'external_ids':{'imdb_id':'tt7678620'}},e)
        self.assertEqual(fields,{'tmdb':82728,'imdb':'tt7678620','title':'Magic Xylophone','showname':'Bluey','season':1,'episode':1})
    def test_functional_dispatch_accepts_new_version_source_and_lines(self):
        home,p=self.install()
        first=cp.player_template(home,self.master,'movie')
        p.write_text('\n'*17+'def run_plugin():\n    if mode == "synthetic":\n        list_sources(params)\n')
        self.assertEqual(first,cp.player_template(home,self.master,'movie'))
        self.assertEqual(cp.player_template(home,self.master,'episode').media,'episode')
        p.write_text('def run_plugin():\n    if mode == "synthetic":\n        browse()\n')
        with self.assertRaises(ValueError):cp.player_template(home,self.master,'movie')
    def test_ambiguous_dispatch_not_recovered(self):
        home,p=self.install()
        p.write_text('def run_plugin():\n    if mode == "synthetic":\n        list_sources(params)\n    if mode == "synthetic":\n        list_sources(params)\n')
        with self.assertRaises(ValueError):cp.player_template(home,self.master,'movie')
    def test_unprepared_episode_fetch_and_exact_catalogue_row(self):
        self.enable()
        core.tx.write(core.path(self.root,episodes.REL),None)
        show={'id':82728,'adult':False,'name':'Bluey','first_air_date':self.tv['date'],'seasons':[{'season_number':1,'air_date':'2018-10-01'}]}
        detail={'season_number':1,'episodes':[{'show_id':82728,'season_number':1,'episode_number':1,'id':900,'name':'Magic Xylophone','air_date':'2018-10-01'}]}
        gui=Mock();plugin=Mock()
        with patch.object(cp.cred,'load',return_value='a'*32),patch.object(episodes,'fetch_metadata',side_effect=[show,show,detail]):
            cp.render_episodes(1,'?episodes=tv:82728',self.root,self.master,self.guard,gui,plugin)
            self.assertTrue(plugin.addDirectoryItem.call_args.kwargs['isFolder'])
            cp.render_episodes(1,'?episodes=tv:82728&season=1',self.root,self.master,self.guard,gui,plugin)
        self.assertFalse(plugin.addDirectoryItem.call_args.kwargs['isFolder'])
        self.assertEqual(plugin.addDirectoryItem.call_args.args[1],cp.url(('tv:82728',1,1,900)))
    def runtime(self,home):
        props={};launch=[]
        class Window:
            def getProperty(self,key):return props.get(key,'')
            def setProperty(self,key,value):props[key]=value
            def clearProperty(self,key):props.pop(key,None)
        def rpc(raw):
            return json.dumps({'jsonrpc':'2.0','id':1,'result':{'addon':{'addonid':sm.contract.ADDON,'version':'2.0.0','enabled':True}}})
        xbmc=SimpleNamespace(PLAYLIST_VIDEO=1,PLAYLIST_MUSIC=0,PlayList=lambda _:SimpleNamespace(size=lambda:0),executeJSONRPC=rpc,executebuiltin=launch.append)
        player=SimpleNamespace(isPlaying=lambda:False,consume_start=lambda:0)
        rt=cp.CatalogueRuntime(player,Window(),lambda:'ross',lambda:(home,self.master),xbmc,Mock())
        rt.context=lambda:(home,self.master,self.root,b'registry')
        return rt,props,launch
    def test_runtime_launches_exact_selection_without_arm(self):
        self.enable();home,_=self.install();rt,props,launch=self.runtime(home)
        fields={'tmdb':920,'imdb':'tt0317219','title':'Cars','year':2006}
        rt.before()
        cp.select(self.master,self.root,'?catalogueplay=movie:920',self.guard,rt.window)
        with patch.object(cp.cred,'load',return_value='a'*32),patch.object(cp,'metadata',return_value=fields):
            rt.before();rt.worker.join(1);rt.before()
        self.assertEqual(len(launch),1)
        self.assertEqual(parse_qs(urlsplit(launch[0][len('PlayMedia('):-1]).query)['tmdb_id'],['920'])
        self.assertIsNone(sm.read(self.master)[0])
        rt.before();self.assertEqual(len(launch),1)
        rt.item=lambda source:{'title':'Cars','year':2006}
        self.assertTrue(rt.observe(1,True,'https://example.invalid/test.mp4',False))
        self.snap['blocked']=['movie:920'];self.write_snapshot()
        self.assertFalse(rt.observe(0,True,'https://example.invalid/test.mp4',False))
    def test_episode_runtime_launch_and_disable(self):
        self.enable();home,_=self.install();rt,props,launch=self.runtime(home)
        fields={'tmdb':82728,'imdb':'tt7678620','title':'Magic Xylophone','showname':'Bluey','season':1,'episode':1}
        rt.before()
        cp.select(self.master,self.root,'?'+urlsplit(cp.url(('tv:82728',1,1,900))).query,self.guard,rt.window)
        with patch.object(cp.cred,'load',return_value='a'*32),patch.object(cp,'metadata',return_value=fields):
            rt.before();rt.worker.join(1);rt.before()
        self.assertEqual(len(launch),1)
        query=parse_qs(urlsplit(launch[0][len('PlayMedia('):-1]).query)
        self.assertEqual((query['tmdb_id'],query['season'],query['episode']),(['82728'],['1'],['1']))
        rt.item=lambda source:{'title':'Magic Xylophone','showtitle':'Bluey','season':1,'episode':1}
        self.assertTrue(rt.observe(1,True,'https://example.invalid/test.mp4',False))
        core.tx.write(core.path(self.master,cp.REL),None)
        self.assertFalse(rt.observe(0,True,'https://example.invalid/test.mp4',False))
    def test_expired_selection_never_launches(self):
        self.enable();home,_=self.install();rt,props,launch=self.runtime(home)
        rt.before();props[cp.MAILBOX]=str(self.now-10)+'|?catalogueplay=movie:920'
        with patch.object(cp,'metadata') as read:
            rt.before();read.assert_not_called()
        self.assertEqual(launch,[])
    def test_revocation_during_metadata_lookup_prevents_launch(self):
        self.enable();home,_=self.install();rt,props,launch=self.runtime(home)
        rt.before()
        cp.select(self.master,self.root,'?catalogueplay=movie:920',self.guard,rt.window)
        with patch.object(cp.cred,'load',return_value='a'*32),patch.object(cp,'metadata',return_value={'tmdb':920,'imdb':'tt0317219','title':'Cars','year':2006}):
            rt.before();rt.worker.join(1)
            self.snap['blocked']=['movie:920'];self.write_snapshot();rt.before()
        self.assertEqual(launch,[]);self.assertIsNone(rt.session)
    def test_metadata_failure_reports_fixed_reason_without_exception_text(self):
        self.enable();home,_=self.install();rt,props,launch=self.runtime(home)
        rt.before();cp.select(self.master,self.root,'?catalogueplay=movie:920',self.guard,rt.window)
        with patch.object(cp.cred,'load',return_value='a'*32),patch.object(cp,'metadata',side_effect=sm.Hold('IMDB_ID_UNAVAILABLE')):
            rt.before();rt.worker.join(1);rt.before()
        self.assertEqual(props[cp.STATUS],'HELD:IMDB_ID_UNAVAILABLE')
        self.assertEqual(launch,[])
        self.assertEqual(cp.failure_code(RuntimeError('https://secret.invalid/?token=test'),'PLAYER_ROUTE_FAILED'),'PLAYER_ROUTE_FAILED')
    def test_player_disabled_reports_distinct_reason(self):
        self.enable();home,_=self.install();rt,props,launch=self.runtime(home)
        rt.before();cp.select(self.master,self.root,'?catalogueplay=movie:920',self.guard,rt.window)
        with patch.object(rt,'addon_ready',side_effect=sm.Hold('PLAYER_UNAVAILABLE')):
            rt.before()
        self.assertEqual(props[cp.STATUS],'HELD:PLAYER_UNAVAILABLE')
        self.assertEqual(launch,[])
    def test_guard_distinguishes_unverified_source_and_stops(self):
        self.enable();home,_=self.install();rt,props,launch=self.runtime(home)
        identity=local.current_identity(self.root,('movie:920',None,None,None),self.guard,self.now)
        rt.session=sm.Session({'identity':identity},None,lambda:True)
        self.assertFalse(rt.observe(1,True,'http://example.invalid/test.mp4',False))
        self.assertEqual(props[cp.STATUS],'STOPPED_BY_GUARD:SOURCE_NOT_ALLOWED')
        self.assertIsNone(rt.session)
    def test_packaged_ui_and_runtime_are_wired(self):
        with tempfile.TemporaryDirectory() as td:
            output=build.build(output=Path(td)/build.OUTPUT.name)
            self.check_packaged(output)
    def check_packaged(self,output):
        with zipfile.ZipFile(output) as z:
            p=build.PREFIX
            self.assertIn(b'playback.select',z.read(p+'directory.py'))
            self.assertIn(b'playback.render_episodes',z.read(p+'directory.py'))
            self.assertIn(b'playback.url',z.read(p+'wall.py'))
            self.assertIn(b'ross_catalogue_playback.Runtime',z.read(p+'ross_watchdog.py'))
            self.assertIn(b'playback.parent_manage',z.read(p+'default.py'))
            self.assertIn(b'0.5.51~rc1',z.read(p+'addon.xml'))

del Base

if __name__=='__main__':unittest.main()
