import tempfile,unittest,json
from pathlib import Path
from audit import *
class AuditTests(unittest.TestCase):
 def test_source_is_strict(self):
  self.assertEqual(cw_source(NATIVE),'native')
  self.assertEqual(cw_source(ADAPTER),'adapter')
  self.assertEqual(cw_source(NATIVE+'&token=private'),'unknown')
  self.assertEqual(cw_source(ADAPTER+'&action=restore'),'unknown')
  self.assertEqual(cw_source('https://example.invalid'),'unknown')
 def test_inventory(self):
  with tempfile.TemporaryDirectory() as t:
   p=Path(t)
   (p/HOME).write_text(json.dumps([{'label':'Continue Watching','path':ADAPTER},{'label':'Other','path':'secret'}]))
   (p/HUBS).write_text(json.dumps([{'label':'Reality TV'},{'label':'Home'}]))
   r=inventory(p)
   self.assertTrue(r['cw_first']);self.assertTrue(r['reality_tv']);self.assertEqual(r['cw_source'],'adapter')
   self.assertNotIn('secret',str(r))
 def test_summary_excludes_urls(self):
  r=feed_summary({'files':[{'title':'One','file':'secret','uniqueid':{'secret':'value'}}]})
  self.assertEqual(r,{'count':1,'first_titles':['One']})
if __name__=='__main__':unittest.main()
