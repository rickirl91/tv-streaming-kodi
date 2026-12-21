import unittest,json
from types import SimpleNamespace
import ross_tracking_handoff as t

class Win:
 def __init__(self):self.p={}
 def getProperty(self,k):return self.p.get(k,'')
 def setProperty(self,k,v):self.p[k]=v
 def clearProperty(self,k):self.p.pop(k,None)
class Item:
 def __init__(self,**kw):self.kw=kw;self.props={}
 def setInfo(self,typ,info):self.info=info
 def getVideoInfoTag(self):return self
 def setUniqueIDs(self,ids,default):self.ids=ids;self.default=default
 def setProperty(self,k,v):self.props[k]=v
GUI=SimpleNamespace(ListItem=Item)
MOVIE={'kind':'movie','key':'movie:12','title':'Example','date':'2020-01-01'}
MF={'tmdb':12,'imdb':'tt1234567','title':'Example','year':2020}
TV={'kind':'tv','key':'tv:12','title':'Show','date':'2020-01-01','season':1,'episode':2,'episode_id':34,'episode_title':'Episode','episode_date':'2020-02-01'}
TF={'tmdb':12,'imdb':'tt1234567','title':'Episode','showname':'Show','season':1,'episode':2}
class Test(unittest.TestCase):
 def test_movie(self):
  item,p=t.prepare(MOVIE,MF,GUI,'test-path')
  self.assertEqual(item.ids,{'tmdb':'12','imdb':'tt1234567'})
  self.assertEqual(json.loads(p)['tmdb_type'],'movie')
 def test_episode(self):
  item,p=t.prepare(TV,TF,GUI,'test-path')
  self.assertEqual(item.ids,{'tmdb':'34','tvshow.tmdb':'12','tvshow.imdb':'tt1234567'})
  self.assertEqual(item.info['season'],1);self.assertEqual(item.info['episode'],2)
  self.assertEqual(json.loads(p),{'tmdb_type':'episode','tmdb_id':'12','imdb_id':'tt1234567','season':1,'episode':2})
 def test_reject_conflict(self):
  for f in (dict(TF,episode=3),dict(TF,tmdb=13),dict(TF,season=0),dict(TF,title='Other')):
   with self.assertRaises(ValueError):t.prepare(TV,f,GUI,'test-path')
 def test_cleanup(self):
  w=Win();l=t.Lease(w,'payload');l.arm(lambda:True)
  self.assertEqual(w.getProperty(t.PROPERTY),'payload');l.close()
  self.assertFalse(w.getProperty(t.PROPERTY));self.assertFalse(w.getProperty(t.OWNER))
 def test_preserve_other_writer(self):
  w=Win();l=t.Lease(w,'payload');l.arm(lambda:True);w.setProperty(t.PROPERTY,'other');l.close()
  self.assertEqual(w.getProperty(t.PROPERTY),'other')
 def test_guard_reject(self):
  w=Win();l=t.Lease(w,'payload')
  with self.assertRaises(ValueError):l.arm(lambda:False)
  self.assertFalse(w.getProperty(t.PROPERTY))
 def test_guard_changed_while_arming(self):
  w=Win();l=t.Lease(w,'payload');checks=iter([True,False])
  with self.assertRaises(ValueError):l.arm(lambda:next(checks))
  self.assertFalse(w.getProperty(t.PROPERTY));self.assertFalse(w.getProperty(t.OWNER))
 def test_no_takeover(self):
  w=Win();one=t.Lease(w,'one');two=t.Lease(w,'two');one.arm(lambda:True)
  with self.assertRaises(ValueError):two.arm(lambda:True)
  two.close();self.assertEqual(w.getProperty(t.PROPERTY),'one');one.close()
if __name__=='__main__':unittest.main()

class Dispatch(unittest.TestCase):
 def setUp(self):
  from unittest.mock import Mock,patch
  import sys
  self.win=Win();self.player=Mock();self.player.isPlaying.return_value=False
  self.rt=SimpleNamespace(window=self.win,player=self.player,rpc=lambda *a:{'addon':{'addonid':t.HELPER,'enabled':True,'version':t.VERSION}})
  self.session=SimpleNamespace(handoff=None)
  self.patch=patch.dict(sys.modules,{'xbmcgui':GUI});self.patch.start();self.addCleanup(self.patch.stop)
 def test_same_path_exact_metadata(self):
  self.assertTrue(t.launch(self.rt,self.session,TV,TF,'existing-route',lambda:True))
  path,li=self.player.play.call_args.args
  self.assertEqual(path,'existing-route');self.assertEqual(li.ids['tvshow.tmdb'],'12')
  self.assertEqual(json.loads(self.win.getProperty(t.PROPERTY))['episode'],2)
  self.session.handoff.close()
  self.assertFalse(self.win.getProperty(t.PROPERTY))
 def test_no_retry_after_dispatch_error(self):
  self.player.play.side_effect=RuntimeError()
  with self.assertRaises(RuntimeError):t.launch(self.rt,self.session,MOVIE,MF,'existing-route',lambda:True)
  self.assertEqual(self.player.play.call_count,1);self.session.handoff.close()
  self.assertFalse(self.win.getProperty(t.PROPERTY))
 def test_unsupported_version(self):
  self.rt.rpc=lambda *a:{'addon':{'addonid':t.HELPER,'enabled':True,'version':'different'}}
  self.assertFalse(t.launch(self.rt,self.session,TV,TF,'existing-route',lambda:True))
  self.player.play.assert_not_called();self.assertFalse(self.win.getProperty(t.PROPERTY))
 def test_guard_invalid(self):
  with self.assertRaises(ValueError):t.launch(self.rt,self.session,TV,TF,'existing-route',lambda:False)
  self.player.play.assert_not_called();self.assertFalse(self.win.getProperty(t.PROPERTY))
 def test_stale_native_property_replaced_then_released(self):
  self.win.setProperty(t.PROPERTY,'previous')
  self.assertTrue(t.launch(self.rt,self.session,TV,TF,'existing-route',lambda:True))
  self.assertNotEqual(self.win.getProperty(t.PROPERTY),'previous')
  self.session.handoff.close();self.assertFalse(self.win.getProperty(t.PROPERTY))
