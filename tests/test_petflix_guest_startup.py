import sys
import unittest
from pathlib import Path


folder = str(Path(__file__).resolve().parents[1] / 'src/petflix_guest_startup_diagnostic')
sys.path.insert(0, folder)
try:
    import cold
    from petflix_log import summarize_log
finally:
    sys.path.remove(folder)


def log(*messages):
    return '\n'.join('2026-12-15 10:00:%02d.100 T:553 debug <general>: %s' % (index, message) for index, message in enumerate(messages)).encode()


class GuestStartupTests(unittest.TestCase):
    def test_native_prompted_tile_detection(self):
        status = cold.selector_status(b'<window><controls><control type="list" id="52"/><control id="25"><onclick>LoadProfile(Guest,prompt)</onclick></control><control><onclick>LoadProfile(Ross,prompt)</onclick></control></controls></window>')
        self.assertTrue(status['native_list_present'])
        self.assertEqual(status['prompted_tiles']['Guest'], 1)
        self.assertEqual(status['prompted_tiles']['Ross'], 1)
        self.assertEqual(status['other_guest_routes'], 0)

    def test_other_guest_action_is_counted_but_not_exported(self):
        status = cold.selector_status(b'<window><onclick>RunScript(Guest,opaque-secret)</onclick><onclick>LoadProfile(Guest)</onclick></window>')
        self.assertEqual(status['prompted_tiles']['Guest'], 0)
        self.assertEqual(status['other_guest_routes'], 2)
        self.assertNotIn('secret', str(status))

    def test_ordered_startup_stages_do_not_infer_login_success(self):
        raw = log('Starting Kodi (22.0)', '------ Window Init (LoginScreen.xml) ------', '------ Window Init (DialogNumeric.xml) ------',
                  '------ Window Deinit (DialogNumeric.xml) ------', 'Window Deinit (LoginScreen.xml)',
                  'Running database version MyVideos', 'Window Init (Startup.xml)', 'Window Init (Home.xml)')
        result = cold.summarize_cold(raw, set())
        self.assertTrue(result['startup_header_seen'])
        self.assertEqual([x['stage'] for x in result['stages']], ['kodi_start', 'selector_open', 'numeric_dialog_open',
                         'numeric_dialog_close', 'selector_close', 'database_init', 'skin_startup_open', 'home_open'])
        result['log'] = 'kodi.old.log'
        self.assertIn('does not prove PIN acceptance', cold.render(result))
        self.assertNotIn('MyVideos', cold.render(result))

    def test_settings_failure_attributed_only_to_exact_guest_label(self):
        result = cold.summarize_cold(log('CProfileManager: unable to load settings for profile "Someone"',
                                        'CProfileManager: unable to load settings for profile "Guest"',
                                        'Unable to load language for profile "Guest"'), set())
        self.assertEqual([x['stage'] for x in result['stages']], ['guest_settings_failure', 'guest_language_failure'])
        self.assertNotIn('Someone', str(result))

    def test_missing_markers_and_truncation_are_observable(self):
        result = cold.summarize_cold(log('Unrelated text referencing Home.xml'), set(), truncated=True)
        self.assertFalse(result['startup_header_seen'])
        self.assertTrue(result['tail_limited'])
        self.assertEqual(result['stages'], [])

    def test_shutdown_attribution_and_old_marker_behaviour(self):
        raw = log('CWebserver[8081]: Stopped', '[PETFLIX Guest Diagnostic] BEGIN supervised Guest attempt',
                  "CPythonInvoker(3, Q:/addons/plugin.video.youtube/resources/lib/service.py): script didn't stop in 5 seconds")
        known = {'plugin.video.youtube'}
        result = cold.summarize_cold(raw, known)
        self.assertEqual(result['stages'][0]['stage'], 'webserver_stop_end')
        self.assertEqual(result['shutdown_events'][0]['deadline_seconds'], 5)
        self.assertNotIn('Q:/', str(result))
        self.assertNotIn('8081', str(result))
        self.assertEqual(summarize_log(raw, known, after_marker=True)['counts']['guest_attempt_marker'], 1)


if __name__ == '__main__':
    unittest.main()
