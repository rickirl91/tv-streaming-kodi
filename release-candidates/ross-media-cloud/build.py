"""Build from the exact published, accepted recovery ZIP. Never publish or deploy."""
from pathlib import Path
import hashlib,zipfile,ast,xml.etree.ElementTree as ET
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
BASE=ROOT/'plugin.video.tvstreaming.curated-0.5.41~rc1.zip'
SHA='7afe8dbc8a73016c8bbb9f9b41d6e85b24f6f3b9929a50183ecf22515f7c82b4'
PREFIX='plugin.video.tvstreaming.curated/'
OUTPUT=HERE/'build'/'plugin.video.tvstreaming.curated-0.5.45~rc1.zip'

def build(base=BASE,output=OUTPUT):
    if hashlib.sha256(base.read_bytes()).hexdigest()!=SHA:raise ValueError('Wrong recovery release')
    with zipfile.ZipFile(base) as z:
        if z.testzip() is not None:raise ValueError('Corrupt recovery release')
        entries={n:z.read(n) for n in z.namelist()}
    original=dict(entries)
    path=PREFIX+'default.py';s=entries[path].decode('utf-8')
    old=" mode=D.select('Ross parent setup',['Recover expired catalogue','Existing setup tools'])\n if mode<0:return\n"
    new=""" mode=D.select('Ross parent setup',['Recover expired catalogue','Existing setup tools','Compare cloud catalogue (read-only)','Supervised local media source proof','Import full cloud catalogue (parent review)'])
 if mode<0:return
 if mode==4:
  if st.low_memory(memory()):D.ok('Ross cloud import','Memory pressure. Restart Kodi before importing.');return
  import ross_media_adopt
  monitor=xbmc.Monitor()
  ross_media_adopt.parent_adopt(r,guard,D,xbmcgui,lambda:monitor.abortRequested() or st.low_memory(memory()))
  return
 if mode==3:
  if st.low_memory(memory()):D.ok('Ross source proof','Memory pressure. Restart Kodi before testing.');return
  import ross_media_source_proof
  ross_media_source_proof.parent_proof(r,master,guard,D,xbmcgui)
  return
 if mode==2:
  if st.low_memory(memory()):D.ok('Ross cloud shadow','Memory pressure. Restart Kodi before comparing.');return
  import ross_media_cloud
  ross_media_cloud.parent_probe(r,master,guard,D,xbmcgui)
  return
"""
    if s.count(old)!=1:raise ValueError('Unexpected recovery setup source')
    entries[path]=s.replace(old,new).encode('utf-8')
    path=PREFIX+'addon.xml';root=ET.fromstring(entries[path]);assert root.get('version')=='0.5.41~rc1';root.set('version','0.5.45~rc1');entries[path]=ET.tostring(root,encoding='utf-8',xml_declaration=True)
    for name in ('ross_media_cloud.py','ross_media_sync.py','ross_media_source_proof.py','ross_media_adopt.py'):
        entries[PREFIX+name]=(HERE/'overlay'/name).read_bytes()
    fixture=(HERE/'fixture'/'source-test.mp4').read_bytes()
    if hashlib.sha256(fixture).hexdigest()!='284ec90559702de734e8c72620350e1d0003bc44c5ae215f341188827570e736':raise ValueError('Wrong synthetic test fixture')
    entries[PREFIX+'resources/media/source-test.mp4']=fixture
    # Explicitly ensure all original playback, watchdog, catalogue, UI and recovery code is unchanged except parent menu.
    assert {k for k in original if original[k]!=entries[k]}=={PREFIX+'default.py',PREFIX+'addon.xml'}
    assert set(entries)-set(original)=={PREFIX+'ross_media_cloud.py',PREFIX+'ross_media_sync.py',PREFIX+'ross_media_source_proof.py',PREFIX+'ross_media_adopt.py',PREFIX+'resources/media/source-test.mp4'}
    for name,value in entries.items():
        if name.endswith('.py'):ast.parse(value,filename=name)
        if name.endswith('.xml'):ET.fromstring(value)
    output.parent.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(output,'w',zipfile.ZIP_DEFLATED) as z:
        for n,v in sorted(entries.items()):
            info=zipfile.ZipInfo(n,date_time=(2026,12,19,0,0,0));info.compress_type=zipfile.ZIP_DEFLATED;z.writestr(info,v)
    with zipfile.ZipFile(output) as z:assert z.testzip() is None
    print(output.name,hashlib.sha256(output.read_bytes()).hexdigest())
    return output
if __name__=='__main__':build()
