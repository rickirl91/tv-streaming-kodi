import tempfile,unittest
from pathlib import Path
from profile_audit import profile_route,skin_report,log_counts,read_log,xml
POWER=b'''<includes><include name="ButtonMenu_Profile"><control><onclick>Action(Back)</onclick><onclick condition="Skin.HasSetting(SkinUserLogin.Disabled)">System.LogOff</onclick><onclick condition="!Skin.HasSetting(SkinUserLogin.Disabled)">ActivateWindow(1195)</onclick></control></include></includes>'''
class ProfileAuditTests(unittest.TestCase):
 def test_routes(self):
  self.assertEqual(profile_route(POWER,True),'native Kodi logoff')
  self.assertEqual(profile_route(POWER,False),'AF3 skin-user window 1195')
  self.assertEqual(profile_route(POWER.replace(b'ActivateWindow(1195)',b'RunScript(other)'),False),'unconfirmed')
 def test_native_inspection(self):
  with tempfile.TemporaryDirectory() as t:
   p=Path(t)
   (p/'LoginScreen.xml').write_text('<window><defaultcontrol>52</defaultcontrol><controls><include>Object_StartUp_Selector</include></controls></window>')
   (p/'Includes_ButtonMenu.xml').write_bytes(POWER)
   (p/'Includes_StartUp.xml').write_text('<includes><include name="Object_StartUp_Selector"><control type="list" id="52"/></include></includes>')
   (p/'Custom_1195_SkinUserLoginScreen.xml').write_text('<window><content>plugin://script.skinvariables/?info=get_skin_user</content></window>')
   lines=skin_report(p,False)
   self.assertIn('Native selector file: Includes_StartUp.xml',lines)
   self.assertIn('Control 52 type: list',lines)
   self.assertIn('Explicit dynamic content: False',lines)
   self.assertIn('Power profile route: AF3 skin-user window 1195',lines)
 def test_log_redaction(self):
  raw=b'error Python callback/script returned the following error token=SECRET\nCProfilesManager::LoadProfile private path\nunrelated bearer SECRET'
  result=log_counts(raw)
  self.assertEqual(dict(result)['Native profile load/logoff'],1)
  self.assertEqual(dict(result)['Python error/traceback'],1)
  self.assertNotIn('SECRET',str(result))
  with tempfile.TemporaryDirectory() as t:
   p=Path(t)/'kodi.log';p.write_bytes(raw)
   before=p.read_bytes()
   self.assertNotIn('SECRET',str(read_log(p)))
   self.assertEqual(p.read_bytes(),before)
 def test_unsafe_xml(self):
  with self.assertRaises(ValueError):xml(b'<!DOCTYPE a [<!ENTITY x "x">]><a>&x;</a>')
if __name__=='__main__':unittest.main()
