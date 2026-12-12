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
        def flaky(path, data):
            if self.addons in path.parents:
                writes.append(path)
                if len(writes) == 2:
                    raise OSError('fixture')
            real_atomic(path, data)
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
        (self.checkpoint / 'original' / name).write_bytes(b'changed')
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
