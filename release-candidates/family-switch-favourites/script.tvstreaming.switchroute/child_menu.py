"""Reviewed AF3 3.7.3 saved Power rows. Preserve layout and native lock routes.
Unknown actions/fields fail closed. Explicit removal of one exact Favourites row only.
"""
import json
import hashlib
import re
SKIN='skin.arctic.fuse.3'
REL='addon_data/script.skinvariables/nodes/'+SKIN+'/skinvariables-shortcut-powermenu.json'
SWITCH='RunScript(script.tvstreaming.switchroute,power)'
DIRECT='RunScript(script.tvstreaming.switchselector)'
NATIVE=('ActivateWindow(1195)','ActivateWindow(LoginScreen)','System.LogOff','System.LogOff()')
LABELS=('$localize[31359]','switch user')
POWER=('Quit()','Quit','Shutdown()','Shutdown','Powerdown()','Powerdown','RestartApp()','RestartApp','Reboot()','Reboot','Suspend()','Suspend','Hibernate()','Hibernate')
# Native Kodi 21.2 window aliases; GUIPassword.cpp checks the corresponding native locks.
# Readiness additionally requires child_gate's complete native lock preflight.
ADMIN={'activatewindow(settings)':'Settings',
       'activatewindow(addonbrowser)':'Add-ons',
       'activatewindow(filemanager)':'File Manager',
       'activatewindow(programs)':'Programs',
       'activatewindow(10004)':'Settings','activatewindow(10040)':'Add-ons',
       'activatewindow(10003)':'File Manager','activatewindow(10001)':'Programs'}
# Exact upstream Skin Variables node/tree.py stores these metadata keys.
FIELDS={'icon','label','path','target','disabled','guid','submenu','widgets'}
LIMIT=524288
TEMPLATES={'shortcuts/generator/data/base/home_subitems.xml': 'e637221ae83b520f9e9baaa95a5d60e4a8e2c5c54f8e9ed293d3c0f98ec4de23', 'shortcuts/generator/data/base/power_load.xml': 'b0da10b8dfec37c86110564753c9079be92877a7ebf0e946ac83755472567418', 'shortcuts/generator/data/base/power_main.xml': 'b36d7f700a2e3a0592a798234bbe36e8ccd596dffeafdbe424ecfcc7ef400db2', 'shortcuts/generator/data/base/power_tray.xml': 'e4a4184062611004d2156b86fa3ad8b000f3c18038b1c338f1bf9cf86f6c3b27', 'shortcuts/generator/data/setup/onclick_path.xml': '8d0a015d18e3579a8cf4dfef74b45d7480c7f87f06bc656dd31a2f68876720d2', 'shortcuts/generator/data/setup/powermenu_item.xml': '8956691fb4f07acbd66e19addcae3ea351f9a469165f2a33e7b170646091f2d9'}
def verify_templates(folder):
    """Exact static AF3 Power generator files; no generated includes are edited."""
    for name,digest in TEMPLATES.items():
        p=folder/name
        if any(x.is_symlink() for x in (p,*p.parents)) or not p.is_file() or p.stat().st_size>LIMIT:
            raise ValueError('Reviewed AF3 Power template unavailable.')
        if hashlib.sha256(p.read_bytes()).hexdigest()!=digest:
            raise ValueError('Installed AF3 Power template differs from reviewed source.')
    return True


def unique(pairs):
    out={}
    for key,value in pairs:
        if key in out:raise ValueError('Duplicate menu field')
        out[key]=value
    return out

def decode(raw):
    if not isinstance(raw,bytes) or len(raw)>LIMIT:raise ValueError('Menu unavailable')
    rows=json.loads(raw.decode('utf-8-sig'),object_pairs_hook=unique)
    if not isinstance(rows,list) or len(rows)>100 or not all(isinstance(r,dict) for r in rows):
        raise ValueError('Unexpected Power menu format')
    return rows

def safe_text(v):
    return isinstance(v,str) and len(v)<=1024 and all(ord(c)>=32 and ord(c)!=127 and c not in '<>' for c in v)

def inspect_row(row):
    """Fixed diagnostic categories only. No raw action, label, icon, key or ID."""
    label=row.get('label','');action=row.get('path','')
    disabled=row.get('disabled',False)
    is_switch=isinstance(label,str) and label.strip().casefold() in LABELS
    if is_switch:kind='Switch User'
    elif isinstance(action,str) and action.casefold() in ADMIN:kind=ADMIN[action.casefold()]
    elif action in POWER:kind='Power action'
    elif isinstance(action,str) and action.casefold() in ('activatewindow(1160)','activatewindow(favouritesbrowser)'):kind='Favourites'
    else:kind='Unreviewed action'
    reasons=[]
    if set(row)-FIELDS:reasons.append('unreviewed fields')
    if not all(safe_text(row.get(k,'')) for k in ('label','icon','path','target')):reasons.append('unreviewed text format')
    if row.get('target','')!='':reasons.append('nonempty target')
    # The reviewed AF3 template compares item_disabled to True, not a generic truthy value.
    if type(disabled) is not bool:reasons.append('unreviewed disabled format')
    if 'guid' in row and (not isinstance(row['guid'],str) or not re.fullmatch(r'guid-[0-9a-f]{8}',row['guid'])):
        reasons.append('unreviewed identifier format')
    if any(row.get(k,[])!=[] for k in ('submenu','widgets')):reasons.append('nonempty nested nodes')
    if is_switch:
        if action!=SWITCH and action!=DIRECT and action not in NATIVE:reasons.append('unreviewed switch action')
    elif not (action in POWER or isinstance(action,str) and action.casefold() in ADMIN):
        reasons.append('unreviewed route')
    # Even genuinely disabled rows must be reviewed, since stale generated menus may differ.
    return kind,tuple(reasons),disabled is True,is_switch

def classify(raw):
    if raw is None:return 'missing',0
    rows=decode(raw);unknown=0;switch=[]
    for row in rows:
        kind,reasons,disabled,is_switch=inspect_row(row)
        if reasons:unknown+=1
        if is_switch and not disabled:switch.append(row.get('path'))
    if len(switch)>1:return 'ambiguous Switch User',unknown
    if not switch:return 'Switch User absent',unknown
    if switch[0]==SWITCH:return ('guarded route' if not unknown else 'guarded route with unreviewed rows'),unknown
    if switch[0]==DIRECT or switch[0] in NATIVE:return 'reviewed existing Switch User',unknown
    return 'unrecognized Switch User action',unknown

def diagnostics(raw):
    if raw is None:return ('Saved Power menu missing.',)
    try:rows=decode(raw)
    except Exception:return ('Saved Power menu format unverified.',)
    lines=[]
    for i,row in enumerate(rows[:30],1):
        kind,reasons,disabled,_=inspect_row(row)
        lines.append('Row '+str(i)+': '+kind+(' (disabled)' if disabled else '')+' — '+(', '.join(reasons) if reasons else 'reviewed'))
    if len(rows)>30:lines.append('Additional rows: '+str(len(rows)-30))
    return tuple(lines)

def plan(raw,allow_default=False,remove_favourites=False):
    """Update one Switch User path; optionally remove exactly one reviewed native Favourites row."""
    if raw is None:raise ValueError('No saved Power menu; preserve existing layout.')
    if remove_favourites:
        rows=decode(raw)
        matches=[i for i,row in enumerate(rows)
                 if inspect_row(row)[:2]==('Favourites',('unreviewed route',))
                 and isinstance(row.get('label'),str)
                 and row['label'].strip().casefold() in ('$localize[1036]','favourites','favorites')]
        if len(matches)!=1:
            raise ValueError('Exactly one reviewed Favourites shortcut required. No menu changes.')
        # Only the selected row is removed; every other row must still pass the original validator.
        rows.pop(matches[0])
        raw=(json.dumps(rows,ensure_ascii=False,indent=2)+'\n').encode()
    status,unknown=classify(raw)
    if unknown or status not in ('guarded route','reviewed existing Switch User'):
        raise ValueError('Power menu has unreviewed rows or no unique Switch User. See compatibility report.')
    if status=='guarded route':return raw
    rows=decode(raw)
    matches=[i for i,row in enumerate(rows) if inspect_row(row)[3] and row.get('disabled',False) is False]
    if len(matches)!=1:raise ValueError('Unique Switch User not found.')
    index=matches[0]
    rows[index]=dict(rows[index],path=SWITCH)
    output=(json.dumps(rows,ensure_ascii=False,indent=2)+'\n').encode()
    if classify(output)!=('guarded route',0):raise ValueError('Candidate child menu not verified')
    return output

def read_menu(folder):
    file=folder/REL
    if any(p.is_symlink() for p in (file,*file.parents)):raise ValueError('Unexpected child Power menu path')
    if not file.exists():return None
    if not file.is_file() or file.stat().st_size>LIMIT:raise ValueError('Unexpected child Power menu file')
    return file.read_bytes()

def ready(folder):
    try:return classify(read_menu(folder))==('guarded route',0)
    except Exception:return False
