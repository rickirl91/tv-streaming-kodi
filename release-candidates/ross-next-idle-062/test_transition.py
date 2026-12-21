import sys,time,tempfile,unittest,ast
from pathlib import Path
from unittest.mock import Mock,patch
sys.path.insert(0,str(Path(__file__).parent/'next'))
sys.path.insert(0,str(Path(__file__).parent/'curated'))
import ross_idle as idle
import ross_player_prompt_report as prompt
class Idle(unittest.TestCase):
 def setUp(self):
  self.now=int(time.time())
  self.props={idle.READY:str(self.now),idle.IDLE_READY:str(self.now)}
  self.window=Mock();self.window.getProperty.side_effect=lambda k:self.props.get(k,'')
  self.monitor=Mock();self.monitor.abortRequested.return_value=False;self.monitor.waitForAbort.return_value=False
 def test_both_fresh(self):self.assertTrue(idle.ready(self.window,self.now))
 def test_no_idle(self):
  del self.props[idle.IDLE_READY];self.assertFalse(idle.ready(self.window,self.now))
 def test_stale(self):
  self.props[idle.READY]=str(self.now-4);self.assertFalse(idle.ready(self.window,self.now))
 def test_future(self):
  self.props[idle.IDLE_READY]=str(self.now+1);self.assertFalse(idle.ready(self.window,self.now))
 def test_pending_selection(self):
  self.props[idle.MAILBOX]='pending';self.assertFalse(idle.ready(self.window,self.now))
 def test_wait_ready(self):self.assertEqual(idle.wait(self.window,lambda:True,self.monitor),'READY')
 def test_guard_lost(self):self.assertEqual(idle.wait(self.window,lambda:False,self.monitor),'CANCELLED')
 def test_abort(self):
  self.monitor.abortRequested.return_value=True;self.assertEqual(idle.wait(self.window,lambda:True,self.monitor),'CANCELLED')
 def test_bounded_timeout(self):
  del self.props[idle.IDLE_READY]
  self.assertEqual(idle.wait(self.window,lambda:True,self.monitor,clock=lambda:0),'TIMEOUT')
  self.assertLessEqual(self.monitor.waitForAbort.call_count,49)
 def test_wait_until_clean(self):
  del self.props[idle.IDLE_READY]
  def tick(_):self.props[idle.IDLE_READY]=str(int(time.time()));return False
  self.monitor.waitForAbort.side_effect=tick
  self.assertEqual(idle.wait(self.window,lambda:True,self.monitor),'READY')
class Prompt(unittest.TestCase):
 def test_boolean_only(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'resources';p.mkdir();(p/'settings.xml').write_text('<settings><setting id="next_episode_popup" type="boolean" label="Next Episode popup"/><setting id="next_episode_token" type="text" label="Next Episode token"/><setting id="api_key" type="boolean" label="API key"/></settings>')
   a=Mock();a.getAddonInfo.side_effect=lambda k:d if k=='path' else '1.1.382';a.getSettingBool.return_value=True
   v=Mock();v.translatePath.side_effect=lambda s:s
   report=prompt.report(a,v);self.assertIn('next_episode_popup: ON',report);self.assertNotIn('token',report);self.assertNotIn('api_key',report);a.getSettingBool.assert_called_once_with('next_episode_popup')
 def test_autoplay_general_not_reported(self):self.assertFalse(prompt.relevant('auto_play_sources'))
if __name__=='__main__':unittest.main()
