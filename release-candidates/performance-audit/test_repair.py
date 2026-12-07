import tempfile,unittest,hashlib
from pathlib import Path
from unittest.mock import patch
from repair import change,inspect
from recency_patch import preview
SOURCE=(Path(__file__).parent.parent/'cw-recency-6227/upstream-list-fixture.txt').read_bytes()
HASH=hashlib.sha256(SOURCE).hexdigest()
class RepairTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
  self.root=Path(self.tmp.name);self.source=self.root/'lists.py';self.source.write_bytes(SOURCE)
  self.backup=self.root/'private'/'original';self.guard=lambda:None
 def apply(self):return change(self.source,self.backup,HASH,'apply',self.guard)
 def restore(self):return change(self.source,self.backup,HASH,'restore',self.guard)
 def test_roundtrip(self):
  self.assertEqual(self.apply(),'applied')
  self.assertEqual(self.source.read_bytes(),preview(SOURCE.decode()).encode())
  self.assertEqual(self.backup.read_bytes(),SOURCE)
  self.assertEqual(self.apply(),'already patched')
  self.assertEqual(self.restore(),'restored')
  self.assertEqual(self.source.read_bytes(),SOURCE)
  self.assertEqual(self.restore(),'already original')
 def test_unknown(self):
  self.source.write_bytes(b'unknown')
  with self.assertRaises(ValueError):self.apply()
  self.assertEqual(self.source.read_bytes(),b'unknown')
  self.assertFalse(self.backup.exists())
 def test_bad_backup(self):
  self.backup.parent.mkdir();self.backup.write_bytes(b'bad')
  with self.assertRaises(ValueError):self.apply()
  self.assertEqual(self.source.read_bytes(),SOURCE)
 def test_upgrade_not_overwritten(self):
  self.apply();self.source.write_bytes(b'updated')
  with self.assertRaises(ValueError):self.restore()
  self.assertEqual(self.source.read_bytes(),b'updated')
 def test_atomic_failure(self):
  with patch('repair.os.replace',side_effect=OSError('locked')):
   with self.assertRaises(OSError):self.apply()
  self.assertEqual(self.source.read_bytes(),SOURCE)
  self.assertEqual(self.backup.read_bytes(),SOURCE)
  self.assertEqual(list(self.root.glob('.cw-repair-*')),[])
 def test_guard_failure(self):
  self.guard=lambda:(_ for _ in ()).throw(ValueError('profile'))
  with self.assertRaises(ValueError):self.apply()
  self.assertFalse(self.backup.exists())
if __name__=='__main__':unittest.main()
