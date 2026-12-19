"""Bounded saved child power-menu validation. No Kodi calls or writes."""
import json
from pathlib import Path
SKIN='skin.arctic.fuse.3'
REL='addon_data/script.skinvariables/nodes/'+SKIN+'/skinvariables-shortcut-powermenu.json'
SWITCH='RunScript(script.tvstreaming.switchroute,power)'
DIRECT='RunScript(script.tvstreaming.switchselector)'
NATIVE=('ActivateWindow(1195)','ActivateWindow(LoginScreen)','System.LogOff','System.LogOff()')
LABELS=('$localize[31359]','switch user')
POWER=('Quit()','Quit','Shutdown()','Shutdown','Powerdown()','Powerdown','RestartApp()','RestartApp','Reboot()','Reboot','Suspend()','Suspend','Hibernate()','Hibernate')
# Exact default AF3 3.7.3 items: these point outside the curated child experience.
ADMIN=(('$localize[1036]','ActivateWindow(1160)'),('$localize[7]','ActivateWindow(filemanager)'))
SWITCH_ROW={'icon':'special://skin/extras/icons/address-card.png','label':'$LOCALIZE[31359]','path':SWITCH,'target':''}
QUIT_ROW={'icon':'special://skin/extras/icons/power.png','label':'$LOCALIZE[13009]','path':'Quit()','target':''}

def unique(pairs):
    out={}
    for key,value in pairs:
        if key in out:raise ValueError('Duplicate menu field')
        out[key]=value
    return out

def decode(raw):
    if not isinstance(raw,bytes) or len(raw)>2_000_000:raise ValueError('Menu unavailable')
    rows=json.loads(raw.decode('utf-8-sig'),object_pairs_hook=unique)
    if not isinstance(rows,list) or len(rows)>100 or not all(isinstance(r,dict) for r in rows):
        raise ValueError('Unexpected Power menu format')
    return rows

def classify(raw):
    if raw is None:return 'missing',0
    rows=decode(raw);switch=[];unknown=0;admin=0
    for row in rows:
        # Refuse unknown controls: the reviewed generator treats more than path as input.
        if set(row)-{'icon','label','path','target','disabled'} or not all(isinstance(row.get(k,''),str) for k in ('icon','label','path','target')) or type(row.get('disabled',False)) not in (str,int,bool):
            unknown+=1;continue
        if str(row.get('disabled','')).lower() in ('true','1'):continue
        if str(row.get('disabled','')).lower() not in ('','false','0'):unknown+=1;continue
        label=str(row.get('label','')).strip().casefold();action=row.get('path')
        if row.get('target','')!='':unknown+=1;continue
        if label in LABELS:
            switch.append(action if isinstance(action,str) else None)
        elif (label,action) in ADMIN:admin+=1
        elif action not in POWER:unknown+=1
    if len(switch)>1:return 'ambiguous Switch User',unknown
    if switch:
        if switch[0]==SWITCH:return ('guarded route' if not (admin or unknown) else 'guarded route with extra entries'),unknown
        if switch[0]==DIRECT or switch[0] in NATIVE:return 'reviewed existing Switch User',unknown
        return 'unrecognized Switch User action',unknown
    return 'Switch User absent',unknown

def plan(raw,allow_default=False):
    """Preserve safe unrelated power rows. Remove only exact reviewed default admin rows.
    Unknown or ambiguous enabled actions block the repair. No arbitrary routes written.
    """
    if raw is None:
        if not allow_default:raise ValueError('Saved Power menu missing')
        rows=[SWITCH_ROW.copy(),QUIT_ROW.copy()]
        return (json.dumps(rows,ensure_ascii=False,indent=2)+'\n').encode()
    status,unknown=classify(raw)
    if unknown or status in ('ambiguous Switch User','unrecognized Switch User action'):
        raise ValueError('Unknown or ambiguous child Power menu; review required')
    rows=decode(raw);new=[];found=False
    for row in rows:
        if str(row.get('disabled','')).lower() in ('true','1'):
            new.append(row);continue
        label=str(row.get('label','')).strip().casefold();action=row.get('path')
        if (label,action) in ADMIN:continue
        if label in LABELS:
            # use the same fixed trusted action, not an arbitrary template from another profile
            new.append(dict(row,path=SWITCH));found=True
        else:new.append(row)
    if not found:new.append(SWITCH_ROW.copy())
    if classify(raw)==('guarded route',0) and new==rows:return raw
    output=(json.dumps(new,ensure_ascii=False,indent=2)+'\n').encode()
    if classify(output)!=('guarded route',0):raise ValueError('Candidate child menu not verified')
    return output

def read_menu(folder):
    file=folder/REL
    if any(p.is_symlink() for p in (file,*file.parents)):raise ValueError('Unexpected child Power menu path')
    if not file.exists():return None
    if not file.is_file() or file.stat().st_size>2_000_000:raise ValueError('Unexpected child Power menu file')
    return file.read_bytes()

def ready(folder):
    try:return classify(read_menu(folder))==('guarded route',0)
    except Exception:return False
