"""Read-only diagnostic helpers. Never emit raw paths, credentials, or profile lock data."""
import json,re
from pathlib import Path
from urllib.parse import urlsplit,parse_qs
from html import unescape

NATIVE='plugin://plugin.video.themoviedb.helper/?info=sync_currentlywatching&tmdb_type=both&widget=true&reload='
ADAPTER='plugin://plugin.video.tvstreaming.homepersonalisation/?action=continue_watching&reload='
HOME='skinvariables-shortcut-homewidgets.json'
HUBS='skinvariables-shortcut-hubs.json'
def label(value):
    return ' '.join(re.sub(r'\[[^\]]+\]','',value if isinstance(value,str) else '').split())[:100]
def cw_source(value):
    if not isinstance(value,str) or len(value)>3072:return 'unknown'
    try:
        u=urlsplit(unescape(value));q=parse_qs(u.query,keep_blank_values=True,max_num_fields=12)
        if u.scheme!='plugin' or u.path not in ('','/') or u.fragment:return 'unknown'
        if u.netloc=='plugin.video.themoviedb.helper' and q.get('info')==['sync_currentlywatching'] and q.get('tmdb_type')==['both'] and q.get('widget',['true'])==['true'] and len(q.get('reload',['']))==1 and set(q)<={'info','tmdb_type','widget','reload'}:return 'native'
        if u.netloc=='plugin.video.tvstreaming.homepersonalisation' and q.get('action')==['continue_watching'] and len(q.get('reload',['']))==1 and set(q)<={'action','reload'}:return 'adapter'
    except ValueError:pass
    return 'unknown'
def json_file(path,max_bytes=2*1024*1024):
    with path.open('rb') as f:raw=f.read(max_bytes+1)
    if len(raw)>max_bytes:raise ValueError('size')
    return json.loads(raw)
def node_rows(path):
    value=json_file(path)
    if not isinstance(value,list) or len(value)>500 or not all(isinstance(x,dict) for x in value):raise ValueError('node')
    return value
def inventory(nodes):
    home=node_rows(nodes/HOME)
    cw=[(i,r) for i,r in enumerate(home) if label(r.get('label')).casefold()=='continue watching']
    result={'home_rows':len(home),'cw_rows':len(cw),'cw_first':len(cw)==1 and cw[0][0]==0,'cw_source':cw_source(cw[0][1].get('path')) if len(cw)==1 else 'unknown'}
    try:
        hubs=node_rows(nodes/HUBS)
        names=[label(r.get('label')).casefold() for r in hubs]
        result.update(hub_count=len(hubs),reality_tv='reality tv' in names,documentaries='documentaries' in names)
    except (OSError,ValueError,TypeError):result.update(hub_count='unavailable',reality_tv='unconfirmed',documentaries='unconfirmed')
    return result
def feed_summary(data):
    if not isinstance(data,dict) or not isinstance(data.get('files'),list):raise ValueError('feed')
    rows=data['files']
    # The first three titles are displayed only on the local parent device.
    titles=[label(r.get('showtitle') or r.get('title') or r.get('label')) for r in rows[:3] if isinstance(r,dict)]
    return {'count':len(rows),'first_titles':titles}
