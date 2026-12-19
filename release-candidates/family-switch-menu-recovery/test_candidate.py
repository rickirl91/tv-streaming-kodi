import os,sys,json,tempfile,unittest,zipfile
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree as ET
import build
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE/build.AID))
import child_repair as cr,child_gate as cg,child_menu as cm
DEFAULT=HERE/'fixtures/af3-power.json'
# Represents an unknown custom row, not actual user data.
UNKNOWN=b'[{"label":"Switch User","path":"ActivateWindow(1195)","target":"","customField":"fixture"},{"label":"Settings","path":"ActivateWindow(settings)","target":""}]'
SKIN=b'<settings version="2"><setting id="unrelated" type="string">preserve</setting><setting id="shortcuts.rebuilddatetime" type="string">old</setting></settings>'
def atom(p,b):
    p.parent.mkdir(parents=True,exist_ok=True)
    t=p.with_name(p.name+'.tmp');t.write_bytes(b);os.replace(t,p)
class Tests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.master=Path(self.temp.name)
        self.modes={n:1 for n in cg.ADULTS};self.modes.update({n:0 for n in cg.CHILDREN})
        root=ET.Element('profiles')
        for i,n in enumerate(cg.ADULTS+cg.CHILDREN):
            fields={'id':str(i),'name':n,'directory':'special://masterprofile/' if i==0 else 'profiles/'+n,'lastdate':'visited','lockmode':str(self.modes[n]),'lockcode':'fixture'}
            if n in cg.CHILDREN:fields.update(cg.LOCKS)
            if n=='Ross':fields['lockprograms']='false'
            p=ET.SubElement(root,'profile')
            for k,v in fields.items():ET.SubElement(p,k).text=v
            if n in cg.CHILDREN:
                folder=self.master/'profiles'/n
                (folder/'Database').mkdir(parents=True)
                atom(folder/cm.REL,UNKNOWN);atom(folder/cr.SKIN_REL,SKIN)
        self.registry=ET.tostring(root);atom(self.master/'profiles.xml',self.registry)
        self.ross=self.master/'profiles/Ross';self.menu=self.ross/cm.REL;self.skin=self.ross/cr.SKIN_REL
        self.guard=lambda:None
    def tearDown(self):self.temp.cleanup()
    def preview(self,default=DEFAULT):return cr.make_plan(self.master,'Ross',self.modes,default,replace_menu=True)
    def apply(self,plan=None,atomic=atom,guard=None):return cr.apply(self.master,'Ross',self.modes,DEFAULT,atomic,guard or self.guard,replace_menu=True,expected=plan if plan is not None else self.preview())
    def restore(self):cr.restore(self.master,'Ross',self.modes,atom,self.guard)
    def test_build_and_installer(self):
        dest=build.build()
        with zipfile.ZipFile(dest) as a,zipfile.ZipFile(HERE/'installers'/dest.name) as b:
            self.assertEqual(a.namelist(),b.namelist());self.assertEqual({n:a.read(n) for n in a.namelist()},{n:b.read(n) for n in b.namelist()})
    def test_prior_repair_still_refuses(self):
        with self.assertRaisesRegex(ValueError,'Unknown or ambiguous'):cr.make_plan(self.master,'Ross',self.modes,DEFAULT)
        self.assertEqual(self.menu.read_bytes(),UNKNOWN);self.assertFalse(cr.checkpoint(self.master,'Ross').exists())
    def test_exact_two_rows_and_no_other_changes(self):
        before=self.preview();self.assertEqual(self.menu.read_bytes(),UNKNOWN)
        self.assertFalse(cr.checkpoint(self.master,'Ross').exists());self.assertTrue(self.apply(before))
        self.assertEqual(cm.decode(self.menu.read_bytes()),[cm.SWITCH_ROW,cm.QUIT_ROW])
        self.assertTrue(cm.ready(self.ross));self.assertEqual(self.registry,(self.master/'profiles.xml').read_bytes())
        self.assertEqual((self.master/'profiles/Ria'/cm.REL).read_bytes(),UNKNOWN)
        self.assertEqual((self.master/'profiles/Ria'/cr.SKIN_REL).read_bytes(),SKIN)
        self.assertEqual(ET.fromstring(self.skin.read_bytes()).find("./setting[@id='unrelated']").text,'preserve')
        self.assertNotIn('Ross',cg.eligible(self.registry,self.master,self.modes))
        self.restore();self.assertEqual(cr.live_pair((self.menu,self.skin)),(UNKNOWN,SKIN))
    def test_malformed_old_menu_not_parsed_and_restored(self):
        raw=b'invalid JSON \xff';self.menu.write_bytes(raw)
        self.assertTrue(self.apply());self.assertTrue(cm.ready(self.ross));self.restore()
        self.assertEqual(self.menu.read_bytes(),raw)
    def test_requires_exact_installed_default(self):
        fake=self.master/'different.json';fake.write_bytes(b'[]')
        with self.assertRaisesRegex(ValueError,'defaults not verified'):self.preview(fake)
        self.assertEqual(self.menu.read_bytes(),UNKNOWN)
    def test_requires_explicit_preview(self):
        with self.assertRaisesRegex(ValueError,'preview required'):
            cr.apply(self.master,'Ross',self.modes,DEFAULT,atom,self.guard,replace_menu=True)
        self.assertFalse(cr.checkpoint(self.master,'Ross').exists())
    def test_preview_stale(self):
        plan=self.preview();self.menu.write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError,'since preview'):self.apply(plan)
        self.assertEqual(self.menu.read_bytes(),b'changed');self.assertFalse(cr.checkpoint(self.master,'Ross').exists())
    def test_failed_write_rolls_back(self):
        def fail(p,b):
            if p==self.skin:raise OSError('fixture')
            atom(p,b)
        with self.assertRaises(OSError):self.apply(atomic=fail)
        self.assertEqual(cr.live_pair((self.menu,self.skin)),(UNKNOWN,SKIN))
    def test_existing_different_checkpoint_refused(self):
        self.apply();self.menu.write_bytes(b'another change')
        plan=cr.make_plan(self.master,'Ross',self.modes,DEFAULT,stamp='2026-12-19_23:59:59',replace_menu=True)
        with self.assertRaisesRegex(ValueError,'Existing recovery checkpoint'):self.apply(plan)
        self.assertEqual(self.menu.read_bytes(),b'another change')
    def test_restore_refuses_unrelated_changes(self):
        self.apply();self.skin.write_bytes(b'<settings/>')
        with self.assertRaisesRegex(ValueError,'changed independently'):self.restore()
        self.assertEqual(self.skin.read_bytes(),b'<settings/>')
    def test_parent_guard_failure_no_writes(self):
        def fail():raise ValueError('parent')
        with self.assertRaisesRegex(ValueError,'parent'):self.apply(guard=fail)
        self.assertEqual(self.menu.read_bytes(),UNKNOWN)
        self.assertFalse(cr.checkpoint(self.master,'Ross').exists())
    def test_already_minimal_is_noop(self):
        self.apply();self.assertIsNone(self.preview())
    def test_missing_menu_replacement_and_rollback(self):
        self.menu.unlink();self.apply();self.restore();self.assertFalse(self.menu.exists())
if __name__=='__main__':unittest.main(verbosity=2)
