import importlib.util,sys,tempfile,unittest,hashlib,types
from pathlib import Path
from xml.etree import ElementTree as ET
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE/'script.tvstreaming.switchselector'))
import child_gate as gate
import build
import json
NAMES=gate.ADULTS+gate.CHILDREN
modes={name:(1 if name in gate.ADULTS else 0) for name in NAMES}
def registry():
    root=ET.Element('profiles')
    for i,name in enumerate(NAMES):
        p=ET.SubElement(root,'profile')
        values=dict(name=name,id=str(i),directory='special://masterprofile/' if i==0 else 'profiles/'+name+'/',lockmode=str(modes[name]))
        if name in gate.CHILDREN:values.update(gate.LOCKS)
        for k,v in values.items():ET.SubElement(p,k).text=v
    return root
class Test(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.master=Path(self.temp.name)
        for child in gate.CHILDREN:(self.master/'profiles'/child/'Database').mkdir(parents=True)
    def tearDown(self):self.temp.cleanup()
    def check(self,r):return gate.eligible(ET.tostring(r),self.master,modes)
    def test_valid(self):self.assertEqual(self.check(registry()),gate.CHILDREN)
    def test_every_child_lock_required(self):
        for k in gate.LOCKS:
            for bad in ('', 'unexpected'):
                r=registry();r.findall('profile')[4].find(k).text=bad
                with self.subTest(field=k,bad=bad):self.assertEqual(self.check(r),('Ria',))
    def test_child_duplicate_security_field(self):
        r=registry();ET.SubElement(r.findall('profile')[4],'lockfiles').text='true'
        self.assertEqual(self.check(r),('Ria',))
    def test_adult_lock_change_fails(self):
        r=registry();r.findall('profile')[1].find('lockmode').text='0'
        with self.assertRaises(ValueError):self.check(r)
    def test_duplicate_profile_id_name_and_directory_fail(self):
        for k in ('id','name','directory'):
            r=registry();r.findall('profile')[4].find(k).text=r.findall('profile')[1].find(k).text
            with self.subTest(k=k),self.assertRaises(ValueError):self.check(r)
    def test_child_path_and_database_fail(self):
        r=registry();r.findall('profile')[4].find('directory').text='profiles/../Ross/'
        self.assertEqual(self.check(r),('Ria',))
        (self.master/'profiles/Ross/Database').rmdir()
        self.assertEqual(self.check(registry()),('Ria',))
    def test_route_status_exact_match_and_conflicts(self):
        for name in ('xbmc','xbmcvfs','xbmcaddon','xbmcgui'):
            sys.modules.setdefault(name,types.ModuleType(name))
        sys.modules['xbmcgui'].WindowXMLDialog=object
        spec=importlib.util.spec_from_file_location('switchselector',HERE/'script.tvstreaming.switchselector/default.py')
        selector=importlib.util.module_from_spec(spec);spec.loader.exec_module(selector)
        menu=self.master/'profiles/Ross/addon_data/script.skinvariables/nodes/skin.arctic.fuse.3/skinvariables-shortcut-powermenu.json'
        menu.parent.mkdir(parents=True)
        row={'label':'Switch User','path':'RunScript(script.tvstreaming.switchroute,power)','target':''}
        for rows,expected in [([row],'guarded route present'),([dict(row,path='RunScript(script.tvstreaming.switchselector)')],'direct selector present'),([row,row],'existing route not verified'),([dict(row,target='Videos')],'existing route not verified'),([dict(row,disabled='true')],'existing route not verified'),([dict(row,path='RunScript(other)')],'existing route not verified')]:
            menu.write_text(json.dumps(rows));self.assertEqual(selector.route_status(self.master,'Ross'),expected)
    def test_native_xml_actions(self):
        p=HERE/'script.tvstreaming.switchselector/resources/Custom_1196_PetersSwitch.xml';tree=ET.parse(p)
        switch=[n for n in tree.iter('onclick') if (n.text or '').startswith('LoadProfile(')]
        self.assertEqual({n.text for n in switch},{'LoadProfile('+name+',prompt)' for name in NAMES})
        self.assertEqual(len(switch),6)
        for node in switch:
            for part in ('System.HasLocks','System.HasLoginScreen','!System.IsMaster','!Player.Playing','PetersPlus.SwitchNative.Origin','PetersPlus.SwitchNative.Ready),0.1.7'):
                self.assertIn(part,node.attrib['condition'])
            for child in gate.CHILDREN:
                if node.text=='LoadProfile('+child+',prompt)':self.assertIn('PetersPlus.SwitchNative.'+child+'),1)',node.attrib['condition'])
        for child in gate.CHILDREN:
            self.assertIn('ClearProperty(PetersPlus.SwitchNative.'+child+',Home)',[n.text for n in tree.iter('onunload')])
        self.assertNotIn('MasterMode',p.read_text())
    def test_rollback_and_build(self):build.build()
if __name__=='__main__':unittest.main(verbosity=2)
