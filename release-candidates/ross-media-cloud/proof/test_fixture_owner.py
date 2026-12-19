import unittest
from fixture_owner import FixtureOwner,Sample
class Test(unittest.TestCase):
    def setUp(self):
        self.time=0;self.starts=0;self.gen=1;self.allowed=True;self.source='/fixture/test.mp4'
        self.playing=False;self.playlist=0;self.stops=0;self.launched=0;self.delay=False;self.ignore_stop=False
        self.owner=FixtureOwner(source=self.source,verified=lambda:True,generation=lambda:self.gen,allowed=lambda:self.allowed,sample=self.sample,dispatch=self.dispatch,stop=self.stop,clock=lambda:self.time)
    def sample(self):return Sample(self.playing,self.source,self.playing,self.starts,self.playlist)
    def dispatch(self,source):
        self.launched+=1
        if not self.delay:self.playing=True;self.source=source;self.starts+=1
    def stop(self):
        self.stops+=1
        if not self.ignore_stop:self.playing=False
    def step(self,dt=.25):self.time+=dt;return self.owner.tick()
    def start(self):
        self.assertTrue(self.owner.begin());self.step();self.assertTrue(self.owner.observed)
    def test_expiry_no_stop_callback(self):
        self.start();self.step(6);self.assertEqual(self.step(),'EXPIRED')
        self.assertTrue(self.owner.stop_confirmed);self.assertEqual(self.stops,1)
    def test_revocation(self):
        self.start();self.allowed=False;self.step();self.assertEqual(self.step(),'REVOKED');self.assertFalse(self.playing)
    def test_generation_change_and_unrelated_adult(self):
        self.start();self.gen=2;self.source='/other/adult.mp4';self.starts+=1
        self.step();self.assertEqual(self.step(),'UNRELATED_SOURCE');self.assertEqual(self.stops,0)
    def test_duplicate_avstarted(self):
        self.start();self.starts+=1;self.step();self.assertEqual(self.step(),'UNEXPECTED_PLAYBACK');self.assertFalse(self.playing)
    def test_playlist(self):
        self.start();self.playlist=2;self.step();self.assertEqual(self.step(),'UNEXPECTED_PLAYBACK')
    def test_revoked_before_delayed_start(self):
        self.delay=True;self.assertTrue(self.owner.begin());self.allowed=False;self.step()
        self.assertIsNone(self.step());self.playing=True;self.starts+=1
        self.step();self.assertFalse(self.playing);self.assertEqual(self.step(5),'REVOKED')
    def test_stop_not_confirmed(self):
        self.start();self.ignore_stop=True;self.allowed=False;self.step();self.assertEqual(self.step(7),'STOP_NOT_CONFIRMED')
        self.assertFalse(self.owner.stop_confirmed)
    def test_busy_or_unverified(self):
        self.playing=True;self.assertFalse(self.owner.begin());self.assertEqual(self.launched,0);self.assertEqual(self.stops,0)
if __name__=='__main__':unittest.main(verbosity=2)
