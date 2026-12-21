from pathlib import Path
import ast,zipfile,hashlib,xml.etree.ElementTree as ET
HERE=Path(__file__).resolve().parent
BASE=HERE.parent/'petflix058/build/plugin.video.tvstreaming.curated-0.5.58~rc1.zip'
if not BASE.exists():BASE=HERE.parents[1]/'plugin.video.tvstreaming.curated-0.5.58~rc1.zip'
SHA='f974c4e2e7ca7b16abb92671a543a9e86e0395999a45435956a39f7f2494a5da'
PREFIX='plugin.video.tvstreaming.curated/'
OUTPUT=HERE/'build'/'plugin.video.tvstreaming.curated-0.5.59~rc1.zip'
CHANGES=('ross_catalogue_playback.py','directory.py','default.py')
ADDED=('ross_identity_report.py',)
def build():
    assert hashlib.sha256(BASE.read_bytes()).hexdigest()==SHA
    with zipfile.ZipFile(BASE) as z:e={n:z.read(n) for n in z.namelist()}
    old=dict(e)
    for p in (HERE/'curated').glob('*.py'):e[PREFIX+p.name]=p.read_bytes()
    root=ET.fromstring(e[PREFIX+'addon.xml']);assert root.get('version')=='0.5.58~rc1'
    root.set('version','0.5.59~rc1');e[PREFIX+'addon.xml']=ET.tostring(root,encoding='utf-8',xml_declaration=True)
    assert {k for k in old if old[k]!=e[k]}=={PREFIX+x for x in (*CHANGES,'addon.xml')}
    assert set(e)-set(old)=={PREFIX+x for x in ADDED}
    for k,v in e.items():
        if k.endswith('.py'):ast.parse(v,filename=k)
        elif k.endswith('.xml'):ET.fromstring(v)
    OUTPUT.parent.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(OUTPUT,'w',zipfile.ZIP_DEFLATED) as z:
        for n,v in sorted(e.items()):
            info=zipfile.ZipInfo(n,date_time=(2026,12,21,0,0,0));info.compress_type=zipfile.ZIP_DEFLATED;z.writestr(info,v)
    with zipfile.ZipFile(OUTPUT) as z:assert z.testzip() is None
    print(OUTPUT.name,hashlib.sha256(OUTPUT.read_bytes()).hexdigest())
    return OUTPUT
if __name__=='__main__':build()
