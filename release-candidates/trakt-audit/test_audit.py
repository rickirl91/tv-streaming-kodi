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
