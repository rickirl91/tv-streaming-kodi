"""Synthetic request/observation tests; never contacts or plays real sources."""
import sys, tempfile, unittest, zipfile
from pathlib import Path
from unittest.mock import Mock, patch
from types import SimpleNamespace
import build
from unittest import TestCase
# Test the actual candidate, not an installed Kodi environment.
tmp=tempfile.TemporaryDirectory()
with zipfile.ZipFile(build.build()) as z:z.extractall(tmp.name)
sys.path.insert(0,str(Path(tmp.name)/build.PREFIX))
import ross_catalogue_playback as cp
import ross_supervised_media as sm
import core
SRC='https://example.invalid/fixture.mp4'
ID={'kind':'movie','key':'movie:1','title':'Example','date':'2020-01-01'}
class TestMonitor(TestCase):
    def setUp(self):
        self.now=0
        self.valid=True
        self.session=cp.MonitorSession({'identity':ID},None,lambda:self.valid,lambda:self.now)
        self.good=lambda source:{'title':'Example','year':2020}
        self.bad=lambda source:{'title':'Different','year':2020}
    def inspect(self,starts=0,video=True,source=SRC,playlist=False,item=None):
        return self.session.inspect(starts,video,source,playlist,item or self.good)
    def test_strict_is_default_and_explicit_mode_roundtrip(self):
        with patch.object(cp.c,'_read',return_value=cp.ENABLED):
            self.assertEqual(cp.mode(None),'strict')
        with patch.object(cp.c,'_read',return_value=cp.MONITOR):
            self.assertTrue(cp.enabled(None));self.assertEqual(cp.mode(None),'monitor')
        with patch.object(cp.c,'_read',return_value=b'{"enabled":true}'):
            self.assertFalse(cp.enabled(None))
    def test_waits_for_video_to_initialise(self):
        self.assertEqual(self.inspect(video=False,source=''),(True,'PLAYBACK_NOT_VIDEO'))
        self.now=1
        self.assertTrue(self.inspect(starts=1)[0])
        self.assertIsNotNone(self.session.source)
    def test_avstart_before_video_flag(self):
        self.assertEqual(self.inspect(starts=1,video=False,source=''),(True,'PLAYBACK_NOT_VIDEO'))
        self.assertTrue(self.inspect()[0])
        self.assertIsNotNone(self.session.source)
    def test_wrong_reported_title_is_warning(self):
        self.assertEqual(self.inspect(starts=1,item=self.bad),(True,'PLAYBACK_METADATA_MISMATCH'))
        self.assertTrue(self.inspect(item=self.good)[0])
    def test_missing_player_item_is_warning(self):
        self.assertEqual(self.inspect(starts=1,item=Mock(side_effect=RuntimeError('secret'))),(True,'PLAYER_ITEM_UNAVAILABLE'))
    def test_profile_or_catalogue_revocation_still_blocks(self):
        self.valid=False
        self.assertEqual(self.inspect(),(False,'PLAYBACK_CONTEXT_CHANGED'))
    def test_playlist_still_blocks(self):
        self.assertEqual(self.inspect(playlist=True),(False,'PLAYBACK_PLAYLIST_BLOCKED'))
    def test_transport_still_blocks(self):
        self.assertEqual(self.inspect(starts=1,source='http://example.invalid/video.mp4'),(False,'SOURCE_NOT_ALLOWED'))
    def test_start_timeout_still_blocks(self):
        self.now=sm.START_TTL
        self.assertEqual(self.inspect(video=False),(False,'NO_PLAYBACK_START'))
    def test_second_start_still_blocks(self):
        self.assertTrue(self.inspect(starts=1)[0])
        self.assertEqual(self.inspect(starts=1),(False,'PLAYBACK_SESSION_CHANGED'))
    def test_source_change_after_start_still_blocks(self):
        self.assertTrue(self.inspect(starts=1)[0])
        self.assertEqual(self.inspect(source='https://example.invalid/other.mp4'),(False,'PLAYBACK_SESSION_CHANGED'))
    def test_idle_ends_started_session(self):
        self.assertTrue(self.inspect(starts=1)[0]);self.assertFalse(self.session.idle(0))
    def test_monitor_runtime_warns_without_raw_details(self):
        props={}
        window=SimpleNamespace(getProperty=lambda k:props.get(k,''),setProperty=lambda k,v:props.__setitem__(k,v))
        xbmc=Mock();rt=cp.CatalogueRuntime(Mock(),window,Mock(),Mock(),xbmc,Mock())
        rt.session=self.session
        self.assertTrue(rt.observe(0,False,'',False))
        self.assertEqual(props[cp.STATUS],'MONITOR:PLAYBACK_NOT_VIDEO')
        rt.item=Mock(side_effect=ValueError('secret'))
        self.assertTrue(rt.observe(1,True,SRC,False))
        self.assertEqual(props[cp.STATUS],'MONITOR:PLAYER_ITEM_UNAVAILABLE')
        self.assertNotIn('secret',str(xbmc.log.call_args_list))
    def test_strict_runtime_still_rejects_nonvideo(self):
        props={}
        window=SimpleNamespace(getProperty=lambda k:props.get(k,''),setProperty=lambda k,v:props.__setitem__(k,v))
        rt=cp.CatalogueRuntime(Mock(),window,Mock(),Mock(),Mock(),Mock())
        rt.session=sm.Session({'identity':ID},None,lambda:True)
        self.assertFalse(rt.observe(0,False,'',False))
        self.assertEqual(props[cp.STATUS],'STOPPED_BY_GUARD:PLAYBACK_NOT_VIDEO')
    def test_parent_monitor_requires_confirmation(self):
        D=Mock();D.select.return_value=2;D.yesno.return_value=False
        with patch.object(cp,'mode',return_value='strict'),patch.object(cp.c.tx,'write') as write:
            cp.parent_manage(None,None,None,Mock(),D);write.assert_not_called()
        D.yesno.return_value=True
        with patch.object(cp,'mode',return_value='strict'),patch.object(cp.c,'path',return_value='stub'),patch.object(cp.c.tx,'write') as write:
            cp.parent_manage(None,None,None,Mock(),D);write.assert_called_once_with('stub',cp.MONITOR)
    def test_mode_is_selected_only_for_valid_pending_request(self):
        from queue import SimpleQueue
        props={};launch=[]
        window=SimpleNamespace(getProperty=lambda k:props.get(k,''),setProperty=lambda k,v:props.__setitem__(k,v),clearProperty=lambda k:props.pop(k,None))
        xbmc=SimpleNamespace(PLAYLIST_VIDEO=1,PLAYLIST_MUSIC=0,PlayList=lambda _:SimpleNamespace(size=lambda:0),executebuiltin=launch.append)
        player=SimpleNamespace(isPlaying=lambda:False,consume_start=lambda:0)
        rt=cp.CatalogueRuntime(player,window,lambda:'ross',lambda:('home','master'),xbmc,Mock(),clock=lambda:0)
        context=('home','master','root',b'registry')
        rt.context=lambda:context
        rt.addon_ready=Mock()
        queue=SimpleQueue();queue.put(({'synthetic':True},None))
        rt.pending=(0,context,('movie:1',None,None,None),ID,queue)
        with patch.object(cp,'mode',return_value='monitor'),patch.object(cp.local,'current_identity',return_value=ID),patch.object(cp,'player_template'),patch.object(cp.contract,'render',return_value='synthetic'):
            rt.before()
            self.assertEqual(launch,['PlayMedia(synthetic)'])
            self.assertIsInstance(rt.session,cp.MonitorSession)
            self.assertTrue(rt.session.alive())
            with patch.object(cp,'mode',return_value='strict'):
                self.assertFalse(rt.session.alive())
    def test_zip_only_two_files_changed(self):
        with zipfile.ZipFile(build.BASE) as a, zipfile.ZipFile(build.OUTPUT) as b:
            self.assertEqual(set(a.namelist()),set(b.namelist()))
            self.assertEqual({n for n in a.namelist() if a.read(n)!=b.read(n)},{build.PREFIX+'addon.xml',build.PREFIX+'ross_catalogue_playback.py'})
if __name__=='__main__':unittest.main()
