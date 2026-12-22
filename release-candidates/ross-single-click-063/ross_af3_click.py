"""Parent-controlled, reversible routing repair for AF3 combined episode rows.
No player, provider, catalogue, or playback authorization changes.
"""
from pathlib import Path
import xml.etree.ElementTree as ET
import transaction as tx

SKIN = 'addons/skin.arctic.fuse.3/'
VERSION = '3.7.3'
FILES = {SKIN+'1080i/Includes_Views_Combined.xml':'53',
         SKIN+'1080i/Includes_Views_Combined_Wall.xml':'56'}
PREFIX = 'plugin://plugin.video.tvstreaming.curated/?catalogueplay=tv%3A'

def replacement(raw, number):
    if len(raw)>2_000_000: raise ValueError('Skin XML exceeds review limit')
    root=ET.fromstring(raw)
    if root.tag!='includes': raise ValueError('Unexpected skin XML')
    item='Container('+number+'$PARAM[id]).ListItem.'
    old='<onclick condition="!'+item+'IsFolder">PlayMedia($ESCINFO['+item+'FileNameAndPath])</onclick>'
    scope='String.IsEqual(System.ProfileName,Ross) + String.StartsWith('+item+'FileNameAndPath,'+PREFIX+')'
    action='<onclick condition="!'+item+'IsFolder + ['+scope+']">RunPlugin($ESCINFO['+item+'FileNameAndPath])</onclick>'
    normal='<onclick condition="!'+item+'IsFolder + !['+scope+']">PlayMedia($ESCINFO['+item+'FileNameAndPath])</onclick>'
    old=old.encode(); action=action.encode(); normal=normal.encode()
    if raw.count(old)!=1 or action in raw or normal in raw: raise ValueError('AF3 click anchor not uniquely recognised; no changes made')
    line=next(l for l in raw.splitlines() if old in l)
    indent=line[:len(line)-len(line.lstrip())]
    if line.strip()!=old: raise ValueError('Unexpected AF3 click line; no changes made')
    newline=b'\r\n' if b'\r\n' in raw else b'\n'
    changed=raw.replace(old,action+newline+indent+normal,1)
    ET.fromstring(changed)
    return changed

def read_file(home, relative):
    p=tx.safe_path(home,relative)
    if not p.is_file() or p.stat().st_size>2_000_000: raise ValueError('Required skin file unavailable')
    return p.read_bytes()

def preview(home, guard):
    guard()
    if ET.fromstring(read_file(home,SKIN+'addon.xml')).get('version')!=VERSION:
        raise ValueError('AF3 version differs from 3.7.3; no changes made')
    before={p:read_file(home,p) for p in FILES}
    after={p:replacement(before[p],n) for p,n in FILES.items()}
    guard()
    return before,after

def backup_dir(home,master):
    return master.relative_to(home).as_posix()+'/addon_data/plugin.video.tvstreaming.curated/ross-af3-click-063'

def apply(home,master,guard,plan):
    if preview(home,guard)!=plan: raise ValueError('Skin changed after preview; no changes made')
    before,after=plan
    return tx.apply(home,after,guard,expected={p:tx.digest(b) for p,b in before.items()},checkpoint_dir=backup_dir(home,master))

def restore(home,master,guard):
    guard(); folder=tx.safe_path(home,backup_dir(home,master)); files=sorted(folder.glob('*.json')) if folder.is_dir() else []
    if not files: raise ValueError('No click repair recovery checkpoint')
    import json
    checkpoint=files[-1]
    if checkpoint.is_symlink() or checkpoint.stat().st_size>8_000_000: raise ValueError('Invalid click backup')
    data=json.loads(checkpoint.read_bytes())
    if data.get('profile')!=str(home) or len(data.get('entries',[]))!=len(FILES) or {e['path'] for e in data['entries']}!=set(FILES): raise ValueError('Invalid click backup')
    if ET.fromstring(read_file(home,SKIN+'addon.xml')).get('version')!=VERSION: raise ValueError('Skin version changed; no restore')
    for e in data['entries']:
        old=tx.decode(e['bytes']); desired=replacement(old,FILES[e['path']]); current=read_file(home,e['path'])
        if tx.digest(old)!=e['before'] or tx.digest(desired)!=e['after'] or current not in (old,desired): raise ValueError('Skin changed since backup; no restore')
    tx.restore(home,checkpoint,guard,interrupted=True)

def show(home,master,guard,dialog):
    choice=dialog.select('Ross single-click repair',['Preview and apply AF3 click repair','Restore original AF3 click files'])
    if choice==0:
        plan=preview(home,guard)
        if not dialog.yesno('Ross single-click repair','Two shared AF3 XML files match the expected click routes. Change only Ross approved episode clicks to the existing action? Adult clicks remain unchanged. A private backup will be created.'):return
        apply(home,master,guard,plan)
        dialog.ok('Ross click repair','Applied and verified. Restart Kodi, switch to Ross and test a normal episode click.')
    elif choice==1:
        if not dialog.yesno('Restore AF3 click files','Restore the exact saved original files?'):return
        restore(home,master,guard)
        dialog.ok('Ross click repair','Original files restored. Restart Kodi.')
