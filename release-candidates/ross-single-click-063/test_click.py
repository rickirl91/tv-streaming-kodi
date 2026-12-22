import sys,unittest,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parent
import zipfile, build
PACKAGE=tempfile.TemporaryDirectory()
with zipfile.ZipFile(build.build()) as z:z.extractall(PACKAGE.name)
sys.path.insert(0,str(Path(PACKAGE.name)/build.PREFIX))
import ross_af3_click as m

def fixture(n):
    item='Container('+n+'$PARAM[id]).ListItem.'
    return ('<includes>\n <include name="Test"><definition>\n  <onclick condition="'+item+'IsFolder">Container.Update($INFO['+item+'FolderPath])</onclick>\n  <onclick condition="!'+item+'IsFolder">PlayMedia($ESCINFO['+item+'FileNameAndPath])</onclick>\n </definition></include>\n</includes>\n').encode()
class ClickTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.home=Path(self.temp.name).resolve();self.master=self.home/'userdata';self.master.mkdir()
        for p,n in m.FILES.items():
            target=self.home/p;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(fixture(n))
        (self.home/m.SKIN/'addon.xml').write_text('<addon version="3.7.3"/>')
        self.guard=lambda:None
    def test_exact_conditions(self):
        for n in m.FILES.values():
            raw=fixture(n);result=m.replacement(raw,n)
            self.assertEqual(result.count(b'RunPlugin('),1);self.assertEqual(result.count(b'PlayMedia('),1)
            self.assertEqual(result.count(b'String.IsEqual(System.ProfileName,Ross)'),2)
            self.assertEqual(result.count(m.PREFIX.encode()),2)
            self.assertEqual(result.count(b'+ !['),1)
            self.assertIn(b'Container.Update(',result)
    def test_unrecognised(self):
        with self.assertRaises(ValueError):m.replacement(b'<includes/>','53')
    def test_duplicate(self):
        raw=fixture('53');line=next(x for x in raw.splitlines() if b'PlayMedia' in x)
        with self.assertRaises(ValueError):m.replacement(raw.replace(line,line+b'\n'+line),'53')
    def test_already_patched(self):
        with self.assertRaises(ValueError):m.replacement(m.replacement(fixture('53'),'53'),'53')
    def test_roundtrip(self):
        plan=m.preview(self.home,self.guard); cp=m.apply(self.home,self.master,self.guard,plan);self.assertTrue(cp.is_file())
        for p,raw in plan[1].items():self.assertEqual((self.home/p).read_bytes(),raw)
        m.restore(self.home,self.master,self.guard)
        for p,raw in plan[0].items():self.assertEqual((self.home/p).read_bytes(),raw)
    def test_changed_after_preview(self):
        plan=m.preview(self.home,self.guard);p=next(iter(m.FILES));(self.home/p).write_bytes(plan[0][p]+b'\n')
        with self.assertRaises(ValueError):m.apply(self.home,self.master,self.guard,plan)
        for p in list(m.FILES)[1:]:self.assertEqual((self.home/p).read_bytes(),plan[0][p])
    def test_wrong_version(self):
        (self.home/m.SKIN/'addon.xml').write_text('<addon version="3.8.0"/>')
        with self.assertRaises(ValueError):m.preview(self.home,self.guard)
    def test_restore_refuses_unrelated_change(self):
        plan=m.preview(self.home,self.guard);m.apply(self.home,self.master,self.guard,plan)
        p=next(iter(m.FILES));(self.home/p).write_bytes(plan[1][p]+b'\n')
        with self.assertRaises(ValueError):m.restore(self.home,self.master,self.guard)
        for p in list(m.FILES)[1:]:self.assertEqual((self.home/p).read_bytes(),plan[1][p])
    def test_guard_failure(self):
        def guard():raise ValueError('wrong active profile')
        with self.assertRaises(ValueError):m.preview(self.home,guard)
    def test_crlf(self):
        raw=fixture('53').replace(b'\n',b'\r\n');result=m.replacement(raw,'53');self.assertNotIn(b'\n',result.replace(b'\r\n',b''))
if __name__=='__main__':unittest.main()
