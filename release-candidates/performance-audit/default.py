"""Manual Cricky-only audit and explicitly confirmed reversible ordering repair."""
from pathlib import Path
import json,time,hashlib,xml.etree.ElementTree as ET
import xbmc,xbmcaddon,xbmcgui,xbmcvfs
from audit import NATIVE,ADAPTER,inventory,feed_summary

def translated(uri):return Path(xbmcvfs.translatePath(uri)).resolve()
def guard():
    if xbmc.getInfoLabel('System.ProfileName').strip().casefold()!='cricky' or xbmc.Player().isPlaying():raise ValueError('idle Cricky required')
    root=translated('special://profile/')
    if root!=translated('special://masterprofile/') or xbmc.getSkinDir()!='skin.arctic.fuse.3':raise ValueError('master profile or skin mismatch')
    return root
def rpc(method,params=None):
    if method not in ('Profiles.GetCurrentProfile','Profiles.GetProfiles','Files.GetDirectory'):raise ValueError('read only')
    data=json.loads(xbmc.executeJSONRPC(json.dumps({'jsonrpc':'2.0','id':1,'method':method,'params':params or {}})))
    if 'error' in data or 'result' not in data:raise ValueError('RPC unavailable')
    return data['result']
def versions():
    ids=['plugin.video.tvstreaming.homepersonalisation','plugin.video.themoviedb.helper','script.skinvariables','skin.arctic.fuse.3','plugin.video.tvstreaming.curated','plugin.video.tvstreaming.streamrow']
    out=[]
    for ident in ids:
        try:
            a=xbmcaddon.Addon(ident);version=a.getAddonInfo('version')
            out.append(ident+': '+version+' | '+('enabled' if xbmc.getCondVisibility('System.AddonIsEnabled('+ident+')') else 'disabled'))
        except Exception:out.append(ident+': unavailable')
    return out
def local_report():
    root=guard();out=versions()
    nodes=root/'addon_data/script.skinvariables/nodes/skin.arctic.fuse.3'
    try:
        for k,v in inventory(nodes).items():out.append(k+': '+str(v))
    except Exception:out.append('Home inventory unavailable')
    # Do not open or report settings, tokens, profile PINs, or raw XML.
    try:
        current=rpc('Profiles.GetCurrentProfile')
        out.append('RPC active profile matches: '+str(str(current.get('label','')).strip().casefold()=='cricky'))
        profiles=rpc('Profiles.GetProfiles',{'limits':{'start':0,'end':30}})
        out.append('Registered profiles (RPC): '+str(len(profiles.get('profiles',[]))))
    except Exception:out.append('Profile RPC unavailable')
    try:
        manifest=translated('special://home/')/'addons/plugin.video.tvstreaming.homepersonalisation/addon.xml'
        if manifest.stat().st_size>65536:raise ValueError('manifest')
        tree=ET.parse(manifest)
        service=any(e.get('point')=='xbmc.service' for e in tree.findall('extension'))
        out.append('Home personalisation service declared: '+str(service))
    except Exception:out.append('Home personalisation manifest unavailable')
    try:
        heartbeat=xbmcgui.Window(10000).getProperty('TVStreaming.CW.Diagnostics.heartbeat')
        out.append('Continue Watching heartbeat active: '+str(bool(heartbeat and 0<=time.monotonic()-float(heartbeat)<5)))
    except Exception:out.append('Continue Watching heartbeat unavailable')
    if guard()!=root:raise ValueError('profile changed')
    return out
def compare():
    root=guard();nodes=root/'addon_data/script.skinvariables/nodes/skin.arctic.fuse.3'
    inv=inventory(nodes);lines=['Configured source: '+inv['cw_source']]
    sources=[('Native TMDb Helper',NATIVE)]
    # Only query adapter if it is actually configured; do not invoke arbitrary node URLs.
    if inv['cw_source']=='adapter':sources.append(('Home Personalisation adapter',ADAPTER))
    for title,uri in sources:
        if guard()!=root:raise ValueError('profile changed')
        start=time.monotonic()
        try:
            result=rpc('Files.GetDirectory',{'directory':uri,'media':'video','properties':['title','showtitle','season','episode','resume']})
            summary=feed_summary(result)
            lines.extend([title+': %.1f seconds'%(time.monotonic()-start),'Entries: '+str(summary['count']),'First 3: '+' | '.join(summary['first_titles'])])
        except Exception:lines.append(title+': unavailable after %.1f seconds'%(time.monotonic()-start))
    if guard()!=root:raise ValueError('profile changed')
    return lines
def recency_preview(dialog):
    from recency_audit import read_cache,summarize
    root=guard()
    addon=xbmcaddon.Addon('plugin.video.themoviedb.helper')
    if addon.getAddonInfo('version')!='6.22.7':return ['Installed version not 6.22.7; preview not attempted.']
    source=Path(xbmcvfs.translatePath(addon.getAddonInfo('path')))/'resources/tmdbhelper/lib/items/directories/sync/lists_currentlywatching.py'
    reference=Path(__file__).with_name('upstream.sha256').read_text().strip()
    if source.stat().st_size>65536:raise ValueError('Source size')
    matched=hashlib.sha256(source.read_bytes()).hexdigest()==reference
    lines=['Installed 6.22.7 source matches reference: '+str(matched)]
    if not matched:return lines+['Source differs; preview not attempted.']
    # Refuse custom/shared cache paths; read only the expected active profile database.
    if addon.getSetting('cache_location').strip():return lines+['Custom cache location; local preview not attempted.']
    db=root/'addon_data/plugin.video.themoviedb.helper/database_07/ItemDetails.db'
    if root not in db.resolve().parents:return lines+['Cache outside profile; preview not attempted.']
    target=dialog.input('Optional TV show title for rank comparison').strip()[:100]
    if guard()!=root:raise ValueError('profile changed')
    try:lines.extend(summarize(*read_cache(db),target=target))
    except Exception as exc:lines.append('Cache preview unavailable: '+type(exc).__name__)
    if guard()!=root:raise ValueError('profile changed')
    return lines

def repair_menu(dialog,action):
    from repair import inspect,change
    root=guard()
    ident='plugin.video.themoviedb.helper'
    addon=xbmcaddon.Addon(ident)
    if addon.getAddonInfo('version')!='6.22.7':return ['Version mismatch. No changes made.']
    base=(translated('special://home/')/'addons'/ident).resolve()
    if Path(xbmcvfs.translatePath(addon.getAddonInfo('path'))).resolve()!=base:return ['Unexpected installation location. No changes made.']
    source=base/'resources/tmdbhelper/lib/items/directories/sync/lists_currentlywatching.py'
    backup=root/'addon_data/script.tvstreaming.performanceaudit/repair-backups/6.22.7/lists_currentlywatching.py.original'
    if base not in source.resolve().parents or root not in backup.resolve().parents:return ['Unexpected file location. No changes made.']
    reference=Path(__file__).with_name('upstream.sha256').read_text().strip()
    state,_,_=inspect(source,backup,reference)
    if action=='apply' and state=='patched':return ['Already repaired. Restart Kodi if not already restarted.']
    if action=='restore' and state=='original':return ['Original source already installed. No changes needed.']
    message=('Apply the verified timestamp-only correction? This changes shared TMDb Helper code used by all profiles. Original file is backed up and can be restored here. No Trakt settings, viewing data or playback routes change. Fully restart Kodi afterwards.' if action=='apply' else 'Restore the exact original TMDb Helper 6.22.7 source? Fully restart Kodi afterwards.')
    if not dialog.yesno('Continue Watching repair',message):return ['Cancelled. No changes made.']
    def recheck():
        if guard()!=root or xbmcaddon.Addon(ident).getAddonInfo('version')!='6.22.7':raise ValueError('Profile or version changed')
        if base not in source.resolve().parents or root not in backup.resolve().parents:raise ValueError('Path changed')
    try:
        result=change(source,backup,reference,action,recheck)
        return ['Result: '+result,'Original backup verified.','Installed source read-back verified.','Fully exit and restart Kodi before testing.','No database, Trakt or settings changes.']
    except Exception as exc:
        # Do not claim no changes if an error occurred after the atomic replacement.
        try:current=inspect(source,backup,reference)[0]
        except Exception:current='unconfirmed'
        return ['Repair operation did not complete normally: '+type(exc).__name__,'Current source: '+current,'Do not repeat blindly. Send this report.']

def profile_report(dialog):
    from profile_audit import skin_report,read_log
    root=guard()
    addon=xbmcaddon.Addon('skin.arctic.fuse.3')
    skin=Path(xbmcvfs.translatePath(addon.getAddonInfo('path'))).resolve()
    expected=translated('special://home/')/'addons/skin.arctic.fuse.3'
    if skin!=expected.resolve():return ['Unexpected skin location. No changes made.']
    lines=['Skin version: '+addon.getAddonInfo('version')]
    disabled=xbmc.getCondVisibility('Skin.HasSetting(SkinUserLogin.Disabled)')
    try:lines.extend(skin_report(skin/'1080i',disabled))
    except (OSError,ValueError,ET.ParseError):lines.append('Skin route inspection unavailable')
    if guard()!=root:raise ValueError('profile changed')
    try:
        current=rpc('Profiles.GetCurrentProfile')
        profiles=rpc('Profiles.GetProfiles',{'limits':{'start':0,'end':30}})
        lines.extend(['Native current profile matches: '+str(str(current.get('label','')).casefold()=='cricky'),'Registered native profiles: '+str(len(profiles.get('profiles',[])))])
    except Exception:lines.append('Native profile RPC unavailable')
    if dialog.yesno('Profile switching diagnostic','Include bounded counts from current and previous Kodi logs? No log lines, URLs, credentials or profile names will be displayed.'):
        for name in ('kodi.log','kodi.old.log'):
            if guard()!=root:raise ValueError('profile changed')
            lines.append('--- '+name+' ---')
            try:lines.extend(read_log(translated('special://logpath/')/name))
            except (OSError,ValueError):lines.append('Log unavailable')
    if guard()!=root:raise ValueError('profile changed')
    return lines

def main():
    guard();d=xbmcgui.Dialog()
    choice=d.select('TV Streaming - Performance Audit',['Inspect setup (local only)','Compare Continue Watching feeds (manual network read)','Preview Continue Watching recency (local cache)','Apply Continue Watching ordering repair','Restore original Continue Watching code','Inspect profile switching and login screen'])
    if choice<0:return
    if choice==1 and not d.yesno('Continue Watching comparison','This requests the existing read-only feeds sequentially. It may take time. No playback or settings will change. Continue?'):return
    lines=local_report() if choice==0 else compare() if choice==1 else recency_preview(d) if choice==2 else repair_menu(d,'apply' if choice==3 else 'restore') if choice in (3,4) else profile_report(d)
    guard();d.textviewer('Performance Audit - Cricky','\n'.join(lines))
if __name__=='__main__':
    try:main()
    except Exception:
        if xbmc.getInfoLabel('System.ProfileName').strip().casefold()=='cricky':
            xbmcgui.Dialog().ok('Performance Audit','Unavailable. Stay in idle Cricky with Arctic Fuse 3. Inspect repair status before retrying.')
