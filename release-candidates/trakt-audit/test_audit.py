import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parent/'script.tvstreaming.traktaudit'))
import default as a
def setting(v):return (v,())
class Audit(unittest.TestCase):
 def test_redacted_comparison(self):
  addon=a.ADDONS[0]; snaps={p:{k:('absent',{}) for k in a.ADDONS} for p in a.PROFILES}
  snaps['Cricky'][addon]=('read',{'trakt_username':setting('parent-private'),'trakt_token':setting('super-secret'),'trakt_scrobble':setting('true'),'trakt_sync_mode':setting('personal-value')})
  snaps['Ross'][addon]=('read',{'trakt_username':setting('ross_p'),'trakt_token':setting('child-secret'),'trakt_scrobble':setting('false'),'trakt_sync_mode':setting('child-value')})
  fields={addon:{k:('string','') for k in snaps['Cricky'][addon][1]}}
  result=a.compare(snaps,fields)
  for secret in ('parent-private','super-secret','child-secret','personal-value','child-value'):self.assertNotIn(secret,result)
  self.assertIn('matches ross_p',result);self.assertIn('Ross: false (saved)',result);self.assertIn('differs from Cricky',result)
 def test_unknown(self):
  self.assertEqual(a.account({},a.ADDONS[0],'Ross'),('not found','not found'))
 def test_mismatch(self):
  self.assertEqual(a.account({'trakt_username':setting('other')},a.ADDONS[0],'Ross')[0],'different or unrecognised saved identity')
 def test_default(self):
  self.assertEqual(a.value({}, {'trakt_sync':('boolean','true')},'trakt_sync'),('true','default'))
if __name__=='__main__':unittest.main()

class Live(unittest.TestCase):
 def test_error_code_no_payload(self):
  import live,json
  status,rows=live.query(lambda q:json.dumps({'id':1,'error':{'code':-32602,'message':'secret'}}),lambda:None,live.PROPERTIES)
  self.assertEqual(status,'JSON-RPC error -32602');self.assertIsNone(rows)
 def test_empty_directory(self):
  import live,json
  status,rows=live.query(lambda q:json.dumps({'id':1,'result':{'limits':{'total':0}}}),lambda:None,None)
  self.assertEqual(rows,[])
 def test_summary_no_title(self):
  import live
  rows=[{'title':'private','file':'plugin://plugin.video.themoviedb.helper/?tmdb_id=1','uniqueid':{'tmdb':'1'},'resume':{'position':2}}]
  report=' '.join(live.summary(rows))
  self.assertNotIn('private',report);self.assertNotIn('plugin://',report);self.assertIn('Rows with positive resume points: 1',report)
 def test_provider_redaction(self):
  import live
  self.assertEqual(live.provider('Trakt'),'trakt')
  self.assertEqual(live.provider('secret'), 'configured (value withheld)')

class PlaybackProbe(unittest.TestCase):
 def test_missing(self):
  import playback_probe as p
  self.assertEqual(p.classify('',('tv','12','1','2')),'missing')
 def test_exact_episode(self):
  import playback_probe as p
  raw='{"tmdb_type":"episode","tmdb_id":"12","season":1,"episode":2}'
  self.assertEqual(p.classify(raw,('tv','12','1','2')),'matches exact Kodi identity')
  self.assertEqual(p.classify(raw,('tv','12','1','3')),'does not match exact Kodi identity')
 def test_incomplete(self):
  import playback_probe as p
  self.assertEqual(p.classify('{"tmdb_type":"episode","tmdb_id":"12","season":1}',None),'present but incomplete')
 def test_unverified_actual(self):
  import playback_probe as p
  self.assertEqual(p.classify('{"tmdb_type":"movie","tmdb_id":12}',None),'present; actual Kodi identity incomplete')
