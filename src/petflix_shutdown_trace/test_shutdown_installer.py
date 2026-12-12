import os
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

from petflix_log import summarize_log
import transaction as tx


class InstallerTests(unittest.TestCase):
    def setUp(self):
        self.work = tempfile.TemporaryDirectory()
        self.addCleanup(self.work.cleanup)
        home = Path(self.work.name)
        self.addons = home / 'addons'
        self.checkpoint = home / 'checkpoint'
        for name in tx.TARGETS:
            dest = self.addons / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(Path(os.environ['PETFLIX_ORIGINALS']) / name, dest)

    def guard(self):
        return None

    def bytes(self):
        return {name: (self.addons / name).read_bytes() for name in tx.TARGETS}

    def test_apply_checkpoint_idempotence_and_restore(self):
        original = self.bytes()
        self.assertTrue(tx.install_or_restore(self.addons, self.checkpoint, self.guard))
        self.assertEqual(len([v for v in self.bytes().values() if tx.digest(v) in [
            x['trace'] for x in tx.FINGERPRINTS.values()]]), 5)
        self.assertFalse(tx.install_or_restore(self.addons, self.checkpoint, self.guard))
        self.assertTrue(tx.install_or_restore(self.addons, self.checkpoint, self.guard, restore=True))
        self.assertEqual(self.bytes(), original)
        self.assertFalse(tx.install_or_restore(self.addons, self.checkpoint, self.guard, restore=True))

    def test_fingerprint_mismatch_refuses_before_write(self):
        changed = next(iter(tx.TARGETS))
        (self.addons / changed).write_bytes(b'unexpected')
        old = self.bytes()
        with self.assertRaisesRegex(ValueError, 'fingerprint'):
            tx.install_or_restore(self.addons, self.checkpoint, self.guard)
        self.assertFalse((self.checkpoint / 'manifest.json').exists())
        self.assertEqual(self.bytes(), old)

    def test_partial_live_failure_rolls_back(self):
        initial = self.bytes()
        real_atomic = tx.atomic
        writes = []
        def flaky(path, data, name):
            if self.addons in path.parents:
                writes.append(path)
                if len(writes) == 2:
                    raise OSError('fixture')
            real_atomic(path, data, name)
        with patch.object(tx, 'atomic', side_effect=flaky), self.assertRaises(OSError):
            tx.install_or_restore(self.addons, self.checkpoint, self.guard)
        self.assertEqual(self.bytes(), initial)
        self.assertTrue((self.checkpoint / 'manifest.json').is_file())

    def test_restore_cleans_mixed_checkpoint_after_interruption(self):
        old = self.bytes()
        tx.install_or_restore(self.addons, self.checkpoint, self.guard)
        name = next(iter(tx.TARGETS))
        (self.addons / name).write_bytes(old[name])
        tx.install_or_restore(self.addons, self.checkpoint, self.guard, restore=True)
        self.assertEqual(self.bytes(), old)

    def test_altered_checkpoint_refuses_restore(self):
        tx.install_or_restore(self.addons, self.checkpoint, self.guard)
        name = next(iter(tx.TARGETS))
        tx.original_backup_path(self.checkpoint, name).write_bytes(b'changed')
        live = self.bytes()
        with self.assertRaisesRegex(ValueError, 'fingerprint'):
            tx.install_or_restore(self.addons, self.checkpoint, self.guard, restore=True)
        self.assertEqual(self.bytes(), live)

    def test_linked_path_refused(self):
        name = next(iter(tx.TARGETS))
        src = self.addons / name
        alternate = src.with_name('outside')
        src.rename(alternate)
        src.symlink_to(alternate)
        with self.assertRaisesRegex(ValueError, 'linked'):
            tx.install_or_restore(self.addons, self.checkpoint, self.guard)

    def test_guard_does_not_change_live_files(self):
        old = self.bytes()
        def stopped():
            raise ValueError('active playback')
        with self.assertRaisesRegex(ValueError, 'playback'):
            tx.install_or_restore(self.addons, self.checkpoint, stopped)
        self.assertEqual(self.bytes(), old)

    def test_legacy_checkpoint_is_still_supported(self):
        old = self.bytes()
        tx.install_or_restore(self.addons, self.checkpoint, self.guard)
        for name in tx.TARGETS:
            legacy = self.checkpoint / 'original' / name
            legacy.parent.mkdir(parents=True, exist_ok=True)
            tx.short_backup_path(self.checkpoint, name).rename(legacy)
        tx.install_or_restore(self.addons, self.checkpoint, self.guard, restore=True)
        self.assertEqual(self.bytes(), old)

    def test_denied_rename_preserves_live_source_and_redacts_os_path(self):
        old = self.bytes()
        name = next(iter(tx.TARGETS))
        with patch.object(tx.os, 'replace', side_effect=PermissionError(13, 'Access denied', '/private/provider')):
            with self.assertRaisesRegex(ValueError, 'Replace installed file') as caught:
                tx.install_or_restore(self.addons, self.checkpoint, self.guard)
        self.assertIn(name, str(caught.exception))
        self.assertNotIn('/private/provider', str(caught.exception))
        self.assertEqual(self.bytes(), old)
        self.assertTrue((self.checkpoint / 'manifest.json').exists())

    def test_exclusive_lock_refuses_second_installer(self):
        with tx.execution_lock(self.checkpoint):
            self.assertTrue((self.checkpoint / 'install.lock').is_file())
            with self.assertRaisesRegex(ValueError, 'active or was interrupted'):
                with tx.execution_lock(self.checkpoint):
                    self.fail('Duplicate transaction ran')
        self.assertFalse((self.checkpoint / 'install.lock').exists())

    def test_old_directory_lock_is_respected(self):
        lock = self.checkpoint / 'install.lock'
        lock.mkdir(parents=True)
        old = self.bytes()
        with self.assertRaisesRegex(ValueError, 'active or was interrupted'):
            tx.install_or_restore(self.addons, self.checkpoint, self.guard)
        self.assertEqual(self.bytes(), old)
        self.assertTrue(lock.is_dir())

    def test_file_lock_permission_failure_happens_before_any_source_write(self):
        real_open = Path.open
        def deny_lock(path, *args, **kwargs):
            if path.name == 'install.lock':
                raise PermissionError(13, 'Access denied', '/undisclosed/checkpoint')
            return real_open(path, *args, **kwargs)
        old = self.bytes()
        with patch.object(Path, 'open', deny_lock), self.assertRaisesRegex(ValueError, 'Create exclusive transaction lock file') as caught:
            tx.install_or_restore(self.addons, self.checkpoint, self.guard)
        self.assertNotIn('/undisclosed', str(caught.exception))
        self.assertEqual(self.bytes(), old)
        self.assertFalse((self.checkpoint / 'manifest.json').exists())

    def test_phase_parser_exports_only_fixed_labels(self):
        prefix = b'2026-12-12 21:08:25.048 T:123 INFO <general>: '
        log = b'\n'.join(prefix + s for s in (
            b'[PETFLIX Service Phase] youtube-http-stop begin',
            b'[PETFLIX Service Phase] youtube-provider-teardown returned',
            b'[PETFLIX Service Phase] https://private.test begin',
            b'[PETFLIX Shutdown Trace] BEGIN native Guest attempt',
        ))
        parsed = summarize_log(log, set())
        assert 'private' not in str(parsed)
        self.assertEqual([x.get('phase') for x in parsed['events']], [
            'youtube-http-stop begin', 'youtube-provider-teardown returned', None,
        ])


if __name__ == '__main__':
    unittest.main()
