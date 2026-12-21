import json,sys,tempfile,unittest,zipfile
from pathlib import Path
from unittest.mock import Mock,patch
import build
TMP=tempfile.TemporaryDirectory()
with zipfile.ZipFile(build.build()) as z:z.extractall(TMP.name)
sys.path.insert(0,str(Path(TMP.name)/build.PREFIX))
sys.path.insert(0,str(Path(__file__).parent/'next'))
import ross_series_identity as compat
import ross_supervised_media as sm
import ross_catalogue_playback as cp
import ross_bridge
I=dict(kind='tv',key='tv:8',title='Example show',episode_title='Example episode',season=1,episode=2,episode_id=99,date='2024-01-01',episode_date='2024-01-02')
ITEM=dict(title='Example episode',showtitle='Example show',season=1,episode=2,uniqueid={'tmdb':'8'})
class Identity(unittest.TestCase):
 def test_observed_shape(self):
  self.assertTrue(compat.compatible(ITEM,ITEM,I));self.assertFalse(sm.metadata_ok(ITEM,I))
 def test_actual_episode_id_original(self):
  correct=dict(ITEM,uniqueid={'tmdb':'99'})
  self.assertTrue(sm.metadata_ok(correct,I));self.assertFalse(compat.compatible(correct,correct,I))
 def test_wrong_series(self):
  wrong=dict(ITEM,uniqueid={'tmdb':'9'});self.assertFalse(compat.compatible(wrong,wrong,I))
 def test_wrong_episode(self):
  wrong=dict(ITEM,episode=3);self.assertFalse(compat.compatible(ITEM,wrong,I))
 def test_wrong_season(self):
  self.assertFalse(compat.compatible(dict(ITEM,season=2),ITEM,I))
 def test_wrong_episode_title(self):
  self.assertFalse(compat.compatible(dict(ITEM,title='Other'),ITEM,I))
 def test_wrong_series_title(self):
  self.assertFalse(compat.compatible(ITEM,dict(ITEM,showtitle='Other'),I))
 def test_conflicting_parent(self):
  wrong=dict(ITEM,uniqueid={'tmdb':'8','tvshow.tmdb':'9'});self.assertFalse(compat.compatible(ITEM,wrong,I))
 def test_missing_rpc_or_tag(self):
  for a,b in ((None,ITEM),(ITEM,None),({},ITEM)):
   self.assertFalse(compat.compatible(a,b,I))
 def test_movie_not_compatible(self):
  self.assertFalse(compat.compatible(ITEM,ITEM,dict(I,kind='movie')))
 def test_delegated_only(self):
  s=cp.DelegatedSession({'identity':I},None,lambda:True,lambda:0)
  s.compatibility=lambda ob,i:compat.compatible(ob,ITEM,i)
  allow,status=s.inspect(1,True,'https://example.invalid/a.mp4',False,lambda _:ITEM)
  self.assertTrue(allow);self.assertEqual(status,'OBSERVED_METADATA_ONLY');self.assertIn('SERIES_ID_REPORT_COMPATIBLE',s.diagnostics)
  strict=cp.MonitorSession({'identity':I},None,lambda:True,lambda:0)
  allow,status=strict.inspect(1,True,'https://example.invalid/a.mp4',False,lambda _:ITEM)
  self.assertEqual(status,'PLAYBACK_METADATA_MISMATCH')
class Bridge(unittest.TestCase):
 def setUp(self):
  self.row=dict(issued=100,current=I,next=dict(I,episode=3,episode_id=100,episode_title='Next'),art='/still.jpg',identity_format='series_id_compat')
  self.current=dict(show=I['title'],title=I['episode_title'],series_id='8',parent_verified=False,group='',season=1,episode=2)
 def resolve(self):return ross_bridge.resolve(json.dumps(self.row),self.current,101)
 def test_compat(self):self.assertIn('catalogueplay=tv%3A8',self.resolve()['url'])
 def test_marker_required(self):
  del self.row['identity_format'];self.assertIsNone(self.resolve())
 def test_wrong_marker(self):
  self.row['identity_format']='unknown';self.assertIsNone(self.resolve())
 def test_wrong_identity(self):
  self.current['series_id']='9';self.assertIsNone(self.resolve())
 def test_grouped(self):
  self.current['group']='1';self.assertIsNone(self.resolve())
 def test_wrong_title(self):
  self.current['title']='Wrong';self.assertIsNone(self.resolve())
 def test_parent_contradiction(self):
  self.current['parent_verified']=True;self.assertIsNone(self.resolve())
 def test_stale(self):
  self.row['issued']=80;self.assertIsNone(self.resolve())
 def test_legacy(self):
  del self.row['identity_format'];self.current['series_id']='99';self.assertIsNotNone(self.resolve())
 def test_wrong_successor(self):
  self.row['next']['episode']=4;self.assertIsNone(self.resolve())
if __name__=='__main__':unittest.main()
