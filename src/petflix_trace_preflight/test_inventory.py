import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, Mock

with patch.dict(sys.modules, {"xbmcaddon": Mock()}):
    import inventory
import checkpoint as cp

class InventoryTests(unittest.TestCase):
    def test_all_statuses_and_no_writes(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            names = list(cp.TARGETS)
            originals = {name: cp.sha(b"original") for name in names}
            traces = {name: cp.sha(b"trace") for name in names}
            for name, data in zip(names, (b"changed", b"original", b"trace", b"original")):
                path = home / "addons" / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)
            def snapshot():
                return {str(p.relative_to(home)): p.read_bytes() for p in home.rglob("*") if p.is_file()}
            before = snapshot()
            with patch.object(cp, "TARGETS", originals), patch.object(inventory, "TRACES", traces):
                report = inventory.inspect(home, lambda: None)
            self.assertIn("DIFFERS", report)
            self.assertIn("ORIGINAL", report)
            self.assertIn("KNOWN TRACE", report)
            self.assertIn("UNREADABLE", report)
            for name in names:
                self.assertIn(name, report)
            self.assertEqual(before, snapshot())
            self.assertFalse((home / "pftrace").exists())

if __name__ == "__main__":
    unittest.main()
