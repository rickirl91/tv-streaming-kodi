import os,sys,json,tempfile,unittest,zipfile,importlib.util
from pathlib import Path
from xml.etree import ElementTree as ET
import build
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE/build.AID))
import child_repair as cr,child_gate as cg,child_menu as cm
DEFAULT=HERE/'fixtures/af3-power.json'
SKIN=b'<settings version="2"><setting id="unrelated" type="string">preserve</setting><setting id="shortcuts.rebuilddatetime" type="string">old</setting></settings>'
ROWS=cm.decode(DEFAULT.read_bytes())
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
    def preview(self):return cr.make_plan(self.master,'Ross',self.modes,DEFAULT,remove_favourites=True)
    def apply(self,plan=None,atomic=atom,guard=None):return cr.apply(self.master,'Ross',self.modes,DEFAULT,atomic,guard or self.guard,expected=plan if plan is not None else self.preview(),remove_favourites=True)
    def restore(self):cr.restore(self.master,'Ross',self.modes,atom,self.guard)
    def test_build_and_installer(self):
        dest=build.build()
        with zipfile.ZipFile(dest) as a,zipfile.ZipFile(HERE/'installers'/dest.name) as b:
            self.assertEqual(a.namelist(),b.namelist());self.assertEqual({n:a.read(n) for n in a.namelist()},{n:b.read(n) for n in b.namelist()})
    def test_exact_observed_default_shape(self):
        self.assertEqual(cm.classify(raw(ROWS)),('reviewed existing Switch User',1))
        with self.assertRaises(ValueError):cm.plan(raw(ROWS))
        p=self.preview();self.assertEqual(self.menu.read_bytes(),raw(ROWS))
        self.assertTrue(self.apply(p))
        expected=[dict(r) for r in ROWS[1:]]
        expected[1]['path']=cm.SWITCH
        self.assertEqual(cm.decode(self.menu.read_bytes()),expected)
        self.assertEqual((self.master/'profiles.xml').read_bytes(),self.registry)
        self.assertEqual((self.master/'profiles/Ria'/cm.REL).read_bytes(),raw(ROWS))
        self.assertEqual(ET.fromstring(self.skin.read_bytes()).find("./setting[@id='unrelated']").text,'preserve')
        spec=importlib.util.spec_from_file_location('selector_menu',HERE.parent/'family-switch-preserve/script.tvstreaming.switchselector/child_menu.py')
        selector=importlib.util.module_from_spec(spec);spec.loader.exec_module(selector)
        self.assertTrue(selector.ready(self.ross))
        self.restore();self.assertEqual(cr.live_pair((self.menu,self.skin)),(raw(ROWS),SKIN))
    def test_saved_metadata_retained(self):
        rows=[dict(r,guid=f'guid-{i:08x}',submenu=[],widgets=[],disabled=False) for i,r in enumerate(ROWS)]
        rows[0]['disabled']=True
        rows.insert(2,{'label':'Settings','icon':'','target':'','path':'ActivateWindow(settings)','guid':'guid-ffffffff'})
        output=cm.decode(cm.plan(raw(rows),remove_favourites=True))
        expected=[dict(r) for r in rows[1:]]
        expected[2]['path']=cm.SWITCH
        self.assertEqual(output,expected)
    def test_no_guessing_or_multiple_rows(self):
        for rows in (ROWS[1:],ROWS+[ROWS[0]], [dict(ROWS[0],label='Switch User')]+ROWS[1:],
                     [dict(ROWS[0],target='foo')]+ROWS[1:], [dict(ROWS[0],submenu=[{}])]+ROWS[1:]):
            with self.assertRaises(ValueError):cm.plan(raw(rows),remove_favourites=True)
    def test_native_action_identity_not_label(self):
        rows=[dict(r) for r in ROWS];rows[0]['label']='Custom title'
        self.assertEqual(cm.decode(cm.plan(raw(rows),remove_favourites=True)),cm.decode(cm.plan(raw(ROWS),remove_favourites=True)))
    def test_other_unknown_route_refuses(self):
        rows=[dict(r) for r in ROWS];rows[-1]['path']='RunScript(other)'
        self.menu.write_bytes(raw(rows))
        with self.assertRaises(ValueError):self.preview()
        self.assertEqual(self.menu.read_bytes(),raw(rows));self.assertFalse(cr.checkpoint(self.master,'Ross').exists())
    def test_duplicate_switch_refuses(self):
        with self.assertRaises(ValueError):cm.plan(raw(ROWS+[ROWS[2]]),remove_favourites=True)
    def test_already_guarded_but_favourites_removed(self):
        rows=[dict(r) for r in ROWS];rows[2]['path']=cm.SWITCH
        self.assertEqual(cm.classify(cm.plan(raw(rows),remove_favourites=True)),('guarded route',0))
    def test_preview_stale_no_change(self):
        p=self.preview();rows=[dict(r) for r in ROWS];rows[-1]['label']='Modified';self.menu.write_bytes(raw(rows))
        with self.assertRaisesRegex(ValueError,'since preview'):self.apply(p)
        self.assertEqual(self.menu.read_bytes(),raw(rows));self.assertFalse(cr.checkpoint(self.master,'Ross').exists())
    def test_partial_rollback(self):
        def fail(p,b):
            if p==self.skin:raise OSError('fixture')
            atom(p,b)
        with self.assertRaises(OSError):self.apply(atomic=fail)
        self.assertEqual(cr.live_pair((self.menu,self.skin)),(raw(ROWS),SKIN))
    def test_guard_refusal(self):
        def fail():raise ValueError('parent')
        with self.assertRaises(ValueError):self.apply(guard=fail)
        self.assertFalse(cr.checkpoint(self.master,'Ross').exists())
    def test_prior_wrong_mode_cannot_apply(self):
        p=self.preview()
        with self.assertRaises(ValueError):cr.apply(self.master,'Ross',self.modes,DEFAULT,atom,self.guard,expected=p)
        self.assertEqual(self.menu.read_bytes(),raw(ROWS))
if __name__=='__main__':unittest.main(verbosity=2)
