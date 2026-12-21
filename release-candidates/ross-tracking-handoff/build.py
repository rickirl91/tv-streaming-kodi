"""Reproducible manual metadata handoff candidate from verified 0.5.56."""
import ast,hashlib,zipfile,xml.etree.ElementTree as ET
from pathlib import Path
HERE=Path(__file__).resolve().parent
BASE=HERE.parents[1]/'plugin.video.tvstreaming.curated-0.5.56~rc1.zip'
if not BASE.exists():BASE=HERE.parent/'base.zip'
BASE_SHA='6605ddf7acbc241144ac5e5923f57d89e33d5b993cb78c094f94fa34ecfeacc4'
PREFIX='plugin.video.tvstreaming.curated/'
OUTPUT=HERE/'build'/'plugin.video.tvstreaming.curated-0.5.57~rc1.zip'
CHANGES=('ross_catalogue_playback.py',)
ADDED=('ross_tracking_handoff.py',)
def build(base=BASE,output=OUTPUT):
    if hashlib.sha256(base.read_bytes()).hexdigest()!=BASE_SHA:raise ValueError('Wrong baseline ZIP')
    with zipfile.ZipFile(base) as z:
        assert z.testzip() is None
        entries={n:z.read(n) for n in z.namelist()}
    old=dict(entries)
    for name in ('ross_catalogue_playback.py','ross_tracking_handoff.py'):
        entries[PREFIX+name]=(HERE/name).read_bytes()
    p=PREFIX+'addon.xml'
    root=ET.fromstring(entries[p]);assert root.get('version')=='0.5.56~rc1'
    root.set('version','0.5.57~rc1');entries[p]=ET.tostring(root,encoding='utf-8',xml_declaration=True)
    assert {k for k in old if old[k]!=entries[k]}=={PREFIX+'ross_catalogue_playback.py',p}
    assert set(entries)-set(old)=={PREFIX+'ross_tracking_handoff.py'}
    for n,v in entries.items():
        if n.endswith('.py'):ast.parse(v,filename=n)
        if n.endswith('.xml'):ET.fromstring(v)
    output.parent.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(output,'w',zipfile.ZIP_DEFLATED) as z:
        for n,v in sorted(entries.items()):
            info=zipfile.ZipInfo(n,date_time=(2026,12,19,0,0,0));info.compress_type=zipfile.ZIP_DEFLATED;z.writestr(info,v)
    with zipfile.ZipFile(output) as z:assert z.testzip() is None
    print(output.name,hashlib.sha256(output.read_bytes()).hexdigest())
    return output
if __name__=='__main__':build()
