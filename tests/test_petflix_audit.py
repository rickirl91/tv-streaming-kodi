import importlib.util
import io
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import petflix_audit
from petflix_audit import inventory, sample, session_logs, summarize_log
from petflix_checkpoint import inspect_archive
from petflix_kodi_lan import Client, lan_endpoint


class Fixture:
    endpoint = 'http://192.168.0.32:8081/jsonrpc'

    def __init__(self):
        self.downloads = []
        self.prepared = '/vfs/special%3A//logpath/kodi.log'

    def call(self, method, params):
        if method == 'Files.PrepareDownload':
            if params['path'].endswith('old.log'):
                return {'error': {'code': -32602, 'message': 'never export this'}}
            return {'result': {'protocol': 'http', 'details': {'path': self.prepared}}}
        if method == 'Addons.GetAddons':
            record = {'addonid': 'plugin.video.themoviedb.helper', 'version': '6.22.8+test',
                      'enabled': True, 'dependencies': [{'addonid': 'script.module.example',
                      'version': '1.0', 'optional': False, 'path': 'never export this'}]}
            return {'result': {'addons': [record]}}
        return {'result': {
            'Profiles.GetCurrentProfile': {'label': 'Guest', 'lockcode': 'never export this'},
            'GUI.GetProperties': {'currentwindow': {'id': 10000, 'label': 'never export this'},
                                  'skin': {'id': 'skin.arctic.fuse.3'}},
            'XBMC.GetInfoLabels': {'System.Memory(free)': '500 MB', 'System.CPUUsage': 'never export this'},
            'XBMC.GetInfoBooleans': {'Container(500).IsUpdating': True},
            'Player.GetActivePlayers': [{'type': 'video', 'file': 'never export this'}],
        }[method]}

    def request(self, url):
        self.downloads.append(url)
        return b'2026-12-12 21:00:00.001 T:14 (component: Python)   error <general>: test'



class WatchReportTests(unittest.TestCase):
    def test_watch_preserves_failed_request_and_interrupt_in_named_report(self):
        class FakeClient:
            authorization = 'redacted fixture'

            def call(self, method, params=None):
                return {'result': 'pong' if method == 'JSONRPC.Ping' else {}}

        with tempfile.TemporaryDirectory() as output:
            argv = ['petflix_audit.py', 'watch', '--mac-dialog', '--output', output]
            with patch.object(sys, 'argv', argv), \
                 patch.object(petflix_audit, 'Client', return_value=FakeClient()), \
                 patch.object(petflix_audit, 'password_prompt', return_value='never export'), \
                 patch.object(petflix_audit, 'sample', side_effect=[{}, TimeoutError('do not export'), KeyboardInterrupt]), \
                 patch.object(petflix_audit, 'session_logs', return_value={}) as logs, \
                 patch.object(petflix_audit.time, 'sleep'), \
                 patch('sys.stdout', new_callable=io.StringIO) as stdout:
                self.assertEqual(petflix_audit.main(), 0)
            report = next(Path(output).glob('petflix-*.jsonl'))
            self.assertIn(str(report.resolve()), stdout.getvalue())
            raw = report.read_text()
            self.assertNotIn('never export', raw)
            self.assertNotIn('do not export', raw)
            events = {item['event']: item['data'] for item in map(json.loads, raw.splitlines())}
            self.assertEqual(events['run_started']['source'], 'live_lan')
            self.assertEqual(events['connection_failure']['error_type'], 'TimeoutError')
            self.assertIn('request_started_elapsed_s', events['connection_failure'])
            self.assertTrue(events['connection_lost'])
            self.assertEqual(events['watch_ended'], {'reason': 'operator_interrupted', 'last_sample_reachable': False})
            self.assertTrue(events['finished'])
            logs.assert_called_once()

class PETFLIXTests(unittest.TestCase):
    def test_inventory_keeps_only_documented_fields(self):
        result = inventory(Fixture())
        item = result['addons']['plugin.video.themoviedb.helper']
        self.assertTrue(item['service'] and item['enabled'])
        self.assertEqual(item['version'], '6.22.8+test')
        self.assertEqual(item['dependencies'][0]['addonid'], 'script.module.example')
        self.assertNotIn('never export this', json.dumps(result))

    def test_sample_does_not_export_path_lock_or_title(self):
        result = sample(Fixture(), [500])
        self.assertEqual(result['profile'], 'guest')
        self.assertEqual(result['window'], 10000)
        self.assertEqual(result['metrics']['System.Memory(free)'], '500 MB')
        self.assertEqual(result['observed_widgets'], {'Container(500).IsUpdating': True})
        self.assertNotIn('never export this', json.dumps(result))

    def test_log_category_and_thread_redaction(self):
        raw = b'\n'.join((
            b'2026-12-12 21:00:00.100 T:178885 debug <general>: CPythonInvoker timeout plugin.video.themoviedb.helper https://private.test/?token=do-not-export',
            b'2026-12-12 21:00:05.001 T:178885 ERROR: database is locked user=private',
            b'2026-12-12 21:00:07.000 T:414 NOTICE: stopping service',
            b'unstructured text with secret and CPythonInvoker timeout',
        ))
        summary = summarize_log(raw, {'plugin.video.themoviedb.helper'})
        self.assertEqual(summary['counts'], {'invoker_timeout': 1, 'database_lock': 1, 'service_stop': 1})
        self.assertEqual([x['logger_thread'] for x in summary['events']], [1, 1, 2])
        for private in ('178885', 'do-not-export', 'private', 'secret'):
            self.assertNotIn(private, json.dumps(summary))

    def test_current_kodi_timeout_separates_worker_invoker_and_logger(self):
        raw = b"\n".join((
            b"2026-12-12 21:00:00.001 T:14 debug <general>: CPythonInvoker(797, plugin.video.themoviedb.helper/service.py): trigger Monitor abort request",
            b"2026-12-12 21:00:00.005 T:51 info <general>: CPythonInvoker(797, plugin.video.themoviedb.helper/service.py): waiting on thread 150",
            b"2026-12-12 21:00:05.001 T:14 error <general>: CPythonInvoker(797, plugin.video.themoviedb.helper/service.py): script didn't stop in 5 seconds - let's kill it",
        ))
        result = summarize_log(raw, {'plugin.video.themoviedb.helper'})
        self.assertEqual(result['counts'], {'invoker_abort_requested': 1,
                                           'invoker_waiting_for_worker': 1, 'invoker_timeout': 1})
        self.assertEqual([x['invoker'] for x in result['events']], [1, 1, 1])
        self.assertEqual([x['logger_thread'] for x in result['events']], [1, 2, 1])
        self.assertEqual(result['events'][-1]['deadline_seconds'], 5)
        self.assertEqual(result['events'][-1]['addon'], 'plugin.video.themoviedb.helper')
        self.assertEqual(result['events'][-1]['entry'], 'service.py')
        self.assertNotIn('deadline_seconds', result['events'][1])
        self.assertNotIn('797', json.dumps(result))
        self.assertNotIn('150', json.dumps(result))

    def test_invoker_entry_strips_absolute_prefixes_and_refuses_untrusted_paths(self):
        raw = b"\n".join((
            br"2026-12-12 21:08:35 T:1 ERROR: CPythonInvoker(3, Q:\private\addons\service.example.other\lib\main.py): script didn't stop in 5 seconds",
            br"2026-12-12 21:08:40 T:1 ERROR: CPythonInvoker(4, Q:\private\outside\service.example.other\..\hidden.py): script didn't stop in 5 seconds",
        ))
        events = summarize_log(raw, {'service.example.other'})['events']
        self.assertEqual([x['invoker'] for x in events], [1, 2])
        self.assertEqual(events[0]['entry'], 'lib/main.py')
        self.assertNotIn('entry', events[1])
        self.assertNotIn('private', json.dumps(events))
        self.assertNotIn('hidden.py', json.dumps(events))

    def test_only_exact_kodi_session_paths(self):
        client = Fixture()
        log = session_logs(client, set())
        self.assertIn('parsed_headers', log['kodi.log'])
        self.assertEqual(log['kodi.old.log'], {'rpc_error': -32602})
        self.assertEqual(len(client.downloads), 1)
        client.prepared = '/vfs/special%3A//logpath/kodi.log?unsafe'
        self.assertIn('status', session_logs(client, set())['kodi.log'])
        self.assertEqual(len(client.downloads), 1)

    def test_manifest_and_offline_database_without_private_values(self):
        with tempfile.TemporaryDirectory() as temporary:
            db = Path(temporary) / 'fixture.db'
            conn = sqlite3.connect(db)
            conn.execute('CREATE TABLE private_data (unused)')
            conn.close()
            result_zip = io.BytesIO()
            with ZipFile(result_zip, 'w') as archive:
                archive.writestr('userdata/profiles.xml', '<profiles><profile><name>Cricky</name>'
                                 '<directory>special://masterprofile/</directory><lockcode>never export this'
                                 '</lockcode></profile><profile><name>Guest</name><directory>profiles/private-dir/'
                                 '</directory></profile></profiles>')
                archive.writestr('userdata/guisettings.xml', '<settings />')
                archive.writestr('userdata/profiles/private-dir/Thumbnails/example.jpg', b'123')
                archive.write(db, 'userdata/profiles/private-dir/Database/fixture.db')
                archive.write(db, 'userdata/Database/locked.db')
                archive.writestr('userdata/Database/locked.db-wal', b'unsafe')
                archive.writestr('addons/script.addon.example/addon.xml',
                                 '<addon id="script.addon.example" version="0.5.29~rc1">'
                                 '<extension point="xbmc.service" library="service.py"/></addon>')
            with ZipFile(result_zip) as archive:
                data = inspect_archive(archive, True)
            self.assertEqual(data['scopes']['guest']['database_results'], {'pass': 1})
            self.assertEqual(data['scopes']['guest']['thumbnail_bytes'], 3)
            self.assertEqual(data['scopes']['cricky']['database_results'], {'journal_present': 1})
            self.assertTrue(data['archived_addons']['script.addon.example']['service'])
            for private in ('private-dir', 'lockcode', 'never export this', 'example.jpg'):
                self.assertNotIn(private, json.dumps(data))

    def test_console_candidate_logs_since_marker_and_exports_without_raw_text(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / 'kodi.old.log').write_text(
                '2026-12-12 21:00:00 T:17 ERROR: database is locked\n'
                '2026-12-12 21:00:01 T:17 INFO: [PETFLIX Guest Diagnostic] BEGIN supervised Guest attempt\n'
                "2026-12-12 21:00:07 T:17 ERROR: CPythonInvoker(31, plugin.video.themoviedb.helper/service.py): script didn't stop in 5 seconds; token=never-export\n")
            profile = ['Cricky']
            xbmc = SimpleNamespace(getInfoLabel=lambda key: profile[0], Player=lambda: SimpleNamespace(
                isPlaying=lambda: False), executeJSONRPC=lambda body: '{"result":{"addons":[]}}')
            vfs = SimpleNamespace(translatePath=lambda path: root if path == 'special://logpath/' else root / 'reports')
            source = Path(__file__).resolve().parents[1] / 'src/petflix_guest_diagnostic/default.py'
            spec = importlib.util.spec_from_file_location('guest_diagnostic_fixture', source)
            module = importlib.util.module_from_spec(spec)
            with patch.dict(sys.modules, {'xbmc': xbmc, 'xbmcgui': SimpleNamespace(), 'xbmcvfs': vfs}):
                spec.loader.exec_module(module)
            data = module.collect(previous=True)
            self.assertEqual(data['scope'], 'Latest supervised Guest marker')
            self.assertEqual(data['counts'], {'guest_attempt_marker': 1, 'invoker_timeout': 1})
            name = module.save(data)
            self.assertEqual(json.loads((root / 'reports' / name).read_text()), data)
            self.assertNotIn('never-export', module.display(data))
            profile[0] = 'Guest'
            self.assertFalse(module.allowed())
            with self.assertRaises(ValueError):
                module.save(data)
            self.assertEqual([x.name for x in (root / 'reports').iterdir()], [name])

    def test_transport_refuses_non_lan_and_mutations(self):
        for host in ('127.0.0.1', '8.8.8.8', 'evil.invalid'):
            with self.assertRaises(ValueError):
                lan_endpoint(host, 8081)
        client = Client('test')
        for method in ('Profiles.LoadProfile', 'Input.SendText', 'Addons.SetAddonEnabled'):
            with self.assertRaises(ValueError):
                client.call(method)
        with self.assertRaises(ValueError):
            client.call('Files.PrepareDownload', {'path': 'special://masterprofile/profiles.xml'})
        with self.assertRaises(ValueError):
            client.request('https://192.168.0.32:8081/secret')


if __name__ == '__main__':
    unittest.main()
