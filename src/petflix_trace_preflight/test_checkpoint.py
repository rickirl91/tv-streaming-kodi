import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
import checkpoint as cp


class CheckpointTests(TestCase):
    def setUp(self):
        work = TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.home = Path(work.name)
        self.data = {name: ('fixture ' + name).encode() for name in cp.TARGETS}
        hashes = {name: cp.sha(raw) for name, raw in self.data.items()}
        p = patch.object(cp, 'TARGETS', hashes)
        p.start(); self.addCleanup(p.stop)
        p = patch.object(cp, 'RECEIPT', {'format': 1, 'targets': hashes, 'scope': 'checkpoint-only'})
        p.start(); self.addCleanup(p.stop)
        for name, raw in self.data.items():
            f = self.home/'addons'/name
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_bytes(raw)
        self.work = self.home/cp.WORKSPACE
        self.guard = lambda: None

    def live(self):
        return {name: (self.home/'addons'/name).read_bytes() for name in self.data}

    def test_prepare_and_verify_preserves_live(self):
        self.assertEqual(cp.prepare(self.home, self.guard), 5)
        self.assertEqual(cp.verify(self.home, self.guard), 5)
        self.assertEqual(self.live(), self.data)
        self.assertEqual(set(x.name for x in self.work.iterdir()), {'o0','o1','o2','o3','o4','manifest.json'})

    def test_existing_workspace_not_overwritten(self):
        cp.prepare(self.home, self.guard)
        with self.assertRaisesRegex(ValueError, 'already exists'):
            cp.prepare(self.home, self.guard)
        self.assertEqual(cp.verify(self.home, self.guard), 5)

    def test_unknown_source_refuses_before_write(self):
        (self.home/'addons'/next(iter(self.data))).write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError, 'fingerprint'):
            cp.prepare(self.home, self.guard)
        self.assertFalse(self.work.exists())

    def test_denied_lock_preserves_sources_and_redacts_path(self):
        real = Path.open
        def deny(path,*a,**k):
            if path.name == 'install.lock':
                raise PermissionError(13,'denied','/private/path')
            return real(path,*a,**k)
        with patch.object(Path,'open',deny), self.assertRaisesRegex(ValueError,'exclusive transaction lock') as err:
            cp.prepare(self.home,self.guard)
        self.assertNotIn('/private/path',str(err.exception))
        self.assertEqual(self.live(),self.data)
        self.assertFalse((self.work/'manifest.json').exists())

    def test_denied_replace_holds_lock(self):
        with patch.object(cp.os,'replace',side_effect=PermissionError(13,'denied')), self.assertRaisesRegex(ValueError,'Rehearse'):
            cp.prepare(self.home,self.guard)
        self.assertEqual(self.live(), self.data)
        self.assertTrue((self.work/'install.lock').exists())
        with self.assertRaisesRegex(ValueError,'Interrupted'):
            cp.verify(self.home,self.guard)

    def test_tampered_checkpoint_refused(self):
        cp.prepare(self.home,self.guard)
        (self.work/'o0').write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError,'Checkpoint 1 differs'):
            cp.verify(self.home,self.guard)

    def test_bad_receipt_refused(self):
        cp.prepare(self.home,self.guard)
        (self.work/'manifest.json').write_text('{}')
        with self.assertRaisesRegex(ValueError,'Receipt differs'):
            cp.verify(self.home,self.guard)

    def test_symlink_workspace_refused(self):
        self.work.symlink_to(self.home/'addons',target_is_directory=True)
        with self.assertRaisesRegex(ValueError,'Linked path'):
            cp.prepare(self.home,self.guard)
        self.assertEqual(self.live(),self.data)

    def test_profile_guard_failure_before_write(self):
        def guard(): raise ValueError('Profile changed')
        with self.assertRaisesRegex(ValueError,'Profile changed'):
            cp.prepare(self.home,guard)
        self.assertFalse(self.work.exists())

    def test_source_change_after_checkpoint_fails_closed(self):
        real = cp.save_exclusive
        def save(path, raw):
            real(path,raw)
            if path.name=='o4':
                (self.home/'addons'/next(iter(self.data))).write_bytes(b'external change')
        with patch.object(cp,'save_exclusive',save), self.assertRaisesRegex(ValueError,'fingerprint'):
            cp.prepare(self.home,self.guard)
        self.assertTrue((self.work/'install.lock').exists())
        self.assertFalse((self.work/'manifest.json').exists())
