from pathlib import Path
import ast,hashlib,zipfile,xml.etree.ElementTree as ET
HERE=Path(__file__).resolve().parent
BASE=HERE.parents[1]
IDS=('script.tvstreaming.switchselector','script.tvstreaming.switchroute')
OLD_SHA=('41bda28614e7b8c841d81d4415832cc2775b128e7f9234990756717b1b21c268','f89c14e612bab3b1d7dd8477c62e320693c4f984de80d7614fd1ea3188dc875f')
def build():
    out=HERE/'build';out.mkdir(exist_ok=True)
    for aid,sha in zip(IDS,OLD_SHA):
        old=HERE.parent/'family-switch-compat/installers'/(aid+'-0.1.8.zip')

        assert hashlib.sha256(old.read_bytes()).hexdigest()==sha
        files={str(p.relative_to(HERE)):p.read_bytes() for p in (HERE/aid).rglob('*') if p.is_file() and p.suffix in ('.xml','.py')}
        with zipfile.ZipFile(old) as z:
            prev={n:z.read(n) for n in z.namelist() if not n.endswith('/')}
        assert set(prev)<=set(files)
        assert all(files[n]==b for n,b in prev.items() if not n.endswith(('/default.py','/addon.xml','/child_gate.py','/compat_preview.py')))
        for n,b in files.items():
            if n.endswith('.py'):ast.parse(b,filename=n)
            else:ET.fromstring(b)
        assert ET.fromstring(files[aid+'/addon.xml']).get('version')=='0.1.9'
        dest=out/(aid+'-0.1.9.zip')
        with zipfile.ZipFile(dest,'w',zipfile.ZIP_DEFLATED) as z:
            for n,b in sorted(files.items()):
                info=zipfile.ZipInfo(n,date_time=(2026,12,19,0,0,0));info.compress_type=zipfile.ZIP_DEFLATED;z.writestr(info,b)
        with zipfile.ZipFile(dest) as z:assert z.testzip() is None
        print(dest.name,hashlib.sha256(dest.read_bytes()).hexdigest())
if __name__=='__main__':build()
