import importlib.util
import sys
import json
import tempfile
from types import SimpleNamespace
from unittest.mock import patch as mock_patch
from zipfile import ZipFile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path


SOURCES = Path(__file__).resolve().parents[1] / 'src/petflix_config_manager'


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, SOURCES / file)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


previous_runtime = sys.modules.get('runtime')
try:
    sys.modules['runtime'] = load('runtime', 'runtime.py')
    manager = load('petflix_manager', 'default.py')
    runtime = manager.runtime
finally:
    if previous_runtime is None:
        sys.modules.pop('runtime', None)
    else:
        sys.modules['runtime'] = previous_runtime


def parse(data, core=True):
    nodes = ET.fromstring(data).findall('setting')
    result = {e.attrib['id']: (e.attrib.get('value', e.text), tuple(sorted((k, v) for k, v in e.attrib.items() if k not in ('id', 'value')))) for e in nodes}
    if len(result) != len(nodes):
        raise ValueError('duplicate setting')
    return result, 0


CORE = b'''<settings>
<setting id="filelists.showparentdiritems" default="true">true</setting>
<setting id="videoplayer.adjustrefreshrate" default="true">2</setting>
<setting id="videoscreen.resolution">22</setting>
<setting id="subtitles.colorpick" default="true">FFFFFFFF</setting>
<setting id="test.secret">dummy-test-canary</setting>
<skinsettings><setting id="keep">true</setting></skinsettings>
</settings>'''


class ConfigManagerTests(unittest.TestCase):
    def test_correct_runtime_ids(self):
        self.assertIn('videoplayer.usedisplayasclock', runtime.BOOL)
        self.assertIn('videoplayer.preferdefaultflag', runtime.BOOL)
        self.assertIn('locale.subtitlelanguage', runtime.TEXT)
        for obsolete in ('videoplayer.syncplayback', 'subtitles.preferdefaultflag', 'subtitles.preferforcedflag', 'subtitles.height', 'subtitles.color'):
            self.assertNotIn(obsolete, runtime.KEYS)

    def test_screen_mode_and_subtitle_values(self):
        for mode in ('0192001080023.97602pstd', 'DESKTOP', 'WINDOW'):
            self.assertEqual(runtime.value('videoscreen.screenmode', mode), mode)
        self.assertIsNone(runtime.value('videoscreen.screenmode', 'http://example.test/secret'))
        self.assertEqual(runtime.value('subtitles.colorpick', 'ffabcdef'), 'FFABCDEF')
        self.assertIsNone(runtime.value('subtitles.colorpick', 1))
        self.assertIsNone(runtime.value('subtitles.fontsize', True))
        self.assertEqual(runtime.value('locale.subtitlelanguage', 'forced_only'), 'forced_only')

    def test_confirmed_default_marker_is_repairable(self):
        before, _ = parse(CORE)
        self.assertEqual(manager.current(before, 'videoplayer.adjustrefreshrate', '2', True), ('2', 'saved default (inferred)'))
        self.assertIsNone(manager.current(before, 'videoplayer.adjustrefreshrate', '0', True)[0])
        actual, record = manager.patch(CORE, 'videoplayer.adjustrefreshrate', '0', parse, True)
        self.assertEqual(actual, CORE.replace(b'id="videoplayer.adjustrefreshrate" default="true">2', b'id="videoplayer.adjustrefreshrate">0'))
        self.assertNotIn('canary', str(record))
        self.assertEqual(manager.undo(actual, [record], parse, True), CORE)
        self.assertEqual(manager.undo(CORE, [record], parse, True), CORE)

    def test_readback_and_restore_preserve_other_edits(self):
        actual, record = manager.patch(CORE, 'filelists.showparentdiritems', 'false', parse, True)
        edited = actual.replace(b'dummy-test-canary', b'other-value')
        self.assertEqual(manager.undo(edited, [record], parse, True), CORE.replace(b'dummy-test-canary', b'other-value'))
        normalized = actual.replace(record['new'].encode(), b'<setting  id="filelists.showparentdiritems" >false</setting>')
        self.assertEqual(manager.undo(normalized, [record], parse, True), CORE)
        divergent = actual.replace(record['new'].encode(), b'<setting id="filelists.showparentdiritems">true</setting>')
        with self.assertRaises(manager.Hold):
            manager.undo(divergent, [record], parse, True)

    def test_hardware_legacy_and_protected_keys_cannot_be_changed(self):
        for key in ('videoscreen.resolution', 'audiooutput.passthrough', 'subtitles.preferforcedflag', 'test.secret', 'default_player_movies'):
            with self.assertRaises(manager.Hold):
                manager.patch(CORE, key, '0', parse, True)
        for name in ('Cricky', 'Guest', 'Ross', 'Ria'):
            with self.assertRaises(manager.Hold):
                manager.recovery_rows({'version': 2, 'state': 'verified', 'targets': {name: {'core': {}}}})

    def test_helper_preference_preserves_route_and_account(self):
        helper = b'<settings><setting id="player_episode_groups">select</setting><setting id="token">test-only</setting><setting id="default_player_movies">existing</setting></settings>'
        after, record = manager.patch(helper, 'player_episode_groups', 'default', parse, False)
        self.assertEqual(after, helper.replace(b'>select<', b'>default<'))
        self.assertEqual(manager.undo(after, [record], parse, False), helper)
        for key in ('token', 'default_player_movies'):
            with self.assertRaises(manager.Hold):
                manager.patch(helper, key, 'default', parse, False)

    def test_legacy_journal_can_still_restore(self):
        data = b'<settings><setting id="subtitles.preferdefaultflag">false</setting></settings>'
        old = '<setting id="subtitles.preferdefaultflag">true</setting>'
        new = '<setting id="subtitles.preferdefaultflag">false</setting>'
        record = {'key': 'subtitles.preferdefaultflag', 'old': old, 'new': new}
        rows = manager.recovery_rows({'version': 1, 'state': 'verified', 'targets': {'Ricky': {'changes': [record]}}})
        self.assertEqual(rows[0][:2], ('Ricky', 'core'))
        self.assertEqual(manager.undo(data, [record], parse, True), data.replace(new.encode(), old.encode()))

    def test_saved_fallback_keeps_unknown_and_error_distinct(self):
        checks = {'videoscreen.resolution': {'_error': -32602}, 'audiooutput.channels': {'_error': -32602}, 'subtitles.align': {'_error': -32602}, 'audiooutput.passthrough': {'_error': -32099}, 'subtitles.fontsize': {'value': 'unexpected'}}
        def rpc(method, args):
            self.assertEqual(method, 'Settings.GetSettingValue')
            return checks[args['setting']]
        saved = {'videoscreen.resolution': ('22', ()), 'audiooutput.channels': ('1', (('default', 'true'),)), 'subtitles.align': ('2', ()), 'audiooutput.passthrough': ('true', ())}
        result = {key: runtime.setting_result(rpc, key, saved) for key in checks}
        self.assertEqual(result['videoscreen.resolution'], {'value': 22, 'status': 'saved only'})
        self.assertEqual(result['audiooutput.channels'], {'value': 1, 'status': 'saved default marker'})
        self.assertEqual(result['subtitles.align'], {'value': None, 'status': 'hidden or unavailable'})
        self.assertEqual(result['audiooutput.passthrough'], {'value': None, 'status': 'permission denied'})
        self.assertEqual(result['subtitles.fontsize'], {'value': None, 'status': 'unsupported value'})

    def test_snapshot_identity_freshness_and_redaction(self):
        def rpc(method, args):
            if method == 'Addons.GetAddonDetails':
                return {'addon': {'addonid': args['addonid'], 'enabled': False, 'version': '1.2.3', 'private': 'canary'}}
            return {'_error': -32602, 'reason': 'canary'}
        record = runtime.capture(rpc, lambda: None, 'Ricky', 100, {})
        self.assertNotIn('canary', str(record))
        self.assertEqual(runtime.validate(record, 'Ricky', 101), record)
        self.assertEqual(runtime.report(record, record)[:2], (0, len(runtime.KEYS)))
        with self.assertRaises(runtime.Hold):
            runtime.validate(record, 'Christine', 101)
        with self.assertRaises(runtime.Hold):
            runtime.validate(record, 'Ricky', 90000)
        record['core']['subtitles.align']['value'] = 1
        with self.assertRaises(runtime.Hold):
            runtime.validate(record, 'Ricky', 101)

    def test_unfamiliar_or_duplicate_encoding_holds(self):
        encoded = CORE.replace(b'id="filelists.showparentdiritems" default="true">true</setting>', b'id="filelists.showparentdiritems" value="true"/>')
        with self.assertRaises(manager.Hold):
            manager.patch(encoded, 'filelists.showparentdiritems', 'false', parse, True)
        with self.assertRaises(ValueError):
            manager.patch(CORE.replace(b'</settings>', b'<setting id="videoplayer.adjustrefreshrate">0</setting></settings>'), 'videoplayer.adjustrefreshrate', '0', parse, True)


    def test_manager_preview_apply_and_restore_through_dialogs(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp).resolve()
            master = base / 'userdata'
            master.mkdir()
            rows = ['<profile><name>Cricky</name><directory></directory></profile>']
            for name in manager.NAMES:
                root = master / 'profiles' / name
                root.mkdir(parents=True)
                (root / 'guisettings.xml').write_bytes(CORE)
                rows.append('<profile><name>%s</name><directory>profiles/%s/</directory></profile>' % (name, name))
            (master / 'profiles.xml').write_text('<profiles>' + ''.join(rows) + '</profiles>')
            (master / 'guisettings.xml').write_bytes(CORE)
            addons = base / 'addons'
            addons.mkdir()
            for module in ('configaudit', 'configsync'):
                path = Path(__file__).resolve().parents[1] / ('script.tvstreaming.%s-0.1.1.zip' % module)
                with ZipFile(path) as archive:
                    archive.extractall(addons)
            options = []
            notifications = []

            def rpc(query):
                request = json.loads(query)
                if request['method'] == 'Settings.GetSettings':
                    result = {'settings': [{'id': 'videoplayer.adjustrefreshrate', 'value': 0, 'default': 2}]}
                elif request['method'] == 'Settings.GetSettingValue':
                    result = {'value': 0}
                else:
                    result = {}
                return json.dumps({'result': result})

            def select(*args):
                return options.pop(0)

            dlg = SimpleNamespace(select=select, ok=lambda *a: notifications.append(a[-1]), textviewer=lambda *a: None)
            def addon(addon_id):
                if addon_id == manager.HELPER:
                    raise RuntimeError('fixture helper unavailable')
                data = {'version': '0.1.1', 'path': str(addons / addon_id)}
                return SimpleNamespace(getAddonInfo=data.__getitem__)

            kodi = {
                'xbmc': SimpleNamespace(getInfoLabel=lambda _: 'Cricky', getCondVisibility=lambda _: True,
                                        Player=lambda: SimpleNamespace(isPlaying=lambda: False),
                                        Monitor=lambda: SimpleNamespace(abortRequested=lambda: False), executeJSONRPC=rpc),
                'xbmcgui': SimpleNamespace(Dialog=lambda: dlg),
                'xbmcaddon': SimpleNamespace(Addon=addon),
                'xbmcvfs': SimpleNamespace(translatePath=lambda p: str(master) if p.startswith('special://') else p),
            }
            target = master / 'profiles/Ricky/guisettings.xml'
            journal = master / 'addon_data/script.tvstreaming.configmanager/repair.json'
            def choose(title, labels):
                self.assertEqual(len(labels), 2)
                self.assertTrue(labels[0].startswith('Ricky |'))
                return [0]
            dlg.multiselect = choose
            with mock_patch.dict(sys.modules, kodi):
                options[:] = [0, len(manager.NAMES)]
                dlg.yesno = lambda *a: False
                manager.main()
                self.assertEqual(target.read_bytes(), CORE)
                self.assertFalse(journal.exists())
                options[:] = [0, len(manager.NAMES)]
                dlg.yesno = lambda *a: True
                manager.main()
                self.assertTrue(journal.is_file(), notifications)
                self.assertNotIn('canary', journal.read_text())
                self.assertIn(b'id="videoplayer.adjustrefreshrate">0', target.read_bytes())
                for name in ('Christine', 'Guest', 'Ross', 'Ria'):
                    self.assertEqual((master / 'profiles' / name / 'guisettings.xml').read_bytes(), CORE)
                options[:] = [1]
                manager.main()
                self.assertEqual(target.read_bytes(), CORE)
                self.assertEqual(json.loads(journal.read_text())['state'], 'restored')


if __name__ == '__main__':
    unittest.main()
