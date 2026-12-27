import sys, unittest, tempfile, json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parent/'script.tvstreaming.configmanager'))
import alignment

class AlignmentTests(unittest.TestCase):
    def test_batch(self):
        self.assertEqual(alignment.batch_selection(0, 3), [0,1,2])
    def test_cancel(self):
        self.assertEqual(alignment.batch_selection(-1, 3), [])
        self.assertEqual(alignment.batch_selection(1, 3), [])
    def test_invalid_selection(self):
        for bad in ([2,2],[3],[-1],[True]):
            with self.assertRaises(ValueError): alignment.batch_selection(1,3,bad)
    def test_manual(self):
        self.assertEqual(alignment.batch_selection(1,3,[2,0]),[2,0])
    def test_route_counts(self):
        rows=[{'path':'plugin://plugin.video.themoviedb.helper/?private=example'},
              {'widget_path':'plugin://plugin.video.streamrow/?secret=example'},
              {'path':'plugin://plugin.video.tvstreaming.homepersonalisation/'},
              {'path':'plugin://plugin.video.streamrow/','widget_path':'plugin://plugin.video.themoviedb.helper/'}]
        self.assertEqual(alignment.widget_counts(rows),{'Direct TMDb Helper':1,'StreamRow wrapper':1,'Personalisation':1,'Mixed saved paths':1})
    def test_search(self):
        self.assertEqual(alignment.search_class({'label':'Search','path':'RunScript(script.tvstreaming.miamisearch)'}),'Known PETFLIX search launcher')
        self.assertEqual(alignment.search_class({'label':'Search','path':'unknown'}),'Unverified search action')
        self.assertIsNone(alignment.search_class({'label':'Other','path':'fake script.tvstreaming.miamisearch'}))
    def test_rows(self):
        self.assertEqual(alignment.rows(b'[{"disabled":true},{"label":"yes"}]'),[{'label':'yes'}])
        with self.assertRaises(ValueError): alignment.rows(b'{}')
    def test_inventory_privacy_and_scope(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); profiles={}
            for name in ('Cricky','Ricky','Christine','Guest','Ross'):
                p=root/name; profiles[name]=p; base=p/alignment.NODE; base.mkdir(parents=True)
                (base/'skinvariables-shortcut-homewidgets.json').write_text(json.dumps([{'label':'PRIVATE_TITLE','path':'plugin://plugin.video.streamrow/?token=PRIVATE_TOKEN'}]))
            seen=[]
            def read(p,limit):seen.append(p);return p.read_bytes()
            r=alignment.report(profiles,'Cricky',read,lambda root,p:p,lambda:None)
            self.assertNotIn('PRIVATE_TITLE',r);self.assertNotIn('PRIVATE_TOKEN',r)
            self.assertTrue(all('Guest' not in p.parts and 'Ross' not in p.parts for p in seen))
            self.assertEqual(len(seen),3)
            self.assertIn('StreamRow wrapper=1',r)
if __name__=='__main__': unittest.main()
