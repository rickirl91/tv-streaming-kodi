import zipfile, ast, hashlib, xml.etree.ElementTree as ET
from pathlib import Path
def read(name,path):
    with zipfile.ZipFile(Path('candidate')/('script.tvstreaming.'+name+'-0.1.6.zip')) as z:
        return z.read('script.tvstreaming.'+name+'/'+path)
xml=read('switchselector','resources/Custom_1196_PetersSwitch.xml')
root=ET.fromstring(xml)
adults=('Cricky','Ricky','Christine','Guest')
actions=list(root.iter('onclick'))
for dest in adults:
    matches=[a for a in actions if a.text=='LoadProfile('+dest+',prompt)']
    assert len(matches)==1,dest
    c=matches[0].get('condition','')
    for guard in ('System.HasLocks','System.HasLoginScreen','!System.IsMaster','!Player.Playing','PetersPlus.SwitchNative.Origin','!String.IsEqual(System.ProfileName,'+dest+')'):
        assert guard in c,(dest,guard)
    for origin in adults:assert 'String.IsEqual(System.ProfileName,'+origin+')' in c
    print('PASS native prompted destination',dest)
assert len([a for a in actions if (a.text or '').startswith('LoadProfile(')])==4
assert not any('LoadProfile(Ross' in (a.text or '') or 'LoadProfile(Ria' in (a.text or '') for a in actions)
print('PASS child destinations unchanged')
sha=hashlib.sha256(xml).hexdigest()
for name in ('switchselector','switchroute'):
    code=read(name,'default.py').decode()
    assert sha in code
    ast.parse(code)
    print('PASS matching fingerprint',name)
assert 'ClearProperty(PetersPlus.SwitchNative.Origin,Home)' in [a.text for a in root.findall('onunload')]
print('PASS origin cleared on unload')
