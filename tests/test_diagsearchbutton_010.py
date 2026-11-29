import importlib.util
from pathlib import Path
import unittest
from xml.etree import ElementTree as ET
ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / 'release-candidates/diagsearchbutton-0.1.0'
spec = importlib.util.spec_from_file_location('core', SRC/'core.py')
core = importlib.util.module_from_spec(spec)
spec.loader.exec_module(core)
FIX = ('<includes>\n'+core.TARGET+'\n<include name="Other"><control/></include>\n</includes>\n').encode()
class TestButton(unittest.TestCase):
    def test_routes(self):
        changed = core.rewrite(FIX)
        root = ET.fromstring(changed)
        branches = root.findall('./include[@name="Home_ControlList_Item_MultiSearch"]/include')
        self.assertEqual(len(branches),2)
        self.assertEqual(branches[0].find('param[@name="action"]').text,core.REPLACEMENT)
        self.assertEqual(branches[1].find('param[@name="action"]').text,core.ORIGINAL)
        self.assertEqual(branches[0].find('param[@name="enabled"]').text,core.ENABLED+' + ['+core.COND+']')
        self.assertEqual(branches[1].find('param[@name="enabled"]').text,core.ENABLED+' + !['+core.COND+']')
        self.assertIn(b'<include name="Other"><control/></include>',changed)
    def test_refuse_unverified(self):
        with self.assertRaises(ValueError): core.patch(FIX)
    def test_refuse_twice(self):
        with self.assertRaises(ValueError): core.rewrite(core.rewrite(FIX))
    def test_refuse_changed_target(self):
        with self.assertRaises(ValueError): core.rewrite(FIX.replace(b'137',b'138'))
    def test_crlf(self):
        self.assertNotIn(b'\n',core.rewrite(FIX.replace(b'\n',b'\r\n')).replace(b'\r\n',b''))
    def test_full_hash_and_exact_bytes(self):
        original = core.UPSTREAM_BLOB
        try:
            core.UPSTREAM_BLOB = core.blob_sha(FIX)
            self.assertEqual(core.patch(FIX),core.rewrite(FIX))
            with self.assertRaises(ValueError): core.patch(FIX+b' ')
        finally:
            core.UPSTREAM_BLOB = original
    def test_compile_and_manifest(self):
        for p in SRC.glob('*.py'): compile(p.read_bytes(),str(p),'exec')
        addon = ET.parse(SRC/'addon.xml').getroot()
        self.assertEqual(addon.get('id'),core.ADDON_ID)
        self.assertEqual(addon.get('version'),'0.1.0')
        self.assertEqual([x.get('point') for x in addon.findall('extension')],['xbmc.python.script','xbmc.addon.metadata'])
if __name__=='__main__': unittest.main()
