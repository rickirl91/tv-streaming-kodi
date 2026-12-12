"""Offline contract tests using the exact published Dynamic Catalogue 0.1.6 ZIP.
No Kodi session, real credential or external network access is needed.
"""
import contextlib
import hashlib
import importlib
import importlib.util
import io
import json
import os
from pathlib import Path
import socket
import sqlite3
import sys
import tempfile
import types
import unittest
from unittest.mock import Mock, patch
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit, parse_qs
import zipfile

with patch.dict(sys.modules, {n: types.ModuleType(n) for n in ('xbmc', 'xbmcaddon', 'xbmcgui', 'xbmcvfs')}):
    import scheduler

DISCOVERY_SHA = 'ccd1d6f75567e4380a090d454cba2dfd48030e3c42b5c36b694ce88b337fdf9f'
DAY = '2026-12-12'
NOW = 100000
KEY = 'luxury_shared'
TERM = 'luxury real estate'
FAKE_TOKEN = 'a' * 32  # Synthetic fixture, not a credential from an account.


class Response(io.BytesIO):
    def getcode(self):
        return 200


class StalledBody:
    """Real socket read inactivity, shortened in the test to avoid a 2s wait."""
    def __enter__(self):
        self.reader, self.writer = socket.socketpair()
        self.reader.settimeout(0.03)
        self.stream = self.reader.makefile('rb')
        self.writer.sendall(b'{')
        return self

    def getcode(self):
        return 200

    def read(self, n):
        return self.stream.read(n)

    def __exit__(self, *exc):
        self.stream.close()
        self.reader.close()
        self.writer.close()


class ContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        root = Path(cls.tmp.name)
        zip_path = Path(os.environ.get('PF_DISCOVERY_ZIP', Path(__file__).resolve().parents[2] / 'script.tvstreaming.discovery-0.1.6.zip'))
        raw = zip_path.read_bytes()
        if hashlib.sha256(raw).hexdigest() != DISCOVERY_SHA:
            raise AssertionError('Discovery ZIP fingerprint mismatch')
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            for name, digest in scheduler.HASHES.items():
                content = archive.read(scheduler.DISC + '/' + name)
                if hashlib.sha256(content).hexdigest() != digest:
                    raise AssertionError('Discovery source fingerprint mismatch')
                (root / name).write_bytes(content)
        names = ('xbmc', 'xbmcaddon', 'xbmcgui', 'xbmcvfs')
        stubs = {n: types.ModuleType(n) for n in names}
        with patch.dict(sys.modules, stubs), patch.object(sys, 'path', [str(root)] + sys.path):
            spec = importlib.util.spec_from_file_location('contract_discovery', root / 'default.py')
            cls.d = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(cls.d)
            cls.m = importlib.import_module('multi')
            cls.q = importlib.import_module('quality')
            cls.o = importlib.import_module('own_tmdb')
            for mod in (cls.m, cls.q, cls.o):
                if Path(mod.__file__).resolve().parent != root.resolve():
                    raise AssertionError('Unverified fixture import')

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.db = self.root / 'addon_data' / scheduler.DISC / 'catalogue.sqlite'
        self.db.parent.mkdir(parents=True)
        key = self.root.joinpath(*self.o.REL)
        key.parent.mkdir(parents=True)
        key.write_text(FAKE_TOKEN)
        with contextlib.closing(self.d.open_db(self.db)) as db:
            scheduler.state(db)
            self.d.jobs(db)
            self.m.setup(db)
            with db:
                db.execute('UPDATE pf_auto SET enabled=1')
                db.execute('UPDATE jobs SET kid=123 WHERE collection=? AND keyword=?', (KEY, TERM))
                db.execute('INSERT INTO titles VALUES (?,?,?,?,?,?,?,?,?)', (KEY, 'tv', '100', 'Luxury Real Estate', 2025, '/old.jpg', '', 'Luxury homes for sale', 10.0))
            self.q.rebuild(db)
        self.now = NOW
        self.stop = False
        self.profile = 'Cricky'
        self.current_root = self.root
        self.transport = Mock()
        self.guard = Mock()
        self.context = Mock(return_value=(self.d, self.m, self.q, self.o, self.guard, ((None, self.root),), self.db))
        self.stack = contextlib.ExitStack()
        self.addCleanup(self.stack.close)
        def patched(obj, name, **kwargs):
            return self.stack.enter_context(patch.object(obj, name, **kwargs))
        patched(scheduler, 'context', new=self.context)
        # Real idle predicate with Kodi label stubs; no actual device accessed.
        patched(scheduler.xbmc, 'getInfoLabel', create=True, side_effect=lambda _: self.profile)
        player = Mock(); player.isPlaying.return_value = False
        patched(scheduler.xbmc, 'Player', create=True, return_value=player)
        patched(scheduler.xbmc, 'getGlobalIdleTime', create=True, return_value=300)
        patched(scheduler.xbmc, 'getCondVisibility', create=True, side_effect=lambda label: label == 'Window.IsActive(Home)')
        patched(scheduler.xbmcgui, 'getCurrentWindowId', create=True, return_value=10000)
        patched(scheduler.xbmcgui, 'getCurrentWindowDialogId', create=True, return_value=9999)
        patched(scheduler.xbmcvfs, 'translatePath', create=True, side_effect=lambda path: str(self.root if path == 'special://masterprofile/' else self.current_root))
        patched(scheduler, 'today', return_value=DAY)
        patched(scheduler.time, 'time', side_effect=lambda: self.now)
        patched(self.o, 'build_opener', return_value=self.transport)

    def read(self, sql, args=()):
        with contextlib.closing(sqlite3.connect(self.db)) as db:
            return db.execute(sql, args).fetchall()

    def state(self):
        return self.read('SELECT enabled,day,used,last,status,sweep FROM pf_auto')[0]

    def snapshot(self):
        return (self.read('SELECT * FROM titles ORDER BY collection,tid'),
                self.read('SELECT * FROM quality_members_v3 ORDER BY collection,tid'),
                self.read('SELECT * FROM jobs ORDER BY collection,keyword'),
                self.read('SELECT * FROM multi_jobs ORDER BY collection,method,source'))

    def tick(self):
        scheduler.tick(lambda: self.stop)

    def response(self, request, *, timeout):
        u = urlsplit(request.full_url)
        self.assertEqual((u.scheme, u.netloc, request.get_method(), timeout), ('https', 'api.themoviedb.org', 'GET', 2.0))
        query = parse_qs(u.query)
        self.assertEqual(query['api_key'], [FAKE_TOKEN])
        if u.path.startswith('/3/tv/'):
            payload = {'id': int(u.path.split('/')[3]), 'networks': [], 'keywords': {'results': []}}
        elif u.path == '/3/search/keyword':
            payload = {'page': 1, 'total_pages': 1, 'results': [{'id': 42, 'name': query['query'][0]}]}
        elif u.path == '/3/discover/tv':
            self.assertEqual(query['include_adult'], ['false'])
            payload = {'page': 1, 'total_pages': 1, 'results': [
                {'id': 101, 'name': 'Luxury Homes for Sale', 'adult': False, 'genre_ids': [10764], 'first_air_date': '2025-01-01', 'poster_path': '/new.jpg', 'overview': 'Selling luxury homes and real estate', 'popularity': 5},
                {'id': 102, 'name': 'Rejected', 'adult': True, 'genre_ids': [10764], 'first_air_date': '2025-01-01', 'poster_path': '/reject.jpg'}]}
        else:
            raise AssertionError('Unexpected endpoint')
        return Response(json.dumps(payload).encode())

    def test_slow_body_and_next_eligible_retry_real_discovery(self):
        before = self.snapshot()
        self.transport.open.return_value = StalledBody()
        self.tick()
        self.assertEqual(self.transport.open.call_args.kwargs['timeout'], 2.0)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.state()[:4], (1, DAY, 1, NOW))
        self.assertIn('timed out', self.state()[4])
        self.now = NOW + 89
        self.tick()
        self.assertEqual(self.transport.open.call_count, 1)
        self.now = NOW + 90
        self.transport.open.side_effect = self.response
        self.tick()
        self.assertEqual(self.transport.open.call_count, 2)
        self.assertEqual(self.state()[:4], (1, DAY, 2, NOW + 90))
        self.assertEqual(self.state()[4], 'One page saved; snapshot refreshed')
        # The real scheduler rotates methods after a reserved call. The timed-out
        # multi cursor remains pending; next eligible tick needn't retry that job.
        self.assertEqual(self.snapshot()[3], before[3])

    def test_successful_page_retains_old_title_and_filters_adult(self):
        self.transport.open.side_effect = self.response
        with patch.object(scheduler, 'choose', return_value=('keyword', (KEY, TERM, 123, 1))):
            self.tick()
        self.assertEqual(self.read('SELECT tid FROM titles ORDER BY tid'), [('100',), ('101',)])
        self.assertEqual(self.read('SELECT page,done FROM jobs WHERE collection=? AND keyword=?', (KEY, TERM)), [(2, 1)])
        self.assertEqual(self.state()[4], 'One page saved; snapshot refreshed')

    def test_abort_after_response_keeps_cursor_and_snapshot(self):
        before = self.snapshot()
        def finish(request, *, timeout):
            response = self.response(request, timeout=timeout)
            self.stop = True
            return response
        self.transport.open.side_effect = finish
        self.tick()
        self.assertEqual(self.state()[:5], (1, DAY, 1, NOW, 'Request reserved'))
        self.assertEqual(self.snapshot(), before)

    def test_disabled_consent_never_loads_collector(self):
        with contextlib.closing(sqlite3.connect(self.db)) as db, db:
            db.execute('UPDATE pf_auto SET enabled=0')
        self.tick()
        self.context.assert_not_called()
        self.transport.open.assert_not_called()

    def test_other_profiles_and_wrong_master_path_never_load_collector(self):
        for profile in ('Ricky', 'Christine', 'Guest', 'Ross', 'Ria'):
            self.profile = profile
            self.tick()
        self.profile = 'Cricky'
        self.current_root = self.root / 'different-profile'
        self.tick()
        self.context.assert_not_called()
        self.transport.open.assert_not_called()

    def test_disabled_between_reservation_and_transport_rejected(self):
        before = self.snapshot()
        original = scheduler.reserve
        def reserve_and_disable(db, day, now):
            reserved = original(db, day, now)
            with db:
                db.execute('UPDATE pf_auto SET enabled=0,status="Disabled"')
            return reserved
        with patch.object(scheduler, 'reserve', side_effect=reserve_and_disable):
            self.tick()
        self.transport.open.assert_not_called()
        self.assertEqual(self.state()[0], 0)
        self.assertEqual(self.snapshot(), before)

    def test_http_authorization_rate_limit_and_server_error_still_pause(self):
        for code in (401, 403, 429, 503):
            with self.subTest(code=code):
                with contextlib.closing(sqlite3.connect(self.db)) as db, db:
                    db.execute('UPDATE pf_auto SET enabled=1,day="",used=0,last=0')
                before = self.snapshot()
                self.transport.open.side_effect = HTTPError('https://api.themoviedb.org/', code, 'fixture', {}, io.BytesIO())
                self.tick()
                self.assertEqual(self.state()[0], 0)
                self.assertIn('Paused after request failure', self.state()[4])
                self.assertEqual(self.snapshot(), before)

    def test_wrapped_open_timeout_and_daily_quota(self):
        with contextlib.closing(sqlite3.connect(self.db)) as db, db:
            db.execute('UPDATE pf_auto SET day=?,used=23,last=0', (DAY,))
        self.transport.open.side_effect = URLError(TimeoutError())
        self.tick()
        self.assertEqual(self.state()[:4], (1, DAY, 24, NOW))
        self.now += 90
        self.tick()
        self.assertEqual(self.transport.open.call_count, 1)
        self.assertEqual(self.state()[2], 24)

    def test_nonautomatic_client_retains_original_timeout_and_endpoint_policy(self):
        api = self.o.Client(FAKE_TOKEN, lambda: None, 1)
        api.opener.open.return_value = Response(b'{}')
        with self.assertRaises(ValueError):
            api.get_response_json('account', '1')
        api.opener.open.assert_not_called()
        api.get_response_json('search', 'keyword', query='real estate', page=1)
        self.assertEqual(api.opener.open.call_args.kwargs['timeout'], 15)
        with self.assertRaises(ValueError):
            api.get_response_json('search', 'keyword', query='real estate', page=1)
        self.assertEqual(api.opener.open.call_count, 1)

    def test_enable_requires_explicit_consent(self):
        with contextlib.closing(sqlite3.connect(self.db)) as db, db:
            db.execute('UPDATE pf_auto SET enabled=0')
        dialog = Mock(); dialog.yesno.return_value = False
        with patch.object(scheduler.xbmcgui, 'Dialog', create=True, return_value=dialog):
            scheduler.toggle(True)
        self.assertEqual(self.state()[0], 0)
        self.transport.open.assert_not_called()


if __name__ == '__main__':
    unittest.main()
