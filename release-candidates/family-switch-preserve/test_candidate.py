import os,sys,json,tempfile,unittest,zipfile,hashlib
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree as ET
import build
HERE=Path(__file__).resolve().parent
ROUTE=HERE/'script.tvstreaming.switchroute'
SEL=HERE/'script.tvstreaming.switchselector'
sys.path.insert(0,str(ROUTE))
import child_repair as cr,child_gate as cg,child_menu as cm
DEFAULT=HERE/'fixtures/af3-power.json'
SKIN=b'<settings version="2"><setting id="unrelated" type="string">preserve</setting><setting id="shortcuts.rebuilddatetime" type="string">old</setting></settings>'
def row(label,action,n):
    return {'label':label,'icon':'special://skin/extras/icons/power.png','path':action,'target':'','guid':f'guid-{n:08x}','submenu':[],'widgets':[],'disabled':False}
ROWS=[row('Settings','ActivateWindow(settings)',1),row('Add-ons','ActivateWindow(addonbrowser)',2),
      row('File Manager','ActivateWindow(filemanager)',3),row('Switch User','ActivateWindow(1195)',4),row('Quit','Quit()',5)]
def raw(rows):return json.dumps(rows,ensure_ascii=False).encode()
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
                atom(folder/cm.REL,raw(ROWS));atom(folder/cr.SKIN_REL,SKIN)
        self.registry=ET.tostring(root);atom(self.master/'profiles.xml',self.registry)
        self.ross=self.master/'profiles/Ross';self.menu=self.ross/cm.REL;self.skin=self.ross/cr.SKIN_REL
        self.guard=lambda:None
    def tearDown(self):self.temp.cleanup()
    def preview(self):return cr.make_plan(self.master,'Ross',self.modes,DEFAULT)
    def apply(self,plan=None,atomic=atom,guard=None):return cr.apply(self.master,'Ross',self.modes,DEFAULT,atomic,guard or self.guard,expected=plan if plan is not None else self.preview())
    def restore(self):cr.restore(self.master,'Ross',self.modes,atom,self.guard)
    def test_build_and_installer(self):
        build.build()
        for aid in build.SOURCES:
            name=aid+'-'+build.VERSION+'.zip'
            with zipfile.ZipFile(HERE/'build'/name) as a,zipfile.ZipFile(HERE/'installers'/name) as b:
                self.assertEqual(a.namelist(),b.namelist());self.assertEqual({n:a.read(n) for n in a.namelist()},{n:b.read(n) for n in b.namelist()})
    def test_shared_same(self):
        for name in ('compat_versions.py','child_gate.py','child_menu.py'):
            self.assertEqual((ROUTE/name).read_bytes(),(SEL/name).read_bytes())
    def test_only_switch_path_changes(self):
        before=self.preview();self.assertEqual(self.menu.read_bytes(),raw(ROWS));self.assertTrue(self.apply(before))
        after=cm.decode(self.menu.read_bytes());expected=[dict(r) for r in ROWS];expected[3]['path']=cm.SWITCH
        self.assertEqual(after,expected);self.assertTrue(cm.ready(self.ross))
        self.assertEqual(self.registry,(self.master/'profiles.xml').read_bytes())
        self.assertEqual((self.master/'profiles/Ria'/cm.REL).read_bytes(),raw(ROWS))
        self.assertEqual((self.master/'profiles/Ria'/cr.SKIN_REL).read_bytes(),SKIN)
        self.assertNotIn('Ross',cg.eligible(self.registry,self.master,self.modes))
        self.assertEqual(ET.fromstring(self.skin.read_bytes()).find("./setting[@id='unrelated']").text,'preserve')
        self.restore();self.assertEqual(cr.live_pair((self.menu,self.skin)),(raw(ROWS),SKIN))
    def test_admin_exact_native_only(self):
        for a in ('ActivateWindow(10004)','ActivateWindow(10040)','ActivateWindow(10003)','ActivateWindow(10001)','ActivateWindow(programs)'):
            rows=[dict(r) for r in ROWS];rows[0]['path']=a
            self.assertEqual(cm.classify(cm.plan(raw(rows))),('guarded route',0))
        for a in ('ActivateWindow(settings,foo)','ActivateWindow(addonsettings)','RunScript(other)','ActivateWindow(1160)','ActivateWindow(favouritesbrowser)','Custom_Submenu'):
            rows=[dict(r) for r in ROWS];rows[0]['path']=a
            with self.assertRaises(ValueError):cm.plan(raw(rows))
    def test_metadata_empty_only_and_strict_disabled(self):
        for k,v in [('submenu',[row('unknown','RunScript(other)',12)]),('widgets',[{}]),('guid','bad'),('unknown','fixture'),('disabled','true'),('target','addons'),('label','<onclick>'),('icon','<evil>')]:
            rows=[dict(r) for r in ROWS];rows[0][k]=v
            with self.assertRaises(ValueError):cm.plan(raw(rows))
        rows=[dict(r) for r in ROWS];rows[0]['disabled']=True;rows[0]['path']='RunScript(other)'
        with self.assertRaises(ValueError):cm.plan(raw(rows))
    def test_no_reset_no_implicit_creation_no_removal(self):
        with self.assertRaises(ValueError):cm.plan(None,allow_default=True)
        with self.assertRaises(ValueError):cm.plan(DEFAULT.read_bytes())
        self.menu.unlink()
        with self.assertRaises(ValueError):self.preview()
        self.assertFalse(self.menu.exists())
    def test_duplicate_switch_rejected(self):
        with self.assertRaises(ValueError):cm.plan(raw(ROWS+[row('Switch User',cm.DIRECT,6)]))
    def test_report_sanitized(self):
        rows=[dict(r) for r in ROWS];rows[0]['path']='plugin://private/token';rows[0]['hidden-secret-name']='a-secret-value'
        result='\n'.join(cm.diagnostics(raw(rows)))
        self.assertIn('unreviewed fields',result);self.assertIn('unreviewed route',result)
        self.assertNotIn('private',result);self.assertNotIn('secret',result)
    def test_preview_stale_no_writes(self):
        p=self.preview();rows=[dict(r) for r in ROWS];rows[0]['label']='Modified';self.menu.write_bytes(raw(rows))
        with self.assertRaisesRegex(ValueError,'since preview'):self.apply(p)
        self.assertEqual(self.menu.read_bytes(),raw(rows));self.assertFalse(cr.checkpoint(self.master,'Ross').exists())
    def test_partial_transaction_restores(self):
        def fail(p,b):
            if p==self.skin:raise OSError('fixture')
            atom(p,b)
        with self.assertRaises(OSError):self.apply(atomic=fail)
        self.assertEqual(cr.live_pair((self.menu,self.skin)),(raw(ROWS),SKIN))
    def test_guard_refusal(self):
        def fail():raise ValueError('parent')
        with self.assertRaises(ValueError):self.apply(guard=fail)
        self.assertFalse(cr.checkpoint(self.master,'Ross').exists())
    def test_already_guarded_noop(self):
        self.apply();self.assertIsNone(self.preview())
    def test_exact_template_fingerprint(self):
        path=self.master/'skin'/'fixture.xml';atom(path,b'template')
        with patch.object(cm,'TEMPLATES',{'fixture.xml':hashlib.sha256(b'template').hexdigest()}):
            self.assertTrue(cm.verify_templates(path.parent))
            path.write_bytes(b'different')
            with self.assertRaisesRegex(ValueError,'differs'):cm.verify_templates(path.parent)
        self.assertEqual(len(cm.TEMPLATES),6)
if __name__=='__main__':unittest.main(verbosity=2)
