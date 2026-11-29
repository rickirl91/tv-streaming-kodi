import importlib.util
from pathlib import Path
from xml.etree import ElementTree as ET
import tempfile
import json
import unittest
ROOT=Path(__file__).resolve().parents[1]
SRC=ROOT/'release-candidates/miamisearch-0.1.3'
spec=importlib.util.spec_from_file_location('core',SRC/'core.py')
core=importlib.util.module_from_spec(spec)
spec.loader.exec_module(core)
def item(t,i):
    return {'type':'tvshow' if t=='tv' else 'movie','filetype':'directory' if t=='tv' else 'file','file':f'plugin://plugin.video.themoviedb.helper/?info={"seasons" if t=="tv" else "play"}&tmdb_type={t}&tmdb_id={i}','label':str(i),'art':{'poster':'p','fanart':'f','fanart10':'ignored'}}
class Miami(unittest.TestCase):
    def test_split_order(self):
        a,b,c=item('tv',1),item('movie',2),item('tv',3)
        out=core.split([a,b,c,a])
        self.assertEqual([x['file'] for x in out['tv']],[a['file'],c['file']])
        self.assertEqual([x['file'] for x in out['movie']],[b['file']])
        self.assertNotIn('fanart10',out['tv'][0]['art'])
    def test_reject_invalid(self):
        a=item('tv',1);a['file']=a['file'].replace('plugin.video.themoviedb.helper','other')
        self.assertEqual(core.split([a,{},None]),{'tv':[],'movie':[]})
    def test_empty(self):
        self.assertEqual(core.split([item('movie',2)])['tv'],[])
    def test_token(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'snapshot.json';token='a'*32
            core.atomic_write(p,json.dumps({'token':token,'rows':core.split([item('tv',1)])}).encode())
            self.assertEqual(len(core.read_row(p,token,'tv')),1)
            self.assertEqual(core.read_row(p,'b'*32,'tv'),[])
            self.assertEqual(core.read_row(p,token,'movie'),[])
    def test_xml(self):
        tree=ET.parse(SRC/core.WINDOW)
        self.assertEqual(tree.getroot().get('id'),'1196')
        self.assertEqual([n.get('id') for n in tree.findall('.//control[@type="list"]')],['9001','9002'])
        self.assertEqual(len(tree.findall('.//content')),2)
        self.assertNotIn('run_multisearch',(SRC/core.WINDOW).read_text())
    def test_controller_navigation(self):
        tree=ET.parse(SRC/core.WINDOW)
        tv=tree.find('.//control[@id="9001"]')
        movies=tree.find('.//control[@id="9002"]')
        self.assertEqual(tv.find('onup').text,'9004')
        self.assertEqual(movies.find('ondown').text,'9002')
        self.assertTrue(any(x.text=='9002' for x in tv.findall('ondown')))
    def test_upgrade(self):
        old=(SRC/'legacy-0.1.2.xml').read_bytes()
        self.assertEqual(old,(ROOT/'release-candidates/miamisearch-0.1.2'/core.WINDOW).read_bytes())
        new=(SRC/core.WINDOW).read_bytes()
        self.assertEqual(core.window_state(old,new,old),'legacy')
        self.assertEqual(core.window_state(new,new,old),'current')
        self.assertEqual(core.window_state(None,new,old),'absent')
        with self.assertRaises(ValueError):core.window_state(b'unknown',new,old)
    def test_native_dimensions(self):
        tree=ET.parse(SRC/core.WINDOW)
        for row in tree.findall('.//control[@type="list"]'):
            self.assertEqual(row.find('itemlayout').get('width'),'view_poster_itemlayout_w')
            self.assertEqual(row.find('itemlayout').get('height'),'view_poster_itemlayout_h')
        self.assertEqual(len(tree.findall('.//include[@content="Info_Panel"]')),2)
    def test_native_fanart_masks(self):
        data=(SRC/core.WINDOW).read_text()
        self.assertNotIn('diffuse="diffuse/flixart_reflect.png"',data)
        for size in ('1280x720','1440x810','1600x900'):
            self.assertIn('special://skin/extras/diffuse/flixart/'+size+'/flixart_reflect.png',data)
        self.assertIn('effect="fade" start="100" end="0" time="180" condition="Control.HasFocus(9002)"',data)
    def test_metadata(self):
        a=item('tv',1)
        a.update(year=2018,mpaa='TV-MA',season=5,genre=['Crime','Drama'])
        row=core.split([a])['tv'][0]
        self.assertEqual(core.metadata(row),'2018  •  TV-MA  •  5 seasons  •  Crime / Drama')
        self.assertEqual(core.metadata(item('movie',2)),'')
        self.assertNotIn('seasons',core.metadata(dict(item('movie',2),season=5)))
    def test_query_button(self):
        tree=ET.parse(SRC/core.WINDOW)
        q=tree.find('.//control[@id="9004"]')
        self.assertEqual(q.find('onclick').text,'RunScript(script.tvstreaming.miamisearchlauncher,search)')
        self.assertEqual(q.find('onright').text,'9003')
        self.assertEqual(tree.find('.//control[@id="9003"]/onleft').text,'9004')
        self.assertEqual(len(tree.findall('.//label[.="$INFO[Container(9001).ListItem.Property(TVStreaming.Miami.Meta)]"]')),1)
    def test_compile(self):
        for p in SRC.glob('*.py'):compile(p.read_bytes(),str(p),'exec')
        manifest=ET.parse(SRC/'addon.xml')
        self.assertFalse(any(x.get('point')=='xbmc.service' for x in manifest.findall('extension')))
    def test_limit(self):
        self.assertEqual(len(core.split([item('movie',i) for i in range(150)])['movie']),100)
if __name__=='__main__':unittest.main()
