import zipfile, ast, xml.etree.ElementTree as ET
from pathlib import Path
name='script.tvstreaming.startuphandover'
with zipfile.ZipFile(name+'-0.1.6.zip') as z:
    files={p:z.read(p) for p in z.namelist() if not p.endswith('/')}
p=name+'/default.py'
s=files[p].decode()
def rep(a,b):
    global s
    assert s.count(a)==1,a
    s=s.replace(a,b)
rep("PROFILES=('Cricky','Ricky')","PROFILES=('Cricky','Ricky','Christine','Guest')")
rep("def render(raw,slots):","def render(raw,slots,profiles=PROFILES):")
rep("require(set(slots)==set(PROFILES),'Invalid profile set')","require(set(slots)==set(profiles),'Invalid profile set')")
rep("for name in PROFILES:\n        ws=slots[name]","for name in profiles:\n        ws=slots[name]")
# Existing checkpoint must be restored using 0.1.6 before upgrading.
rep("def checkpoint(m):return beneath(m,'addon_data/'+ID+'/checkpoint-3.7.3')","def checkpoint(m):return beneath(m,'addon_data/'+ID+'/checkpoint-3.7.3-adults')")
# Do not assume every adult has Reality TV enabled.
rep("require(len(out)>=2 and sum(r.get('label')=='Reality TV' and w in out for r,w in zip(rows,ids))==1,'Expected enabled adult navigation not found')","require(len(out)>=2,'Expected enabled adult navigation not found')")
s=s.replace('Startup Handover 0.1.6','Startup Handover 0.1.7').replace('only for Cricky and Ricky','only for the four adult profiles')
ast.parse(s)
files[p]=s.encode()
p=name+'/addon.xml'
s=files[p].decode()
assert 'version="0.1.6"' in s
files[p]=s.replace('version="0.1.6"','version="0.1.7"',1).encode()
ET.fromstring(files[p])
# Exercise pure rendering against stock-shaped fixture, without Kodi imports.
tree=ast.parse(files[name+'/default.py'])
nodes=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in ('require','render','slots_from_rows')]
import json
ns={'json':json,'PROFILES':('Cricky','Ricky','Christine','Guest'),'WINDOWS':('1101','1102','1103','1104','1106','1107','1108','1109'),'WAIT':'System.HasVisibleModalDialog||{301Updating}!=||{501Updating}!='}
exec(compile(ast.Module(body=nodes,type_ignores=[]),'fixture','exec'),ns)
raw=json.dumps({'infolabels':{'Hub'+w+'Enabled':'$VAR[Label_Hub_Enabled_'+w+']' for w in ns['WINDOWS']},'values':{},'actions':[{'rules':[ns['WAIT'],'System.HasAlarm(SplashTimeOut)','!Skin.HasSetting(Startup.DisableWaitForLoad)'],'value':['sleep=0.5','route=run_executebuiltin=special://skin/shortcuts/skinvariables-splash.json&use_rules=True']}]})
slots={n:('1101','1102') for n in ns['PROFILES']}
out=json.loads(ns['render'](raw,slots))
assert len(out['values']['PetersMenuIncomplete'])==5
assert 'System.HasAlarm(SplashTimeOut)' in out['actions'][0]['rules']
assert 'sleep=0.5' in out['actions'][0]['value']
assert all(n in str(out['values']) for n in ns['PROFILES'])
assert not any(n in str(out['values']) for n in ('Ross','Ria'))
print('PASS four adult readiness rules, native timeout, child exclusion')
Path('candidate').mkdir(exist_ok=True)
with zipfile.ZipFile('candidate/'+name+'-0.1.7.zip','w',zipfile.ZIP_DEFLATED) as z:
    for p,b in sorted(files.items()):z.writestr(p,b)
with zipfile.ZipFile('candidate/'+name+'-0.1.7.zip') as z:assert z.testzip() is None
