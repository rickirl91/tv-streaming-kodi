import ast,unittest,copy
from pathlib import Path
from recency_patch import preview,OLD
ROOT=Path(__file__).parent
SOURCE=(ROOT/'upstream-list-fixture.txt').read_text()
def methods(source):
    parsed=ast.parse(source)
    ns={}
    for name in ('ListCurrentlyWatchingProperties','ListCurrentlyWatchingMixedProperties'):
        cls=next(x for x in parsed.body if isinstance(x,ast.ClassDef) and x.name==name)
        method=next(x for x in cls.body if isinstance(x,ast.FunctionDef) and x.name=='get_sync_data')
        base='object' if not ns else 'ListCurrentlyWatchingProperties'
        skeleton=ast.parse('class '+name+'('+base+'): pass')
        skeleton.body[0].body=[method]
        exec(compile(ast.fix_missing_locations(skeleton),'<fixture>','exec'),ns)
    return ns['ListCurrentlyWatchingMixedProperties']
def execute(source,watched,paused,movies=(),available=True):
    obj=methods(source)()
    obj.provider_available=available
    obj.next_episode_items=copy.deepcopy(watched)
    obj.playback_items=sorted(copy.deepcopy(paused),key=lambda x:x['playback_paused_at'] or '',reverse=True)
    obj.movie_items=copy.deepcopy(movies)
    return obj.get_sync_data()
def episode(i,watched=None,paused=None,episode=1):
    return {'tmdb_id':i,'last_watched_at':watched,'playback_paused_at':paused,'next_episode_id':'tv.%d.1.%d'%(i,episode),'season_number':1,'episode_number':episode,'title':'Example'}
def movie(i,date):return {'tmdb_id':i,'item_type':'movie','last_activity_at':date}
class Tests(unittest.TestCase):
    def test_reproduces_and_corrects(self):
        w=[episode(1,'2026-12-01',episode=2)]
        p=[episode(1,paused='2026-12-07',episode=2)]
        m=[movie(2,'2026-12-06')]
        self.assertEqual(execute(SOURCE,w,p,m)[0]['tmdb_id'],2)
        out=execute(preview(SOURCE),w,p,m)
        self.assertEqual(out[0]['tmdb_id'],1)
        self.assertEqual(out[0]['next_episode_id'],w[0]['next_episode_id'])
        self.assertEqual(out[0]['last_activity_at'],'2026-12-07')
        self.assertEqual(len(out),2)
    def test_older_pause_cannot_displace_newer_watch(self):
        w=[episode(1,'2026-12-07',episode=3)]
        p=[episode(1,paused='2026-12-01',episode=2)]
        self.assertEqual(execute(preview(SOURCE),w,p),execute(SOURCE,w,p))
    def test_other_episode_preserves_native_target(self):
        w=[episode(1,'2026-12-01',episode=3)]
        p=[episode(1,paused='2026-12-07',episode=1)]
        out=execute(preview(SOURCE),w,p)
        self.assertEqual(out[0]['next_episode_id'],w[0]['next_episode_id'])
        self.assertEqual(out[0]['last_activity_at'],'2026-12-07')
    def test_pause_only_and_movie_collision(self):
        p=[episode(1,paused='2026-12-07')]
        m=[movie(1,'2026-12-06')]
        self.assertEqual(execute(preview(SOURCE),[],p,m),execute(SOURCE,[],p,m))
    def test_missing_and_multiple_pause(self):
        w=[episode(1,None)]
        p=[episode(1,paused=None),episode(1,paused='2026-12-07'),episode(1,paused='2026-12-03')]
        self.assertEqual(execute(preview(SOURCE),w,p)[0]['last_activity_at'],'2026-12-07')
    def test_no_provider_and_unknown_source(self):
        self.assertEqual(execute(preview(SOURCE),[],[],available=False),[])
        with self.assertRaises(ValueError):preview(SOURCE.replace(OLD,''))
        with self.assertRaises(ValueError):preview(preview(SOURCE))
if __name__=='__main__':unittest.main()
