import zipfile, hashlib, re, ast, xml.etree.ElementTree as ET
from pathlib import Path
OLD='edd9313af67ed43577800a30f75b4ce9d98be94d0d13748b8ef596b83d85140d'
def replace(s,a,b,n=1):
    assert s.count(a)==n,(a,s.count(a))
    return s.replace(a,b)
def load(name):
    with zipfile.ZipFile('script.tvstreaming.'+name+'-0.1.5.zip') as z:
        assert z.testzip() is None
        return {p:z.read(p) for p in z.namelist() if not p.endswith('/')}
def edit(d,p,fn):
    d[p]=fn(d[p].decode()).encode()
def save(name,d):
    for p,v in d.items():
        if p.endswith('.py'):ast.parse(v)
        if p.endswith('.xml'):ET.fromstring(v)
    out=Path('candidate');out.mkdir(exist_ok=True)
    p=out/('script.tvstreaming.'+name+'-0.1.6.zip')
    with zipfile.ZipFile(p,'w',zipfile.ZIP_DEFLATED) as z:
        for k,v in sorted(d.items()):z.writestr(k,v)
    with zipfile.ZipFile(p) as z:assert z.testzip() is None
    print(p,hashlib.sha256(p.read_bytes()).hexdigest())
s=load('switchselector')
p='script.tvstreaming.switchselector/'
x=p+'resources/Custom_1196_PetersSwitch.xml'
assert hashlib.sha256(s[x]).hexdigest()==OLD
guard='String.IsEqual(System.ProfileName,Cricky)'
newguard='[String.IsEqual(System.ProfileName,Cricky) | String.IsEqual(System.ProfileName,Ricky) | String.IsEqual(System.ProfileName,Christine) | String.IsEqual(System.ProfileName,Guest)] + String.IsEqual(System.ProfileName,Window(Home).Property(PetersPlus.SwitchNative.Origin))'
def xml(t):
    t=replace(t,guard,newguard,7)
    t=t.replace('Ready),0.1.5','Ready),0.1.6')
    t=replace(t,'<onunload>ClearProperty(PetersPlus.SwitchNative.Ready,Home)</onunload>','<onunload>ClearProperty(PetersPlus.SwitchNative.Ready,Home)</onunload>\n  <onunload>ClearProperty(PetersPlus.SwitchNative.Origin,Home)</onunload>')
    t=replace(t,'>ReplaceWindow(Home)</onclick>','>LoadProfile(Cricky,prompt)</onclick>',2) if False else t
    # Current-profile button returns Home; all other adult destinations prompt.
    root=ET.fromstring(t)
    for c in root.iter('control'):
        for a in list(c.findall('onclick')):
            action=a.text or ''
            if action.startswith('LoadProfile(') or (action=='ReplaceWindow(Home)' and a.get('condition')):
                dest=action.split('(')[1].split(',')[0] if action.startswith('LoadProfile(') else 'Cricky'
                cond=a.get('condition')
                a.text='LoadProfile('+dest+',prompt)'
                a.set('condition',cond+' + !String.IsEqual(System.ProfileName,'+dest+')')
                ET.SubElement(c,'onclick',{'condition':cond+' + String.IsEqual(System.ProfileName,'+dest+')'}).text='ReplaceWindow(Home)'
    return ET.tostring(root,encoding='unicode')
edit(s,x,xml)
sha=hashlib.sha256(s[x]).hexdigest()
def selector(t):
    t=replace(t,"if before[0] != 'Cricky':","if before[0] not in ADULTS:")
    t=replace(t,OLD,sha)
    t=replace(t,"home.setProperty(NATIVE_READY, '0.1.5')","home.setProperty('PetersPlus.SwitchNative.Origin', before[0])\n    home.setProperty(NATIVE_READY, '0.1.6')")
    return t.replace('Selector 0.1.5','Selector 0.1.6')
edit(s,p+'default.py',selector)
edit(s,p+'addon.xml',lambda t:replace(t,'version="0.1.5"','version="0.1.6"'))
r=load('switchroute');p='script.tvstreaming.switchroute/'
def route(t):
    t=replace(t,"NATIVE_SHA='"+OLD+"'","NATIVE_SHA='"+sha+"'\nNATIVE_015_SHA='"+OLD+"'")
    t=replace(t,'NATIVE_SHA,NATIVE_OLD_SHA','NATIVE_SHA,NATIVE_015_SHA,NATIVE_OLD_SHA')
    t=replace(t,"'0.1.4','0.1.5')","'0.1.4','0.1.5','0.1.6')")
    t=replace(t,"getAddonInfo('version')!='0.1.5'","getAddonInfo('version')!='0.1.6'")
    return t.replace('Switch Selector 0.1.5 first','Switch Selector 0.1.6 first').replace('through 0.1.5','through 0.1.6').replace('Switch Route 0.1.5','Switch Route 0.1.6')
edit(r,p+'default.py',route)
edit(r,p+'addon.xml',lambda t:replace(t,'version="0.1.5"','version="0.1.6"'))
save('switchselector',s);save('switchroute',r)
