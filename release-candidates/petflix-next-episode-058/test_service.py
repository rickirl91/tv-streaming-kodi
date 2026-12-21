import sys,unittest,importlib.util
from pathlib import Path
from unittest.mock import Mock,patch
from types import SimpleNamespace
HERE=Path(__file__).parent/'next'
sys.path.insert(0,str(HERE))
import ross_bridge
# Isolate imported Kodi modules and the adult catalogue namespace.
class Player:pass
class Dialog:pass
xbmc=Mock();xbmc.Player=Player
gui=Mock();gui.WindowXMLDialog=Dialog
addon=Mock();addon.Addon.return_value.getSettingBool.return_value=True
addon.Addon.return_value.getSetting.side_effect=lambda k: {'player_episode_groups':'default','default_player_episodes':'reviewed.json play_episode'}[k]
vfs=Mock();vfs.translatePath.return_value='/profile/'
spec=importlib.util.spec_from_file_location('next_service_test',HERE/'service.py')
svc=importlib.util.module_from_spec(spec)
with patch.dict(sys.modules,{'xbmc':xbmc,'xbmcaddon':addon,'xbmcgui':gui,'xbmcvfs':vfs,'catalogue':SimpleNamespace(playback_url=Mock(),verified_successor=Mock()),'native_directory':SimpleNamespace(directory_successor=Mock()),'diagnostic':SimpleNamespace(snapshot=Mock(),rpc=Mock()),'overlay':SimpleNamespace(Overlay=Mock())}):
    spec.loader.exec_module(svc)
class Routes(unittest.TestCase):
    def setUp(self):
        xbmc.getSkinDir.return_value='skin.arctic.fuse.3'
        xbmc.PlayList.return_value.size.return_value=1
        xbmc.getCondVisibility.side_effect=lambda key:'service.upnext' not in key
        addon.Addon.return_value.getSettingBool.return_value=True
    def route(self,profile):
        xbmc.getInfoLabel.return_value=profile
        return svc.active_route()
    def test_adults(self):
        for p in ('Cricky','Ricky','Christine','Guest'):
            self.assertEqual(self.route(p),('/profile/','reviewed.json','default'))
    def test_ross_never_adult_route(self):
        self.assertEqual(self.route('Ross'),('/profile/','ross-curated','default'))
    def test_ria_held(self):
        self.assertIsNone(self.route('Ria'))
    def test_unknown_held(self):
        self.assertIsNone(self.route('Unknown'))
    def test_disabled(self):
        addon.Addon.return_value.getSettingBool.return_value=False
        self.assertIsNone(self.route('Ross'));self.assertIsNone(self.route('Cricky'))
    def test_other_controller(self):
        xbmc.getCondVisibility.side_effect=lambda key:True
        self.assertIsNone(self.route('Ross'));self.assertIsNone(self.route('Ricky'))
    def test_playlist_held(self):
        xbmc.PlayList.return_value.size.return_value=2
        self.assertIsNone(self.route('Ross'));self.assertIsNone(self.route('Ricky'))
if __name__=='__main__':unittest.main()
