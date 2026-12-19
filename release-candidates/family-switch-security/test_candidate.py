import hashlib,json,sys,tempfile,unittest,os,zipfile
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree as ET
import build
HERE=Path(__file__).resolve().parent
ROUTE=HERE/'script.tvstreaming.switchroute'
SELECTOR=HERE/'script.tvstreaming.switchselector'
sys.path.insert(0,str(ROUTE))
import child_gate as cg,child_menu as cm,child_repair as cr
DEFAULT=HERE/'fixtures/af3-power.json'
RAW=DEFAULT.read_bytes()
def atom(p,b):
    p.parent.mkdir(parents=True,exist_ok=True)
    t=p.with_name(p.name+'.tmp');t.write_bytes(b);os.replace(t,p)

class Tests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.master=Path(self.temp.name)
        self.modes={n:1 for n in cg.ADULTS};self.modes.update({n:0 for n in cg.CHILDREN})
        self.root=ET.Element('profiles')
        self.rows={}
        for i,n in enumerate(cg.ADULTS+cg.CHILDREN):
            fields={'id':str(i),'name':n,'directory':'special://masterprofile/' if i==0 else 'profiles/'+n,'lastdate':'visited','lockmode':str(self.modes[n]),'lockcode':'secret-placeholder'}
            if n in cg.CHILDREN:fields.update(cg.LOCKS)
            p=ET.SubElement(self.root,'profile');self.rows[n]=p
            for k,v in fields.items():ET.SubElement(p,k).text=v
            if n in cg.CHILDREN:
                folder=self.master/'profiles'/n
                (folder/'Database').mkdir(parents=True)
                atom(folder/cm.REL,RAW)
                atom(folder/cr.SKIN_REL,b'<settings version="2"><setting id="unrelated" type="string">preserve</setting><setting id="shortcuts.rebuilddatetime" type="string">old</setting></settings>')
        self.save()
        self.ross=self.master/'profiles/Ross';self.menu=self.ross/cm.REL;self.skin=self.ross/cr.SKIN_REL
        self.original=(self.menu.read_bytes(),self.skin.read_bytes())
        self.guard=lambda:None
    def tearDown(self):self.temp.cleanup()
    def save(self):atom(self.master/'profiles.xml',ET.tostring(self.root))
    def audit(self):return cg.audit(cg.read_registry(self.master),self.master,self.modes)
    def apply(self,atomic=atom,guard=None):return cr.apply(self.master,'Ross',self.modes,DEFAULT,atomic,guard or self.guard)
    def restore(self):return cr.restore(self.master,'Ross',self.modes,atom,self.guard)
    def test_build(self):
        build.build()
        for aid in build.IDS:
            name=aid+'-0.1.9.zip'
            with zipfile.ZipFile(HERE/'build'/name) as built, zipfile.ZipFile(HERE/'installers'/name) as published:
                self.assertEqual(built.namelist(),published.namelist())
                self.assertEqual({n:built.read(n) for n in built.namelist()},{n:published.read(n) for n in published.namelist()})
    def test_shared_modules(self):
        for name in ('compat_versions.py','child_gate.py','child_menu.py'):
            self.assertEqual((ROUTE/name).read_bytes(),(SELECTOR/name).read_bytes())
    def test_exact_default(self):
        self.assertEqual(cr.digest(RAW),cr.DEFAULT_SHA)
        new=cm.plan(RAW);self.assertEqual(cm.classify(new),('guarded route',0))
        self.assertEqual([r['path'] for r in cm.decode(new)],[cm.SWITCH,'Quit()'])
        self.assertEqual(cm.plan(new),new)
    def test_unknown_actions_and_fields(self):
        for key,value in [('path','ActivateWindow(1195)'),('path','RunScript(unknown)'),('target','unknown'),('extra','unexpected')]:
            rows=cm.decode(RAW);rows[-1][key]=value
            with self.assertRaises(ValueError):cm.plan(json.dumps(rows).encode())
        with self.assertRaises(ValueError):cm.plan(b'[{"label":"Switch User","path":"Quit()","path":"Quit()"}]')
    def test_route_unknown_or_duplicate(self):
        rows=cm.decode(RAW)
        with self.assertRaises(ValueError):cm.plan(json.dumps(rows+[rows[2]]).encode())
        rows[2]['path']='RunScript(other)'
        with self.assertRaises(ValueError):cm.plan(json.dumps(rows).encode())
    def test_no_default_without_exact_fingerprint(self):
        self.menu.unlink();dummy=self.master/'unverified.json';dummy.write_bytes(b'[]')
        with self.assertRaises(ValueError):cr.make_plan(self.master,'Ross',self.modes,dummy)
        self.assertFalse(self.menu.exists())
        self.assertTrue(self.apply());self.assertTrue(cm.ready(self.ross));self.restore()
        self.assertFalse(self.menu.exists());self.assertEqual(self.skin.read_bytes(),self.original[1])
    def test_native_locks_all_independently_block(self):
        self.assertEqual(cg.eligible(cg.read_registry(self.master),self.master,self.modes),cg.CHILDREN)
        for k,v in cg.LOCKS.items():
            n=self.rows['Ross'].find(k);n.text='unexpected';self.save()
            review=self.audit()['Ross']['review']
            self.assertTrue(any(cg.LABELS[k] in r for r in review))
            self.assertNotIn('secret-placeholder',repr(review));self.assertNotIn('unexpected',repr(review))
            self.assertFalse(self.audit()['Ria']['review'])
            n.text=v;self.save()
    def test_initialization_and_db_required(self):
        self.rows['Ria'].find('lastdate').text='';self.save()
        self.assertIn('Prior native login: not confirmed',self.audit()['Ria']['review'])
        with self.assertRaises(ValueError):cr.make_plan(self.master,'Ria',self.modes,DEFAULT)
        (self.ross/'Database').rmdir()
        self.assertIn('Separate Database folder: missing',self.audit()['Ross']['review'])
        with self.assertRaises(ValueError):self.apply()
    def test_adults_must_have_native_lock(self):
        self.rows['Ricky'].find('lockmode').text='0';self.save()
        with self.assertRaises(ValueError):self.audit()
    def test_repair_rollback_only_child_menu_and_marker(self):
        registry=cg.read_registry(self.master)
        ria=(self.master/'profiles/Ria'/cm.REL).read_bytes()
        self.assertTrue(self.apply())
        self.assertTrue(cm.ready(self.ross))
        self.assertEqual(ET.fromstring(self.skin.read_bytes()).find("./setting[@id='unrelated']").text,'preserve')
        self.assertFalse(self.apply())
        self.assertEqual(cg.read_registry(self.master),registry)
        self.assertEqual((self.master/'profiles/Ria'/cm.REL).read_bytes(),ria)
        self.restore();self.assertEqual(cr.live_pair((self.menu,self.skin)),self.original)
    def test_rollback_independent_edit_refused(self):
        self.apply();self.skin.write_bytes(b'<settings/>')
        with self.assertRaises(ValueError):self.restore()
        self.assertTrue(cm.ready(self.ross));self.assertEqual(self.skin.read_bytes(),b'<settings/>')
    def test_partial_failure_restores_exact_original(self):
        def fail(p,b):
            if p==self.skin:raise OSError('fixture')
            atom(p,b)
        with self.assertRaises(OSError):self.apply(fail)
        self.assertEqual(cr.live_pair((self.menu,self.skin)),self.original)
        self.assertTrue(cr.checkpoint(self.master,'Ross').exists())
    def test_checkpoint_symlink_refused(self):
        dest=cr.checkpoint(self.master,'Ross');dest.parent.mkdir(parents=True)
        dest.symlink_to(self.master/'nonexistent')
        with self.assertRaises(ValueError):self.apply()
        self.assertEqual(cr.live_pair((self.menu,self.skin)),self.original)
    def test_guard_failure_prevents_writes(self):
        def fail():raise ValueError('fixture guard failed')
        with self.assertRaises(ValueError):self.apply(guard=fail)
        self.assertFalse(cr.checkpoint(self.master,'Ross').exists())
        self.assertEqual(cr.live_pair((self.menu,self.skin)),self.original)
    def test_repair_does_not_make_unlocked_profile_eligible(self):
        self.rows['Ross'].find('lockprograms').text='false';self.save()
        self.apply();self.assertTrue(cm.ready(self.ross));self.assertTrue(self.audit()['Ross']['review'])
        self.assertNotIn('Ross',cg.eligible(cg.read_registry(self.master),self.master,self.modes))

if __name__=='__main__':unittest.main(verbosity=2)
