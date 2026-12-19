from pathlib import Path
import ast,hashlib,zipfile,xml.etree.ElementTree as ET
HERE=Path(__file__).resolve().parent
AID='script.tvstreaming.switchroute'
OLD_SHA='ef5f3cb591a66ffff203d637bf3184794cc96957e73867a7d131eb026dd214dd'
VERSION='0.1.10'
def build():
    out=HERE/'build';out.mkdir(exist_ok=True)
    old=HERE.parent/'family-switch-security/installers'/(AID+'-0.1.9.zip')
    assert hashlib.sha256(old.read_bytes()).hexdigest()==OLD_SHA
    files={str(p.relative_to(HERE)):p.read_bytes() for p in (HERE/AID).rglob('*') if p.is_file() and p.suffix in ('.xml','.py')}
    with zipfile.ZipFile(old) as z:
        prev={n:z.read(n) for n in z.namelist() if not n.endswith('/')}
    assert set(prev)==set(files)
    assert all(files[n]==b for n,b in prev.items() if not n.endswith(('/default.py','/addon.xml','/child_repair.py')))
    for n,b in files.items():
        if n.endswith('.py'):ast.parse(b,filename=n)
        else:ET.fromstring(b)
    assert ET.fromstring(files[AID+'/addon.xml']).get('version')==VERSION
    dest=out/(AID+'-'+VERSION+'.zip')
    with zipfile.ZipFile(dest,'w',zipfile.ZIP_DEFLATED) as z:
        for n,b in sorted(files.items()):
            info=zipfile.ZipInfo(n,date_time=(2026,12,19,0,0,0));info.compress_type=zipfile.ZIP_DEFLATED;z.writestr(info,b)
    with zipfile.ZipFile(dest) as z:assert z.testzip() is None
    print(dest.name,hashlib.sha256(dest.read_bytes()).hexdigest())
    return dest
if __name__=='__main__':build()
