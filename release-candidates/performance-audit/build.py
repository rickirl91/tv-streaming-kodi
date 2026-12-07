from pathlib import Path
import zipfile,ast,xml.etree.ElementTree as ET,hashlib
root=Path(__file__).parent
name='script.tvstreaming.performanceaudit'
out=root/'build'/(name+'-0.1.3.zip');out.parent.mkdir(exist_ok=True)
with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED) as z:
 for file in ('addon.xml','audit.py','default.py','recency_audit.py','recency_patch.py','repair.py','profile_audit.py','upstream.sha256'):
  data=(hashlib.sha256((root.parent/'cw-recency-6227/upstream-list-fixture.txt').read_bytes()).hexdigest()+'\n').encode() if file=='upstream.sha256' else (root/file).read_bytes()
  if file.endswith('.py'):ast.parse(data)
  elif file.endswith('.xml'):assert ET.fromstring(data).get('id')==name
  info=zipfile.ZipInfo(name+'/'+file,(2026,12,7,0,0,0))
  z.writestr(info,data,compress_type=zipfile.ZIP_DEFLATED)
with zipfile.ZipFile(out) as z:assert z.testzip() is None
print(out.name,hashlib.sha256(out.read_bytes()).hexdigest())
