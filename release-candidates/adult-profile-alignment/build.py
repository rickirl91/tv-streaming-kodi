from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
import hashlib
root=Path(__file__).resolve().parent
addon=root/'script.tvstreaming.configmanager'
out=root/'build'/'script.tvstreaming.configmanager-0.1.4.zip'
out.parent.mkdir(exist_ok=True)
with ZipFile(out,'w',ZIP_DEFLATED) as z:
    for p in sorted(addon.iterdir()):
        if p.suffix in ('.py','.xml'):
            z.write(p,p.relative_to(root))
with ZipFile(out) as z:
    assert z.testzip() is None
print(out.name,hashlib.sha256(out.read_bytes()).hexdigest())
