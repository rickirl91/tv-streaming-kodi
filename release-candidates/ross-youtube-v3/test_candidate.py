"""Offline integration fixtures on exact base plus staged overlay."""
import sys, tempfile, types, unittest, zipfile
from pathlib import Path
from build import build, PREFIX
tmp=tempfile.TemporaryDirectory()
with zipfile.ZipFile(build()) as z:z.extractall(tmp.name)
sys.path.insert(0,str(Path(tmp.name)/PREFIX))
core=types.ModuleType('core')
core.ID='plugin.video.tvstreaming.curated';core.URL='plugin://'+core.ID+'/'
core.node=lambda x:x
core.row=lambda label,path:{'label':label,'path':path}
core.read=lambda *a:None
sys.modules['core']=core
import youtube_miami as y
import youtube_dynamic as d
import youtube_channel_pilot as transport
from youtube_scope import scope_for
A='UC'+'a'*22;B='UC'+'b'*22;V='v'*11
def channel(i,placement):return {'channelId':i,'title':i,'placement':placement}
class Fake:
    schema_version=3
    def __init__(self):self.calls=[];self.version=7;self.inject=False
    def __call__(self,action,params=None):
        params=params or {};self.calls.append((action,dict(params)))
        scope=params.get('scope','home')
        if action=='channels':
            rows=[channel(A,'subscribed')]
            if scope=='discover' or self.inject:rows.append(channel(B,'discover'))
            return {'policyVersion':self.version,'scope':scope,'paused':False,'channels':rows}
        return {'policyVersion':self.version,'scope':scope,'videos':[{'id':V,'channel':B if scope=='discover' else A}],'next':{'before':'2026-12-07T10:00:00.000Z','after':V},'complete':False}
class Test(unittest.TestCase):
    def test_scopes_and_rows(self):
        r=Fake();h=y.current_channels(r,'ross',lambda:'ross')
        self.assertEqual(list(h),[A]);self.assertEqual(list(y.current_channels(r,'ross',lambda:'ross','discover')),[A,B])
        rows=d.rows(h,schema=3);self.assertEqual([x['label'] for x in rows],['Your Channels','Latest Videos','Discover',A])
        self.assertTrue(d.valid_rows(rows))
        self.assertTrue(d.valid_rows(d.rows({})))
        r.inject=True
        with self.assertRaises(ValueError):y.current_channels(r,'ross',lambda:'ross')
    def test_versioned_pagination_and_scope(self):
        r=Fake();videos,cursor,_,_=y.fetch_page(r,'ross',lambda:'ross','discover')
        self.assertEqual(videos[0]['channel'],B);self.assertEqual(cursor['version'],'7')
        self.assertEqual(r.calls[-1][1]['scope'],'discover')
        self.assertEqual(r.calls[-1][1]['version'],'7')
        r.version=8
        with self.assertRaises(ValueError):y.fetch_page(r,'ross',lambda:'ross','discover',cursor=cursor)
    def test_home_and_legacy(self):
        r=Fake();videos,_,_,_=y.fetch_page(r,'ross',lambda:'ross','latest')
        self.assertEqual(videos[0]['channel'],A)
        self.assertRaises(ValueError,scope_for,'discover',2)
        legacy={'channels':[{'channelId':A,'title':'old'}]}
        self.assertEqual(list(y.validate_channels(legacy,'ross',lambda:'ross')),[A])
        self.assertRaises(ValueError,y.validate_channels,{'scope':'home','channels':[]},'ross',lambda:'ross')
        self.assertRaises(ValueError,y.validate_channels,{'scope':'home','channels':[]},'ross',lambda:'ross',3,'home')
    def test_100_channels(self):
        ids=['UC'+str(i).zfill(22) for i in range(100)]
        r={'policyVersion':9,'scope':'home','paused':False,'channels':[channel(i,'subscribed') for i in ids]}
        ch=y.validate_channels(r,'ross',lambda:'ross',3,'home')
        self.assertEqual(len(ch),100);self.assertTrue(d.valid_rows(d.rows(ch,schema=3)))
        self.assertRaises(ValueError,y.validate_channels,{'channels':[{'channelId':i} for i in ids]},'ross',lambda:'ross')
    def test_no_v3_playback(self):
        r=Fake()
        self.assertFalse(transport.verify_selection(r,A,V));self.assertEqual(r.calls,[])
        c=transport.client('https://example.invalid','a'*43,opener=object(),schema_version=3)
        self.assertRaises(transport.ReaderDiagnostic,c,'check',{'channel':A,'video':V})
        self.assertRaises(transport.ReaderDiagnostic,c,'uploads',{'channel':A})
        self.assertEqual(y.grid_route('?youtube=discover&view=grid'),('discover',))
if __name__=='__main__':unittest.main()
