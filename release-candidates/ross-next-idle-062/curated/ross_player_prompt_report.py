"""Read-only active-profile boolean next-episode setting inventory."""
import re
from pathlib import Path
from xml.etree import ElementTree as ET

ADDON='plugin.video.tmdbmovies'
def relevant(value):
    s=re.sub(r'[^a-z0-9]+',' ',value.lower())
    return bool(re.search(r'next\s*(episode|ep)|episode\s*next|up\s*next|auto\s*next|autoplay\s*(episode|next)|auto\s*play\s*(episode|next)',s))
def report(addon,vfs):
    try:
        version=addon.getAddonInfo('version')
        version=version if re.fullmatch(r'[0-9A-Za-z.+~-]{1,24}',version) else 'unknown'
        p=Path(vfs.translatePath(addon.getAddonInfo('path')))/'resources'/'settings.xml'
        if not p.is_file() or p.is_symlink() or p.stat().st_size>500_000:return 'Player settings schema unavailable.'
        root=ET.fromstring(p.read_bytes())
        out=['Player version: '+version,'Next Episode-related boolean settings (read-only):']
        for setting in root.iter('setting'):
            key=setting.get('id','');typ=setting.get('type','')
            if typ not in ('bool','boolean') or not re.fullmatch(r'[A-Za-z0-9_.-]{1,80}',key):continue
            label=setting.get('label','')
            if label.isdecimal():
                try:label=addon.getLocalizedString(int(label)) or ''
                except Exception:label=''
            if not (relevant(key) or relevant(label)):continue
            if len(label)>90 or not re.fullmatch(r'[A-Za-z0-9 ()_.,:?!/-]*',label) or not relevant(label):label=''
            try:value=addon.getSettingBool(key)
            except Exception:continue
            if type(value) is not bool:continue
            out.append((label+' | ' if label else '')+key+': '+('ON' if value else 'OFF'))
            if len(out)>=22:break
        if len(out)==2:out.append('No matching boolean fields. Inspect the player Playback or TV settings manually.')
        return '\n'.join(out)
    except Exception:return 'Player settings schema unavailable.'
