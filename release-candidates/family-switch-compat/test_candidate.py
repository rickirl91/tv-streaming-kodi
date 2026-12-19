"""Regression tests for the exact reviewed-version gate and read-only mismatch path."""
import hashlib
import importlib.util
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch,Mock
import build
HERE=Path(__file__).resolve().parent
ROUTE=HERE/'script.tvstreaming.switchroute'
SELECTOR=HERE/'script.tvstreaming.switchselector'
sys.path.insert(0,str(ROUTE))
for name in ('xbmc','xbmcaddon','xbmcgui','xbmcvfs'):
    sys.modules[name]=types.ModuleType(name)
import compat_versions as cv
import compat_preview as preview

class Tests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.root=Path(self.temp.name)
        self.folder=self.root/'script.skinvariables'
        self.folder.mkdir()
        self.version='2.3.21'
        self.paths={'script.py':b'test script','resources/lib/shortcuts/template/build.py':b'test generator'}
        self.manifest={v:{'commit':'fixture','files':{n:hashlib.sha256(b).hexdigest() for n,b in self.paths.items()}} for v in cv.REVIEWED}
        for n,b in self.paths.items():
            p=self.folder/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b)
        self.stub=types.SimpleNamespace(getAddonInfo=lambda key: self.version if key=='version' else str(self.folder))
        sys.modules['xbmcaddon'].Addon=lambda name:self.stub
        sys.modules['xbmcvfs'].translatePath=lambda path:str(self.folder) if path.startswith('special://home/addons/script.skinvariables/') else path
    def tearDown(self):self.temp.cleanup()
    def test_upstream_manifest_is_exact_and_shared(self):
        self.assertEqual(set(cv.REVIEWED),{'2.3.20','2.3.21','2.3.22','2.3.23'})
        self.assertEqual((ROUTE/'compat_versions.py').read_bytes(),(SELECTOR/'compat_versions.py').read_bytes())
        for entry in cv.REVIEWED.values():
            self.assertEqual(len(entry['files']),7)
            self.assertEqual(len(entry['commit']),40)
            self.assertTrue(all(len(x)==64 for x in entry['files'].values()))
        # The reviewed older generator paths are identical across these releases.
        for n in ('resources/lib/shortcuts/node/lookup.py','resources/lib/shortcuts/template/build.py','resources/lib/shortcuts/template/document.py','resources/lib/shortcuts/template/part.py'):
            self.assertEqual(len({cv.REVIEWED[v]['files'][n] for v in ('2.3.20','2.3.21','2.3.22')}),1)
            self.assertNotEqual(cv.REVIEWED['2.3.23']['files'][n],cv.REVIEWED['2.3.20']['files'][n])
    def test_reviewed_versions_and_generator_boundary(self):
        with patch.object(cv,'REVIEWED',self.manifest):
            for version in self.manifest:
                self.version=version
                self.assertEqual(cv.check(),version)
                if version=='2.3.23':
                    with self.assertRaisesRegex(ValueError,'menu generation'):cv.check(generator=True)
                else:self.assertEqual(cv.check(generator=True),version)
    def test_unknown_version_fails(self):
        self.version='2.3.24'
        with patch.object(cv,'REVIEWED',self.manifest), self.assertRaisesRegex(ValueError,'not reviewed'):cv.check()
    def test_matching_version_modified_file_fails(self):
        (self.folder/'script.py').write_bytes(b'changed')
        with patch.object(cv,'REVIEWED',self.manifest),self.assertRaisesRegex(ValueError,'source differs'):cv.check()
    def test_source_symlink_and_missing_fail(self):
        f=self.folder/'script.py';f.unlink()
        with patch.object(cv,'REVIEWED',self.manifest),self.assertRaisesRegex(ValueError,'unavailable'):cv.check()
        other=self.root/'other.py';other.write_bytes(self.paths['script.py']);f.symlink_to(other)
        with patch.object(cv,'REVIEWED',self.manifest),self.assertRaisesRegex(ValueError,'unavailable'):cv.check()
    def test_route_mismatch_has_read_only_report(self):
        spec=importlib.util.spec_from_file_location('switchroute',ROUTE/'default.py')
        route=importlib.util.module_from_spec(spec);spec.loader.exec_module(route)
        dialog=Mock()
        sys.modules['xbmcgui'].Dialog=lambda:dialog
        with patch.object(sys,'argv',['default.py']),patch.object(preview,'parent_guard',return_value=self.root),patch.object(route,'context',side_effect=ValueError('version mismatch')),patch.object(preview,'show') as show,patch.object(route,'change') as change,patch.object(route,'native_change') as native,patch.object(route,'flag_rebuild') as rebuild:
            route.main()
            show.assert_called_once_with(dialog)
            change.assert_not_called();native.assert_not_called();rebuild.assert_not_called()
            dialog.select.assert_not_called()
    def test_parent_guard_blocks_report(self):
        spec=importlib.util.spec_from_file_location('switchroute',ROUTE/'default.py')
        route=importlib.util.module_from_spec(spec);spec.loader.exec_module(route)
        dialog=Mock();sys.modules['xbmcgui'].Dialog=lambda:dialog
        with patch.object(sys,'argv',['default.py']),patch.object(preview,'parent_guard',side_effect=ValueError('Parent only')),patch.object(preview,'show') as show:
            route.main();show.assert_not_called();dialog.ok.assert_called_once()
    def test_build(self):build.build()
if __name__=='__main__':unittest.main(verbosity=2)
