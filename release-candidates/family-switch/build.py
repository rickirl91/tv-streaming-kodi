"""Reproducible candidate ZIPs; verifies the accepted rollback binaries."""
from pathlib import Path
import ast,hashlib,zipfile,xml.etree.ElementTree as ET
HERE=Path(__file__).resolve().parent
BASE=HERE.parents[1]
IDS=('script.tvstreaming.switchselector','script.tvstreaming.switchroute')
OLD_SHA=('e4379469e5770152a64d4e0da81816fd8c190ee16a36ac0cba15881185e28bd5','89aec91eb9746502c2b0d42bbaf95d550e240615fecec51fcf792f1059b38b66')
def build():
    out=HERE/'build';out.mkdir(exist_ok=True)
    for aid,sha in zip(IDS,OLD_SHA):
        old=BASE/(aid+'-0.1.6.zip')
        if not old.exists():old=HERE/'original'/old.name
        assert hashlib.sha256(old.read_bytes()).hexdigest()==sha
        files={str(p.relative_to(HERE)):p.read_bytes() for p in (HERE/aid).rglob('*') if p.is_file() and p.suffix in ('.xml','.py')}
        with zipfile.ZipFile(old) as z:
            prev={n:z.read(n) for n in z.namelist() if not n.endswith('/')}
        assert set(prev)<=set(files)
        assert all(files[n]==b for n,b in prev.items() if not n.endswith(('/default.py','/addon.xml','/Custom_1196_PetersSwitch.xml')))
        for n,b in files.items():
            if n.endswith('.py'):ast.parse(b,filename=n)
            else:ET.fromstring(b)
        if aid.endswith('switchselector'):
            name=aid+'/resources/Custom_1196_PetersSwitch.xml'
            assert files[aid+'/resources/rollback-0.1.6.xml']==prev[name]
        dest=out/(aid+'-0.1.7.zip')
        with zipfile.ZipFile(dest,'w',zipfile.ZIP_DEFLATED) as z:
            for n,b in sorted(files.items()):
                info=zipfile.ZipInfo(n,date_time=(2026,12,19,0,0,0));info.compress_type=zipfile.ZIP_DEFLATED;z.writestr(info,b)
        with zipfile.ZipFile(dest) as z:assert z.testzip() is None
        print(dest.name,hashlib.sha256(dest.read_bytes()).hexdigest())
if __name__=='__main__':build()
