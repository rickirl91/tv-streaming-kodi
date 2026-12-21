"""Read-only, active-profile-only runtime probe. Never return raw feed records."""
import json
from urllib.parse import urlsplit, parse_qs

SOURCE='plugin://plugin.video.themoviedb.helper/?info=sync_currentlywatching&tmdb_type=both&widget=true&reload='
PROPERTIES=['title','showtitle','season','episode','year','uniqueid','resume','file']
ADDONS=('plugin.video.themoviedb.helper','plugin.video.tmdbmovies','script.trakt')
PROVIDERS=('sync_provider_collection','sync_provider_scrobbling','sync_provider_watchlist','watched_status_provider')
KNOWN={'trakt','tmdb','local','kodi','none','disabled','simkl'}

def provider(raw):
    s=raw.strip().casefold() if isinstance(raw,str) else ''
    return s if s in KNOWN else 'configured (value withheld)' if s else 'not set'

def query(rpc,guard,properties):
    guard()
    args={'directory':SOURCE,'media':'video'}
    if properties is not None:args['properties']=properties
    try:
        raw=rpc(json.dumps({'jsonrpc':'2.0','id':1,'method':'Files.GetDirectory','params':args}))
        if not isinstance(raw,str) or len(raw)>2_000_000:return 'unexpected response',None
        data=json.loads(raw)
        if not isinstance(data,dict) or data.get('id')!=1:return 'unexpected response',None
        if 'error' in data:
            code=data['error'].get('code') if isinstance(data['error'],dict) else None
            return 'JSON-RPC error '+str(code) if type(code) is int and -99999<=code<=99999 else 'JSON-RPC error (code unavailable)',None
        result=data.get('result',{})
        if not isinstance(result,dict):return 'unexpected result',None
        rows=result.get('files')
        if rows is None and isinstance(result.get('limits'),dict) and result['limits'].get('total')==0:
            return 'success; empty directory (no files field)',[]
        if not isinstance(rows,list):return 'success response; files field missing or invalid',None
        return 'success; '+str(len(rows))+' rows',rows
    except (ValueError,TypeError,RuntimeError,AttributeError):return 'request failed or unreadable response',None
    finally:guard()

def summary(rows):
    if rows is None:return []
    files=ids=progress=0
    for row in rows:
        if not isinstance(row,dict):continue
        try:
            path=row.get('file','');p=urlsplit(path)
            if p.scheme=='plugin' and p.netloc=='plugin.video.themoviedb.helper' and parse_qs(p.query).get('tmdb_id'):files+=1
        except (ValueError,TypeError,AttributeError):pass
        if isinstance(row.get('uniqueid'),dict) and row['uniqueid']:ids+=1
        if isinstance(row.get('resume'),dict) and isinstance(row['resume'].get('position'),(int,float)) and row['resume']['position']>0:progress+=1
    return ['Helper identity URLs: '+str(files),'Rows with unique IDs: '+str(ids),'Rows with positive resume points: '+str(progress)]

def run(xbmc,xbmcaddon,guard):
    guard()
    lines=['Read-only live probe; active profile only. No raw titles, URLs or account credentials displayed.']
    enabled={}
    for addon in ADDONS:
        guard()
        state=bool(xbmc.getCondVisibility('System.AddonIsEnabled('+addon+')'));enabled[addon]=state
        line=addon+': '+('enabled' if state else 'not enabled or not installed')
        if state:
            try:
                obj=xbmcaddon.Addon(addon)
                version=obj.getAddonInfo('version')
                if isinstance(version,str) and len(version)<=32 and all(ch in '0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ.+~-_' for ch in version):line+=' ('+version+')'
                keys=PROVIDERS[:3] if addon==ADDONS[0] else PROVIDERS[3:] if addon==ADDONS[1] else ()
                for key in keys:
                    try:lines.append(key+': '+provider(obj.getSetting(key)))
                    except Exception:lines.append(key+': unavailable')
            except Exception:line+='; settings unavailable'
        lines.append(line)
    if not enabled[ADDONS[0]]:
        lines.append('Native Continue Watching probe skipped: TMDb Helper is not enabled.')
    else:
        status,rows=query(xbmc.executeJSONRPC,guard,PROPERTIES)
        lines.append('Exact Continue Watching request: '+status)
        lines.extend(summary(rows))
        if rows is None:
            status,rows=query(xbmc.executeJSONRPC,guard,None)
            lines.append('Minimal request (no property list): '+status)
    lines.append('Enabled does not prove a running service or valid Trakt login. No scrobble was submitted by this diagnostic.')
    guard();return '\n'.join(lines)
