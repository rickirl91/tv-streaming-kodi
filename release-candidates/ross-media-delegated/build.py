"""Reproducible, manual-only supervised monitoring candidate from verified 0.5.52."""
import ast, hashlib, zipfile, xml.etree.ElementTree as ET
from pathlib import Path
HERE=Path(__file__).resolve().parent
BASE=HERE.parents[1]/'plugin.video.tvstreaming.curated-0.5.52~rc1.zip'
BASE_SHA='6d2b96b33b2d91d7a61fb61988da754706f037c5fb3b53785a4a09cf3d3ef9b3'
PREFIX='plugin.video.tvstreaming.curated/'
OUTPUT=HERE/'build'/'plugin.video.tvstreaming.curated-0.5.53~rc1.zip'
def build(base=BASE,output=OUTPUT):
    if hashlib.sha256(base.read_bytes()).hexdigest()!=BASE_SHA:raise ValueError('Wrong baseline ZIP')
    with zipfile.ZipFile(base) as z:
        assert z.testzip() is None
        entries={n:z.read(n) for n in z.namelist()}
    old=dict(entries)
    p=PREFIX+'ross_catalogue_playback.py'
    entries[p]=(HERE/'ross_catalogue_playback.py').read_bytes()
    p=PREFIX+'addon.xml'
    root=ET.fromstring(entries[p]);assert root.get('version')=='0.5.52~rc1'
    root.set('version','0.5.53~rc1');entries[p]=ET.tostring(root,encoding='utf-8',xml_declaration=True)
    assert {k for k in old if old[k]!=entries[k]}=={PREFIX+'ross_catalogue_playback.py',PREFIX+'addon.xml'}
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

