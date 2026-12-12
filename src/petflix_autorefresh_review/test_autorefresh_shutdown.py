import importlib
import sys
from pathlib import Path
import types
from unittest import TestCase
from unittest.mock import Mock, patch
from urllib.error import URLError

with patch.dict(sys.modules, {name: types.ModuleType(name)
                              for name in ('xbmc', 'xbmcaddon', 'xbmcgui', 'xbmcvfs')}):
    scheduler = importlib.import_module('scheduler')


class ShutdownTests(TestCase):
    def test_abort_skips_even_idle_probe(self):
        with patch.object(scheduler, 'idle', side_effect=AssertionError('queried after abort')):
            scheduler.tick(lambda: True)

    def test_abort_before_transport(self):
        original = Mock()
        adapter = scheduler.AutomaticOpener(original, lambda: True)
        with self.assertRaisesRegex(ValueError, 'stopping'):
            adapter.open(object(), timeout=15)
        original.open.assert_not_called()

    def test_shortens_only_automatic_timeout_and_returns_original_response(self):
        request = object()
        original = Mock()
        adapter = scheduler.AutomaticOpener(original, lambda: False)
        self.assertIs(adapter.open(request, timeout=15), original.open.return_value)
        original.open.assert_called_once_with(request, timeout=2.0)
        adapter.open(request, timeout=1)
        original.open.assert_called_with(request, timeout=1)

    def test_typed_timeouts_are_distinguished_from_other_failures(self):
        for error, timed_out in ((TimeoutError(), True), (URLError(TimeoutError()), True),
                                 (URLError(OSError()), False)):
            original = Mock()
            original.open.side_effect = error
            adapter = scheduler.AutomaticOpener(original, lambda: False)
            with self.assertRaises(type(error)):
                adapter.open(object(), timeout=15)
            self.assertEqual(adapter.timed_out, timed_out)

    def test_abort_after_a_reserved_request_preserves_consent_and_no_rebuild(self):
        import sqlite3
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as work:
            root = Path(work).resolve()
            database = root / 'addon_data' / scheduler.DISC / 'catalogue.sqlite'
            database.parent.mkdir(parents=True)
            with sqlite3.connect(database) as db:
                scheduler.state(db)
                db.execute("UPDATE pf_auto SET enabled=1 WHERE id=1")

            stop = False
            def interrupted(*args, **kwargs):
                nonlocal stop
                stop = True
                raise TimeoutError('fixture')

            collector = Mock()
            collector.open_db.side_effect = lambda path: sqlite3.connect(path)
            collector.step.side_effect = interrupted
            quality = Mock()
            api_factory = Mock()
            context = (collector, Mock(), quality, api_factory, Mock(), ((None, root),), database)
            with patch.object(scheduler, 'idle', return_value=True), \
                 patch.object(scheduler, 'context', return_value=context), \
                 patch.object(scheduler, 'choose', return_value=('keyword', ())), \
                 patch.object(scheduler.xbmcvfs, 'translatePath', return_value=str(root), create=True):
                scheduler.tick(lambda: stop)
            quality.rebuild.assert_not_called()
            with sqlite3.connect(database) as db:
                enabled, _, used, _, status, _ = scheduler.state(db)
                self.assertEqual((enabled, used, status), (1, 1, 'Request reserved'))
