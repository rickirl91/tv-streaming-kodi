from pathlib import Path
import hashlib,zipfile,ast,xml.etree.ElementTree as ET
HERE=Path(__file__).resolve().parent
BASE=HERE.parent/'base.zip'
if not BASE.exists():BASE=HERE.parents[1]/'plugin.video.tvstreaming.curated-0.5.62~rc1.zip'
PREFIX='plugin.video.tvstreaming.curated/'
OUTPUT=HERE/'build'/'plugin.video.tvstreaming.curated-0.5.63~rc1.zip'
CHANGES=('default.py',)
ADDED=('ross_af3_click.py',)
def build():
    assert hashlib.sha256(BASE.read_bytes()).hexdigest()=='132a20df0c0599e7d6df5d3f188678f517bf194aa0b6f4324d725eb922339514'
    with zipfile.ZipFile(BASE) as z:entries={n:z.read(n) for n in z.namelist()}
    old=dict(entries)
    for name in ('default.py','ross_af3_click.py'):entries[PREFIX+name]=(HERE/name).read_bytes()
    root=ET.fromstring(entries[PREFIX+'addon.xml']);assert root.get('version')=='0.5.62~rc1';root.set('version','0.5.63~rc1');entries[PREFIX+'addon.xml']=ET.tostring(root,encoding='utf-8',xml_declaration=True)
    assert {n for n in old if old[n]!=entries[n]}=={PREFIX+'default.py',PREFIX+'addon.xml'}
    assert set(entries)-set(old)=={PREFIX+'ross_af3_click.py'}
    for n,v in entries.items():
        if n.endswith('.py'):ast.parse(v,filename=n)
        elif n.endswith('.xml'):ET.fromstring(v)
    out=OUTPUT;out.parent.mkdir(exist_ok=True)
    with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED) as z:
        for n,v in sorted(entries.items()):
            i=zipfile.ZipInfo(n,date_time=(2026,12,22,0,0,0));i.compress_type=zipfile.ZIP_DEFLATED;z.writestr(i,v)
    with zipfile.ZipFile(out) as z:assert z.testzip() is None
    print(out.name,hashlib.sha256(out.read_bytes()).hexdigest())
    return out
if __name__=='__main__':build()
