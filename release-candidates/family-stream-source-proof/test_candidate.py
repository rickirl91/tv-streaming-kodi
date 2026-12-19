import sys,json,unittest,ast
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parent/'script.tvstreaming.streamsource'))
from observation import Observer,Sample,source_kind,identity_fields,valid_id
def idle(starts=0):return Sample(False,False,'',starts,0)
def play(source='https://cdn.real-debrid.com/private/credential?tmdb_id=123&token=secret',starts=1,playlist=1):
    return Sample(True,True,source,starts,playlist,'episode',True,False,True,True)
class Test(unittest.TestCase):
    def test_source_categories_and_spoofing(self):
        for url,category in [('https://cdn.real-debrid.com/x','Real-Debrid CDN/host (HTTPS)'),('https://real-debrid.com.example.org/x','Opaque HTTP (HTTPS)'),('https://user:password@private.example/x','Opaque HTTP (HTTPS)'),('http://127.0.0.1:5532/x','Loopback HTTP (HTTP)'),('http://[::1]:1000/x','Loopback HTTP (HTTP)'),('https://192.168.3.1/x','Private network HTTP (HTTPS)'),('https://x.torbox.app/x','TorBox CDN/host (HTTPS)'),('plugin://plugin.video.tmdbmovies/something','TMDb Movies plugin route'),('smb://user:secret@nas/film.mkv','Network file'),('C:/path/video.mkv','Local file')]:
            self.assertEqual(source_kind(url),category)
    def test_fields_are_names_only(self):
        self.assertEqual(identity_fields('https://x/opaque?tmdb=42&episode_id=999&token=secret&tmdb=3'),2)
        self.assertEqual(identity_fields('https://x/a?'+'&'.join('x=1' for _ in range(101))),0)
    def test_id_booleans_only(self):
        self.assertTrue(valid_id('tt1234567','imdb'));self.assertFalse(valid_id('secret','tmdb'))
        self.assertTrue(valid_id('123','tmdb'));self.assertFalse(valid_id('0','tmdb'))
    def test_one_stable_source(self):
        o=Observer(0,idle());o.tick(1,play());o.tick(9,play())
        self.assertEqual(o.result,'STABLE_SOURCE_OBSERVED')
        r=o.report();self.assertEqual(r['AVStarted events'],1);self.assertEqual(r['Source family'],'Real-Debrid CDN/host (HTTPS)')
        self.assertFalse(r['Provider identity verified']);self.assertFalse(r['Child authorization granted'])
        self.assertTrue(r['Native TMDb ID present']);self.assertTrue(r['Native season/episode numbers present'])
        self.assertNotIn('secret',json.dumps(r));self.assertNotIn('private/credential',json.dumps(r));self.assertIsNone(o.first_source)
    def test_no_start_callback_not_pass(self):
        o=Observer(0,idle());o.tick(1,play(starts=0));o.tick(9,play(starts=0));self.assertEqual(o.result,'STABLE_SOURCE_NO_AVSTART_CALLBACK')
    def test_profile_change_ends(self):
        o=Observer(0,idle());o.tick(1,play());o.tick(2,play(),False);self.assertEqual(o.result,'PROFILE_CHANGED');self.assertIsNone(o.first_source)
    def test_multiple_avstarts_and_playlist(self):
        for changed,reason in [(play(starts=2),'MULTIPLE_OR_INVALID_AVSTARTS'),(play(playlist=2),'MULTIPLE_PLAYLIST_ITEMS')]:
            o=Observer(0,idle());o.tick(1,play());o.tick(2,changed);self.assertEqual(o.result,reason)
    def test_source_changed_and_early_end(self):
        for changed,reason in [(play('https://other.example/x'),'SOURCE_CHANGED'),(idle(1),'ENDED_BEFORE_OBSERVATION')]:
            o=Observer(0,idle());o.tick(1,play());o.tick(2,changed);self.assertEqual(o.result,reason)
    def test_idle_only_and_timeout(self):
        self.assertEqual(Observer(0,play()).result,'NOT_IDLE')
        o=Observer(0,idle());o.tick(90,idle());self.assertEqual(o.result,'NO_VIDEO_OBSERVED')
    def test_never_dispatch_or_stop_or_read_settings(self):
        code=(Path(__file__).parent/'script.tvstreaming.streamsource/default.py').read_text()
        ast.parse(code)
        for forbidden in ('setResolvedUrl','Player().play','PlayMedia(','getSetting(','setSetting(','urlopen(','requests.get(','Player().stop'):
            self.assertNotIn(forbidden,code)
if __name__=='__main__':unittest.main(verbosity=2)
