import ast,unittest
from pathlib import Path
class Test(unittest.TestCase):
 def setUp(self):
  tree=ast.parse((Path(__file__).parent/'curated/directory.py').read_text())
  self.main=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='main')
 def test_root_only(self):
  root=[n for n in ast.walk(self.main) if isinstance(n,ast.If) and "Inspect last playback identity" in ast.unparse(n) and ast.unparse(n.test)=="query in ('', '?')"]
  self.assertEqual(len(root),1)
  s=ast.unparse(root[0]);self.assertIn("isFolder=True",s);self.assertIn("IsPlayable",s)
 def test_report_scoped(self):
  branch=next(n for n in ast.walk(self.main) if isinstance(n,ast.If) and ast.unparse(n.test)=="query == '?playbackidentity=1'")
  s=ast.unparse(branch);self.assertIn("ross_context() != root",s);self.assertIn("textviewer",s);self.assertNotIn("PlayMedia",s)
if __name__=='__main__':unittest.main()
