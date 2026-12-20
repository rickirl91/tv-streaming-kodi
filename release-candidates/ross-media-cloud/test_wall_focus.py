"""Use the actual packaged Wall methods with a deferred GUI-message panel."""
import ast, tempfile, unittest, zipfile
from pathlib import Path
from types import SimpleNamespace
import build

class Panel:
    def __init__(self,items,index):
        self.items=list(items);self.selected=index;self.messages=[];self.selections=[]
    def getSelectedPosition(self):return self.selected
    def addItems(self,items):self.items.extend(items);self.messages.append(('reset',0))
    def addItem(self,item,index):self.items.insert(index,item);self.messages.append(('reset',0))
    def removeItem(self,index):self.items.pop(index);self.messages.append(('reset',0))
    def selectItem(self,index):self.selections.append(index);self.messages.append(('select',index))
    def size(self):return len(self.items)
    def reset(self):self.items=[];self.messages.append(('reset',0))
    def flush(self):
        for _,value in self.messages:self.selected=value
        self.messages.clear()

class WallFocus(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as d:
            output=build.build(output=Path(d)/build.OUTPUT.name)
            with zipfile.ZipFile(output) as z:tree=ast.parse(z.read(build.PREFIX+'wall.py'))
        wall=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='Wall')
        wall.body=[n for n in wall.body if isinstance(n,ast.FunctionDef) and n.name in ('advance','restore_focus','load')]
        wall.bases=[];cls.tree=ast.Module(body=[wall],type_ignores=[])
    def setup_wall(self,first,last,index,items=None):
        data=[{'key':str(i),'title':str(i)} for i in range(500)] if items is None else items
        panel=Panel(data[first:last],index)
        env={'b':SimpleNamespace(PAGE=40,WINDOW=80,PREFETCH=14),'xbmc':SimpleNamespace(sleep=lambda _:panel.flush())}
        exec(compile(self.tree,'wall.py','exec'),env)
        wall=env['Wall']();wall.items=list(data[first:last]);wall.first=first;wall.last=last;wall.total=len(data)
        wall.grid=panel;wall.busy=False;wall.current=lambda:data
        wall.poster=lambda x:x;wall.status=lambda:None;wall.close=lambda:self.fail('Unexpected wall close')
        return wall,panel,data
    def test_append_restores_focus_even_when_initial_read_matches(self):
        w,p,_=self.setup_wall(0,40,35)
        w.advance(35,1);p.flush()
        self.assertEqual(p.selected,35);self.assertEqual(w.items[p.selected]['key'],'35')
        self.assertEqual(len(w.items),80);self.assertTrue(p.selections)
    def test_forward_trim_preserves_selected_identity(self):
        w,p,_=self.setup_wall(0,80,74)
        w.advance(74,1);p.flush()
        self.assertEqual(w.items[p.selected]['key'],'74')
        self.assertEqual(w.first,40);self.assertEqual(len(w.items),80)
    def test_backward_prepend_trim_preserves_identity(self):
        w,p,_=self.setup_wall(40,120,4)
        w.advance(4,-1);p.flush()
        self.assertEqual(w.items[p.selected]['key'],'44')
        self.assertEqual(w.first,0);self.assertEqual(len(w.items),80)
    def test_changed_catalogue_keeps_selected_title(self):
        w,p,data=self.setup_wall(0,40,35)
        data.pop(0)
        w.advance(35,1);p.flush()
        self.assertEqual(w.items[p.selected]['key'],'35')

if __name__=='__main__':unittest.main()
