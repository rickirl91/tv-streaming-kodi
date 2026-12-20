"""Synthetic Kodi widget refresh tests for the exact built package."""
import sys,tempfile,zipfile,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch
from contextlib import ExitStack
import build
tmp=tempfile.TemporaryDirectory()
with zipfile.ZipFile(build.build()) as z:z.extractall(tmp.name)
sys.path.insert(0,str(Path(tmp.name)/build.PREFIX))
for name in ('xbmc','xbmcgui','xbmcaddon','xbmcvfs','xbmcplugin'):
    sys.modules[name]=Mock()
import default
import directory as d
import ross_catalogue_playback as cp
import ross_supervised_media as sm
import ross_local_media as local
import ross_episode_browser as episodes
class TestHome(unittest.TestCase):
    def setUp(self):
        for mock in (d.xbmcplugin,d.xbmcgui,d.xbmc):mock.reset_mock()
        d.xbmcplugin.addDirectoryItems.return_value=True
        d.xbmcgui.ListItem.side_effect=lambda **kw:Mock()
        d.xbmcaddon.Addon.return_value.getAddonInfo.return_value='/synthetic/addon'
        self.root=Path('/synthetic/ross')
    def test_only_canonical_widgets_can_refresh_while_playing(self):
        for q in ('?row=animatedmovies&view=home','?view=home&row=favourites','?row=featured&view=hero'):
            self.assertTrue(d.home_widget_route(q),q)
        for q in ('?catalogueplay=movie:1','?local=movie:1','?row=search&view=home','?row=animatedmovies&view=home&mode=wall','?row=featured&view=hero&row=movies','?row=animatedmovies&view=browse','?row=animatedmovies&view=home&page=1','?youtube=1','?episodes=tv:1','?row=blankcache&view=home','?setup=1'):
            self.assertFalse(d.home_widget_route(q),q)
    def test_context_allows_playback_only_for_read_only_widget(self):
        root=self.root
        paths={'special://profile/':str(root),'special://database/':str(root/'Database')}
        with patch.object(default,'roots',return_value=(Path('/synthetic'),Path('/synthetic/master'))),patch.object(default.c,'registry',return_value=({'ross':root},b'reg')),patch.object(default,'active',return_value='ross'),patch.object(default.xbmcvfs,'translatePath',side_effect=paths.__getitem__),patch.object(default.c,'read',return_value=None):
            default.xbmc.Player.return_value.isPlaying.return_value=True
            with self.assertRaises(ValueError):default.ross_context()
            self.assertEqual(default.ross_context(allow_playing=True),root)
            with patch.object(default,'active',return_value='cricky'):
                with self.assertRaises(ValueError):default.ross_context(allow_playing=True)
            with patch.object(default.c,'read',return_value=b'journal'):
                with self.assertRaises(ValueError):default.ross_context(allow_playing=True)
            with patch.object(default.xbmcvfs,'translatePath',return_value='/other'):
                with self.assertRaises(ValueError):default.ross_context(allow_playing=True)
    def render(self,context):
        item={'kind':'movie','key':'movie:1','title':'Example','date':'2020-01-01','poster':'','backdrop':'','genres':[16]}
        with ExitStack() as e:
            for obj,name,value in ((d,'active','ross'),(d,'roots',(Path('/synthetic'),Path('/synthetic/master'))),(cp,'enabled',True),(d.c,'read_snapshot',{'synthetic':True}),(d.syn,'read',({},None)),(d.parity,'display',{}),(d.pilot,'read',(None,None)),(episodes,'read',{}),(local,'display_rows',[]),(d.c,'home_stage','personal'),(d.native,'active_test',False),(d.browse,'visible',[item]),(d.browse,'preview',[item]),(d.pilot,'match',False),(local,'eligible_movie',False),(d,'title_info',{}),(d,'title_art',{}),(d,'category_art',{})):
                e.enter_context(patch.object(obj,name,return_value=value))
            ctx=e.enter_context(patch.object(d,'ross_context',side_effect=context))
            d.main(3,'?row=animatedmovies&view=home')
            return ctx
    def test_widget_during_playback_batches_and_keeps_cache_policy(self):
        def context(*,allow_playing=False):
            if not allow_playing:raise ValueError('playing')
            return self.root
        ctx=self.render(context)
        self.assertEqual(ctx.call_count,2)
        d.xbmcplugin.addDirectoryItems.assert_called_once()
        handle,items,count=d.xbmcplugin.addDirectoryItems.call_args.args
        self.assertEqual(handle,3);self.assertEqual(count,2);self.assertEqual(len(items),2)
        self.assertIn('catalogueplay=movie',items[1][0])
        d.xbmcplugin.addDirectoryItem.assert_not_called()
        d.xbmcplugin.endOfDirectory.assert_called_once_with(3,succeeded=True,cacheToDisc=False)
    def test_profile_changed_before_batch_never_publishes(self):
        ctx=self.render([self.root,Path('/other')])
        self.assertEqual(ctx.call_count,2)
        d.xbmcplugin.addDirectoryItems.assert_not_called()
        d.xbmcplugin.endOfDirectory.assert_called_once_with(3,succeeded=False,cacheToDisc=False)
    def test_delegated_missing_player_item_is_log_only(self):
        props={};window=SimpleNamespace(getProperty=lambda k:props.get(k,''),setProperty=lambda k,v:props.__setitem__(k,v))
        rt=cp.CatalogueRuntime(Mock(),window,Mock(),Mock(),Mock(),Mock())
        rt.session=cp.DelegatedSession({'identity':{'kind':'movie','key':'movie:1','title':'Example','date':'2020-01-01'}},None,lambda:True)
        rt.item=Mock(side_effect=RuntimeError('sensitive'))
        d.xbmcgui.Dialog.reset_mock()
        self.assertTrue(rt.observe(1,True,'https://example.invalid/fixture.mp4',False))
        self.assertEqual(props[cp.STATUS],'MONITOR:PLAYER_ITEM_UNAVAILABLE')
        d.xbmcgui.Dialog.return_value.notification.assert_not_called()
        rt.item=Mock(return_value={'title':'Other','year':2020})
        self.assertTrue(rt.observe(0,True,'https://example.invalid/fixture.mp4',False))
        d.xbmcgui.Dialog.return_value.notification.assert_called_once()
    def test_only_intended_zip_members_change(self):
        with zipfile.ZipFile(build.BASE) as a,zipfile.ZipFile(build.OUTPUT) as b:
            self.assertEqual(set(b.namelist())-set(a.namelist()),{build.PREFIX+n for n in build.ADDED})
            self.assertEqual({n for n in a.namelist() if a.read(n)!=b.read(n)},{build.PREFIX+n for n in (*build.CHANGES,'addon.xml')})
if __name__=='__main__':unittest.main()
