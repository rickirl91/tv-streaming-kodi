import tempfile,unittest,sqlite3
from pathlib import Path
from recency_audit import read_cache,order,summarize
class Tests(unittest.TestCase):
 def test_read_only_and_order(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'ItemDetails.db'
   with sqlite3.connect(p) as db:
    db.execute('CREATE TABLE simplecache(item_type,tmdb_id,title,next_episode_id,last_watched_at,playback_progress,playback_paused_at,season_number,episode_number,dropped_hidden_at,progress_watched_hidden_at)')
    db.executemany('INSERT INTO simplecache VALUES(?,?,?,?,?,?,?,?,?,?,?)',[('show',1,'Series','tv.1.1.2','2026-12-01',None,None,None,None,None,None),('episode',1,'Episode',None,None,25,'2026-12-07',1,2,None,None),('movie',2,'Film',None,None,20,'2026-12-06',None,None,None,None),('show',3,'Hidden','tv.3.1.2','2026-12-06',None,None,None,None,'hidden',None),('episode',3,'Hidden',None,None,10,'2026-12-07',1,2,None,None)])
   original=p.read_bytes()
   data=read_cache(p);b,a,old,new=order(*data)
   self.assertEqual(old,[('movie',2),('episode',1)])
   self.assertEqual(new,[('episode',1),('movie',2)])
   self.assertEqual(a[('episode',1)]['next_episode_id'],'tv.1.1.2')
   self.assertEqual(p.read_bytes(),original)
   self.assertIn('Proposed rank: 1',summarize(*data,target='Series'))
   with self.assertRaises(ValueError):read_cache(Path(d)/'missing.db')
 def test_no_new_timestamp(self):
  x={'tmdb_id':1,'title':'Series','last_watched_at':'2026-12-07'}
  b,a,old,new=order([x],[{'tmdb_id':1,'playback_paused_at':'2026-12-01'}],[])
  self.assertEqual(b,a)
if __name__=='__main__':unittest.main()
