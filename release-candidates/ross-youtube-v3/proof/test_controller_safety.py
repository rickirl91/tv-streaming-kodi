"""Offline regression fixtures for inactive controller lifecycle; no Kodi or net."""
import sys
import unittest
from pathlib import Path
from threading import Event

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'overlay'))
from youtube_service_controller import Controller
from youtube_selection import READY, PROPERTY
from youtube_service_prepare import Preparation
from youtube_session import Session

CHANNEL = 'UC' + 'x'*22
VIDEO = 'v'*11
SOURCE = 'fixture-source'


class Window:
    def __init__(self):
        self.properties = {}

    def setProperty(self, key, value):
        self.properties[key] = value

    def getProperty(self, key):
        return self.properties.get(key, '')

    def clearProperty(self, key):
        self.properties.pop(key, None)


class Playlist:
    def size(self):
        return 0


class Kodi:
    PLAYLIST_VIDEO = 1
    PLAYLIST_MUSIC = 2

    def PlayList(self, playlist):
        return Playlist()


class Player:
    def __init__(self):
        self.playing = False
        self.source = None
        self.starts = 0
        self.stops = 0
        self.plays = 0

    def isPlaying(self):
        return self.playing

    def isPlayingVideo(self):
        return self.playing

    def getPlayingFile(self):
        return self.source

    def consume_starts(self):
        result, self.starts = self.starts, 0
        return result

    def play(self, source):
        self.plays += 1
        self.source = source
        self.playing = True

    def stop(self):
        self.playing = False
        self.stops += 1


def grant(action, params, nonce):
    return {'probeOnly': False, 'authorized': True,
            'channelId': params['channel'], 'videoId': params['video'],
            'nonce': nonce, 'policyVersion': 7, 'issuedAt': 1000, 'expiresAt': 16000}


grant.schema_version = 3


class ControllerTests(unittest.TestCase):
    def setUp(self):
        self.now = 100.
        self.profile = 'ross'
        self.available = True
        self.window, self.player = Window(), Player()
        self.c = Controller(self.window, self.player, Kodi(), lambda: self.profile,
                            grant, lambda c, v: SOURCE, lambda: self.now,
                            ready=lambda: self.available)

    def arm_fixture(self):
        self.c.preparation.poll = lambda: {
            'channel': CHANNEL, 'video': VIDEO, 'source': SOURCE,
            'version': 7, 'deadline': 115.}
        self.assertTrue(self.c.tick())
        self.c.preparation.poll = lambda: None
        self.assertEqual(self.player.plays, 1)

    def test_explicit_readiness_required(self):
        self.c.ready = None
        self.window.setProperty(PROPERTY, 'pending')
        self.assertFalse(self.c.tick())
        self.assertEqual(self.window.getProperty(READY), '')
        self.assertEqual(self.window.getProperty(PROPERTY), '')
        self.c.ready = lambda: True
        self.assertFalse(self.c.tick())
        self.assertEqual(self.window.getProperty(READY), '100.0')
        self.available = False
        self.c.ready = lambda: self.available
        self.assertFalse(self.c.tick())
        self.assertEqual(self.window.getProperty(READY), '')

    def test_count_contract_required(self):
        self.player.consume_starts = None
        self.assertFalse(self.c.tick())
        self.assertEqual(self.window.getProperty(READY), '')

    def test_two_av_starts_in_same_tick_denied(self):
        self.arm_fixture()
        self.player.starts = 2
        self.assertFalse(self.c.tick())
        self.assertEqual(self.player.stops, 1)
        self.assertIsNone(self.c.session.ticket)

    def test_second_start_in_later_tick_denied(self):
        self.arm_fixture()
        self.player.starts = 1
        self.assertTrue(self.c.tick())
        self.player.starts = 1
        self.assertFalse(self.c.tick())
        self.assertEqual(self.player.stops, 1)

    def test_unknown_source_denied_during_grace(self):
        self.arm_fixture()
        self.player.source = 'unrelated'
        self.assertFalse(self.c.tick())
        self.assertEqual(self.player.stops, 1)

    def test_grace_does_not_skip_expiry(self):
        self.arm_fixture()
        self.player.playing = False
        self.now = 109.
        self.assertTrue(self.c.tick())
        self.now = 110.
        self.assertFalse(self.c.tick())
        self.assertIsNone(self.c.session.ticket)

    def test_unrelated_adult_playback_not_stopped_on_handover(self):
        self.arm_fixture()
        self.profile = 'cricky'
        self.player.source = 'adult'
        self.window.setProperty(PROPERTY, 'stale')
        self.assertFalse(self.c.tick())
        self.assertEqual(self.player.stops, 0)
        self.assertEqual(self.player.source, 'adult')
        self.assertEqual(self.window.getProperty(PROPERTY), '')
        self.assertEqual(self.window.getProperty(READY), '')
        self.assertIsNone(self.c.session.ticket)

    def test_readiness_loss_revokes_armed_session(self):
        self.arm_fixture()
        self.available = False
        self.assertFalse(self.c.tick())
        self.assertEqual(self.player.stops, 1)
        self.assertEqual(self.window.getProperty(READY), '')

    def test_dispatch_rechecks_source_in_same_tick(self):
        def wrong(source):
            self.player.plays += 1
            self.player.source = 'wrong'
            self.player.playing = True
        self.player.play = wrong
        self.c.preparation.poll = lambda: {
            'channel': CHANNEL, 'video': VIDEO, 'source': SOURCE,
            'version': 7, 'deadline': 115.}
        self.assertFalse(self.c.tick())
        self.assertEqual(self.player.stops, 1)
        self.assertIsNone(self.c.session.ticket)


class CancellationTests(unittest.TestCase):
    def test_ross_adult_ross_roundtrip_does_not_reauthorize_cancelled_worker(self):
        profile = ['ross']
        entered, release = Event(), Event()
        requests = []
        p = Preparation(lambda: profile[0], lambda: 100.)

        def req(*args, **kwargs):
            requests.append(1)
            return grant(*args, **kwargs)
        req.schema_version = 3

        def resolver(channel, video):
            entered.set()
            release.wait(2)
            return SOURCE

        self.assertTrue(p.start(CHANNEL, VIDEO, req, resolver))
        try:
            self.assertTrue(entered.wait(1))
            profile[0] = 'cricky'
            p.cancel()
            profile[0] = 'ross'
            self.assertFalse(p.start(CHANNEL, VIDEO, req, resolver))
        finally:
            release.set()
            p.worker.join(2)
        self.assertIsNone(p.poll())
        self.assertEqual(requests, [1])

    def test_stalled_renewal_cannot_accumulate_across_sessions(self):
        now = [100.]
        entered, release = Event(), Event()
        requests, stops = [], []
        s = Session(lambda: 'ross', lambda: stops.append(1), lambda: now[0])

        def req(*args, **kwargs):
            requests.append(1)
            entered.set()
            release.wait(2)
            return grant(*args, **kwargs)
        ticket = {'channel': CHANNEL, 'video': VIDEO, 'source': SOURCE,
                  'version': 7, 'deadline': 115.}
        self.assertTrue(s.arm(ticket))
        now[0] = 110.
        self.assertTrue(s.renew(req))
        try:
            self.assertTrue(entered.wait(1))
            s.close()
            self.assertTrue(s.arm(dict(ticket, deadline=125.)))
            self.assertFalse(s.renew(req))
            self.assertIsNone(s.ticket)
            self.assertEqual(requests, [1])
        finally:
            release.set()
            s.worker.join(2)


if __name__ == '__main__':
    unittest.main(verbosity=2)
