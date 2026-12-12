import sys
from pathlib import Path
import types
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import petflix_shutdown_trace as trace


class ServiceTraceTests(unittest.TestCase):
    def test_return_is_logged_after_the_original_call(self):
        calls = []
        kodi = types.SimpleNamespace(log=lambda msg, level: calls.append(msg))
        source = 'if True:\r\n    existing()\r\n'
        rendered = trace.bracket(source, 'existing()', 'fixture')
        with patch.dict(sys.modules, {'xbmc': kodi}):
            exec(rendered, {'existing': lambda: calls.append('service')})
        self.assertEqual(calls, [
            trace.PREFIX + ' fixture begin', 'service', trace.PREFIX + ' fixture returned',
        ])
        self.assertEqual(rendered.count('\n'), rendered.count('\r\n'))

    def test_original_failure_is_preserved_and_not_reported_as_return(self):
        calls = []
        kodi = types.SimpleNamespace(log=lambda msg, level: calls.append(msg))
        def fail():
            raise RuntimeError('original failure')
        rendered = trace.bracket('existing()\n', 'existing()', 'fixture')
        with patch.dict(sys.modules, {'xbmc': kodi}), self.assertRaisesRegex(RuntimeError, 'original failure'):
            exec(rendered, {'existing': fail})
        self.assertEqual(calls, [trace.PREFIX + ' fixture begin'])

    def test_log_failure_does_not_skip_original_call(self):
        def log(*args):
            raise OSError('logger unavailable')
        ran = []
        rendered = trace.bracket('existing()\n', 'existing()', 'fixture')
        with patch.dict(sys.modules, {'xbmc': types.SimpleNamespace(log=log)}):
            exec(rendered, {'existing': lambda: ran.append(True)})
        self.assertEqual(ran, [True])

    def test_unqualified_ambiguous_anchor_is_refused(self):
        with self.assertRaises(ValueError):
            trace.bracket('existing()\nexisting()\n', 'existing()', 'fixture')

    def test_unreviewed_bytes_are_refused(self):
        with self.assertRaisesRegex(ValueError, 'Unexpected source fingerprint'):
            trace.patch(next(iter(trace.TARGETS)), b'unreviewed bytes')


if __name__ == '__main__':
    unittest.main()
