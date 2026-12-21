import ast,sys,unittest,json
from pathlib import Path
from unittest.mock import Mock,patch
sys.path.insert(0,str(Path(__file__).parent/'curated'))
import ross_identity_report as r
I=dict(kind='tv',key='tv:8',title='Example show',episode_title='Example episode',season=1,episode=2,episode_id=99,date='2024-01-01')
class Fields(unittest.TestCase):
    def test_exact(self):
        f=r.fields({'title':'Example episode','showtitle':'Example show','season':1,'episode':2,'uniqueid':{'tmdb':'99','tvshow.tmdb':'8'}},I)
        self.assertEqual([f[k] for k in ('title','showtitle','season','episode','tmdb','tvshow.tmdb')],['MATCH']*6)
    def test_swapped_title_and_ids(self):
        f=r.fields({'title':'Example show','showtitle':'Example episode','season':1,'episode':3,'uniqueid':{'tmdb':'8','tvshow.tmdb':'9'}},I)
        self.assertEqual([f[k] for k in ('title','showtitle','episode','tmdb','tvshow.tmdb')],['SERIES_TITLE','EPISODE_TITLE','DIFFERENT','SERIES_ID','DIFFERENT'])
    def test_missing(self):
        f=r.fields({},I);self.assertEqual(f['title'],'MISSING');self.assertEqual(f['tmdb'],'MISSING')
    def test_unavailable(self):self.assertEqual(set(r.fields(None,I).values()),{'UNAVAILABLE'})
    def test_wrong_type(self):
        self.assertEqual(r.fields({'episode':'2'},I)['episode'],'INVALID')
    def test_movie(self):
        i=dict(kind='movie',key='movie:7',title='Example',date='2024-01-01')
        f=r.fields({'title':'Example','year':2024,'uniqueid':{'tmdb':'7'}},i)
        self.assertEqual(f['title'],'MATCH');self.assertEqual(f['season'],'NOT_APPLICABLE')
    def test_no_values_or_stream(self):
        f=r.fields({'title':'https://example.invalid/secret-token','uniqueid':{'tmdb':'secret-token'},'file':'secret'},I)
        self.assertNotIn('secret',json.dumps(f))
    def test_invalid_report_held(self):
        w=Mock();w.getProperty.return_value='{"entry":"SECRET"}';self.assertEqual(r.report(w),'No valid observation available.')
    def test_entry(self):
        w=Mock();r.entry(w,-1);w.setProperty.assert_called_with(r.ENTRY,'RUNPLUGIN_ACTION')
        r.entry(w,5);w.setProperty.assert_called_with(r.ENTRY,'KODI_HANDLE_REQUEST')
    def test_observer_failure_nonfatal(self):
        rt=Mock();rt.clock.side_effect=RuntimeError('sensitive');r.record(rt,{},'PLAYBACK_METADATA_MISMATCH')
class DirectoryHandoff(unittest.TestCase):
    def test_order(self):
        p=Path(__file__).parent/'curated'/'directory.py'
        tree=ast.parse(p.read_text());func=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='main')
        branch=next(n for n in func.body if isinstance(n,ast.If) and '?catalogueplay=' in ast.unparse(n.test))
        src=ast.unparse(branch)
        self.assertLess(src.index('xbmcplugin.endOfDirectory(handle, succeeded=True'),src.index('playback.select'))
        self.assertIn('if handle >= 0:',src)
if __name__=='__main__':unittest.main()
