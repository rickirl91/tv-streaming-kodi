import sys,json,unittest,copy
from pathlib import Path
from unittest.mock import Mock,patch
sys.path.insert(0,str(Path(__file__).parent/'next'))
import ross_bridge
from controller import Controller
class Test(unittest.TestCase):
    def setUp(self):
        a=dict(key='tv:8',kind='tv',title='Example',date='2024-01-01',season=1,episode=1,episode_id=90,episode_title='First',episode_date='2024-01-01')
        self.row=dict(issued=100,current=a,next=dict(a,episode=2,episode_id=91,episode_title='Second'),art='/still.jpg')
        self.current=dict(show='Example',title='First',series_id='8',parent_verified=True,group='',season=1,episode=1)
    def result(self):return ross_bridge.resolve(json.dumps(self.row),self.current,101)
    def test_exact(self):
        result=self.result();self.assertEqual(result['url'],'plugin://plugin.video.tvstreaming.curated/?catalogueplay=tv%3A8&season=1&episode=2&id=91')
        self.assertTrue(result['ross']);self.assertEqual(result['art'],'https://image.tmdb.org/t/p/w780/still.jpg')
    def test_expired(self):
        self.row['issued']=80;self.assertIsNone(self.result())
    def test_wrong_parent(self):
        self.current['series_id']='9';self.assertIsNone(self.result())
    def test_episode_id_fallback(self):
        self.current.update(parent_verified=False,series_id='90');self.assertIsNotNone(self.result())
    def test_wrong_title(self):
        self.current['title']='Wrong';self.assertIsNone(self.result())
    def test_wrong_episode(self):
        self.current['episode']=2;self.assertIsNone(self.result())
    def test_wrong_successor(self):
        self.row['next']['episode']=3;self.assertIsNone(self.result())
    def test_injected_url(self):
        self.row['next']['url']='plugin://evil';self.assertIsNone(self.result())
    def test_injected_art(self):
        self.row['art']='https://evil.invalid';self.assertIsNone(self.result())
    def test_grouped(self):
        self.current['group']='group';self.assertIsNone(self.result())
    def test_unknown_episode_id(self):
        self.row['next']['episode_id']=0;self.assertIsNone(self.result())
    def test_controller_cancel(self):
        c=Controller();c.begin(self.result());c.cancel();self.assertIsNone(c.finish(True))
    def test_controller_threshold(self):
        c=Controller();c.begin(self.result());self.assertIsNone(c.tick(500,600,1));self.assertEqual(c.tick(541,600,1),'offer')
if __name__=='__main__':unittest.main()
