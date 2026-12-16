import build
import zipfile, ast, xml.etree.ElementTree as ET
from pathlib import Path
base=build.build()
output=base.with_name('plugin.video.tvstreaming.curated-0.5.41~rc1.zip')
with zipfile.ZipFile(base) as z:
    entries={n:z.read(n) for n in z.namelist()}
prefix=build.PREFIX
name=prefix+'default.py'
s=entries[name].decode()
anchor=" prev=c.read_snapshot(r)\n choice=D.select('Ross setup 0.5.24',"
assert s.count(anchor)==1
s=s.replace(anchor,""" prev=c.read_snapshot(r)
 mode=D.select('Ross parent setup',['Recover expired catalogue','Existing setup tools'])
 if mode<0:return
 if mode==0:
  if not D.yesno('Recover catalogue','Reassess saved title identities in bounded batches? Keep Cricky idle. No layout changes.'):return
  token=cred.load(master,guard) or ask_key(master,guard)
  if not token:return
  import catalogue_recovery
  monitor=xbmc.Monitor()
  p=xbmcgui.DialogProgress();p.create('Ross catalogue recovery','Reassessing saved titles')
  def cancel():
   return p.iscanceled() or monitor.abortRequested() or active()!='cricky' or xbmc.Player().isPlaying() or st.low_memory(memory())
  due_before=sum(1 for t in prev['checked'].values() if int(__import__('time').time())-t>=5*86400)
  already=len(prev['checked'])-due_before
  deferred=set()
  reason=''
  def progress(total,eligible):
   p.update(min(99,(already+total)*100//max(1,len(prev['checked']))),'Fresh assessments '+str(already+total)+' | Eligible '+str(eligible))
  try:
   count=0
   while not cancel():
    n=catalogue_recovery.recover(r,guard,lambda:cat.Client(token,cancel),apply_checked,cancel,lambda t,e:progress(count+t,e),batches=3,deferred=deferred)
    count+=n
    if n==0 or monitor.waitForAbort(20):break
  except Exception as exc:
   reason=type(exc).__name__
   for code in ('401','403','429'):
    if str(exc)=='TMDb request failed (HTTP '+code+'); previous catalogue retained':reason='TMDb HTTP '+code
   count=None
  finally:
   p.close();token=None
  if active()=='cricky' and not monitor.abortRequested():
   D.ok('Ross recovery','Stopped ('+reason+'); completed batches retained. Reopen parent setup to resume.' if count is None else 'Reassessed '+str(count)+' titles this session. Deferred: '+str(len(deferred))+'. Reopen parent setup if further assessments remain.')
  return
 choice=D.select('Ross setup 0.5.24',""")
entries[name]=s.encode()
name=prefix+'addon.xml'
root=ET.fromstring(entries[name]);root.set('version','0.5.41~rc1')
entries[name]=ET.tostring(root,encoding='utf-8',xml_declaration=True)
for n,v in entries.items():
    if n.endswith('.py'):ast.parse(v,filename=n)
    if n.endswith('.xml'):ET.fromstring(v)
with zipfile.ZipFile(output,'w',zipfile.ZIP_DEFLATED) as z:
    for n,v in sorted(entries.items()):z.writestr(n,v)
with zipfile.ZipFile(output) as z:assert z.testzip() is None
print(output)
