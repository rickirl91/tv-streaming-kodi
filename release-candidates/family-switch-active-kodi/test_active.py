import sys,tempfile,unittest,json
from pathlib import Path
from unittest.mock import Mock
sys.path.insert(0,str(Path(__file__).parent/'script.tvstreaming.switchroute'))
import active_child as a
import child_menu
class Active(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.name='script-skinvariables-generator-includes--kodiprofile-'+'a'*32+'.xml'
        self.dst=self.root/self.name
        self.dispatch=self.root/a.DISPATCH
    def dispatcher(self,entries=None):
        if entries is None:entries=f'<include file="{self.name}" condition="String.IsEqual(System.ProfileName,&quot;Ross&quot;)"/>'
        self.dispatch.write_text('<includes>'+entries+'</includes>')
    def content(self,main,tray=''):
        self.dst.write_text('<includes><include name="skinvariables-powermenu-staticitems">'+main+'</include><include name="skinvariables-powertray-staticitems">'+tray+'</include></includes>')
    def test_separate_generated_routes(self):
        self.dispatcher()
        self.content('<item><onclick>RunScript(script.tvstreaming.switchroute,power)</onclick><onclick>ActivateWindow(1160)</onclick></item>','<item><onclick>ActivateWindow(1195)</onclick></item>')
        r=a.generated_report(self.root,'Ross')
        self.assertIn('Main Power: guarded 1; direct 0; native 0; Favourites 1',r)
        self.assertIn('Bottom tray: guarded 0; direct 0; native 1; Favourites 0',r)
    def test_legacy_not_attributed(self):
        self.dispatch.write_text('<includes><include name="skinvariables-powermenu-staticitems"/></includes>')
        self.assertIn('Legacy/shared',a.generated_report(self.root,'Ross')[0])
    def test_missing_and_duplicate(self):
        self.dispatcher('')
        self.assertIn('missing child entry',a.generated_report(self.root,'Ross')[0])
        entry=f'<include file="{self.name}" condition="String.IsEqual(System.ProfileName,&quot;Ross&quot;)"/>'
        self.dispatcher(entry+entry)
        self.assertIn('ambiguous',a.generated_report(self.root,'Ross')[0])
    def test_wrong_profile_target_reuse(self):
        self.dispatcher(f'<include file="{self.name}" condition="String.IsEqual(System.ProfileName,&quot;Ross&quot;)"/><include file="{self.name}" condition="String.IsEqual(System.ProfileName,&quot;Cricky&quot;)"/>')
        self.assertIn('unverified',a.generated_report(self.root,'Ross')[0])
    def test_invalid_path_and_xml_redacted(self):
        self.dispatcher('<include file="../SECRET.xml" condition="String.IsEqual(System.ProfileName,&quot;Ross&quot;)"/>')
        self.assertNotIn('SECRET',str(a.generated_report(self.root,'Ross')))
        self.dispatcher();self.dst.write_text('<!DOCTYPE includes [<!ENTITY x SYSTEM "file:///SECRET">]><includes>&x;</includes>')
        self.assertEqual(a.generated_report(self.root,'Ross'),('Generated child include unavailable or unverified.',))
    def test_symlink_and_redaction(self):
        self.dispatcher();self.content('<onclick>PRIVATE_URL</onclick>')
        self.assertNotIn('PRIVATE_URL',str(a.generated_report(self.root,'Ross')))
        self.dst.unlink();self.dst.symlink_to(self.dispatch)
        self.assertIn('unverified',a.generated_report(self.root,'Ross')[0])
    def test_saved_favourites_only_not_selector_gate(self):
        rows=[{'label':'Switch User','path':child_menu.SWITCH},{'label':'Favourites','path':'ActivateWindow(1160)'}]
        raw=json.dumps(rows).encode()
        self.assertTrue(a.checked_saved(raw))
        self.assertNotEqual(child_menu.classify(raw),('guarded route',0))
        rows[1]['path']='RunScript(something)'
        self.assertFalse(a.checked_saved(json.dumps(rows).encode()))
        rows[1]['path']='ActivateWindow(1160)';rows[1]['target']='unexpected'
        self.assertFalse(a.checked_saved(json.dumps(rows).encode()))
    def test_confirmation_and_dispatch(self):
        d=Mock();d.yesno.return_value=True;dispatch=Mock()
        self.assertTrue(a.request(d,lambda:('same',),dispatch,lambda:True,lambda:False))
        dispatch.assert_called_once_with(a.BUILTIN)
        d.yesno.return_value=False;dispatch.reset_mock()
        self.assertFalse(a.request(d,lambda:('same',),dispatch,lambda:True,lambda:False))
        dispatch.assert_not_called()
    def test_changed_profile_stale_and_abort(self):
        for inspect,active,abort in [(Mock(side_effect=[1,2]),lambda:True,lambda:False),(lambda:1,lambda:False,lambda:False),(lambda:1,lambda:True,lambda:True),(Mock(side_effect=ValueError('bad')),lambda:True,lambda:False)]:
            d=Mock();d.yesno.return_value=True;dispatch=Mock()
            with self.assertRaises(ValueError):a.request(d,inspect,dispatch,active,abort)
            dispatch.assert_not_called()
if __name__=='__main__':unittest.main(verbosity=2)
