import unittest
from pathlib import Path
from xml.etree import ElementTree as ET
from unittest.mock import MagicMock, patch
import runpy
import sys
ROOT=Path(__file__).resolve().parents[1]
SRC=ROOT/'release-candidates/miamisearchlauncher-0.1.2'
class Launcher(unittest.TestCase):
    def test_manifest(self):
        a=ET.parse(SRC/'addon.xml').getroot()
        self.assertEqual(a.get('id'),'script.tvstreaming.miamisearchlauncher')
        self.assertEqual([x.get('point') for x in a.findall('extension')],['xbmc.python.script','xbmc.addon.metadata'])
        self.assertEqual(a.find('./requires/import[@addon="script.tvstreaming.miamisearch"]').get('version'),'0.1.1')
    def test_compile(self):
        compile((SRC/'default.py').read_bytes(),'default.py','exec')
    def test_guard_and_dispatch(self):
        x,a,g,v=[MagicMock() for _ in range(4)]
        x.getInfoLabel.return_value='diag'
        x.Player.return_value.isPlaying.return_value=False
        a.Addon.return_value.getAddonInfo.side_effect=lambda k: '0.1.3' if k=='version' else str(ROOT/'release-candidates/miamisearch-0.1.3')
        v.translatePath.side_effect=lambda p:p
        with patch.dict(sys.modules,{'xbmc':x,'xbmcaddon':a,'xbmcgui':g,'xbmcvfs':v}):
            ns=runpy.run_path(str(SRC/'default.py'))
            with patch('runpy.run_path') as dispatch:
                with patch.object(sys,'argv',['default.py']):
                    ns['main']()
                dispatch.assert_called_once_with(str(ROOT/'release-candidates/miamisearch-0.1.3/default.py'),run_name='__main__')
                x.getInfoLabel.return_value='Cricky'
                ns['main']()
                self.assertEqual(dispatch.call_count,1)
                x.getInfoLabel.return_value='diag'
                x.Player.return_value.isPlaying.return_value=True
                ns['main']()
                self.assertEqual(dispatch.call_count,1)
if __name__=='__main__':unittest.main()
