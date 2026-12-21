"""Read-only, parent-only comparison of saved Trakt integration settings."""
import re
from pathlib import Path
import guard as g

TITLE='PETFLIX Trakt Audit 0.1.3'
PROFILES=('Cricky','Ricky','Christine','Ross')
ADDONS=('plugin.video.themoviedb.helper','plugin.video.tmdbmovies','script.trakt')
RELATED=re.compile(r'trakt|scrobbl|resume|playback.?progress|watched|watch.?history|sync',re.I)
SECRET=re.compile(r'token|secret|password|credential|api.?key|client.?id|pin|cookie|oauth|auth|session|bearer|refresh.?token',re.I)
IDENTITY=re.compile(r'(?:trakt.*(?:username|user_name|account|user_slug|username_slug)|^(?:username|user_name|account|user_slug)$)',re.I)
SAFE_NAME=re.compile(r'^[a-zA-Z0-9_.-]{1,100}$')

def manifest(path):
    try:
        g.safe(path.parent,path)
        root=g.xml(g.read(path))
        fields={}
        for el in root.iter('setting'):
            key=el.get('id','')
            typ=el.get('type','')
            if SAFE_NAME.fullmatch(key) and key not in fields:
                fields[key]=(typ,el.get('default',el.findtext('default') or ''))
        return fields
    except Exception:return {}

def account(values, addon, profile):
    ids=[v[0].strip() for k,v in values.items() if not SECRET.search(k) and IDENTITY.search(k) and v[0].strip()]
    if profile=='Ross':
        if not ids: identity='not found'
        elif all(x.casefold()=='ross_p' for x in ids):identity='matches ross_p'
        elif any(x.casefold()=='ross_p' for x in ids):identity='mixed saved identity fields'
        else:identity='different or unrecognised saved identity'
    else:identity='present' if ids else 'not found'
    tokens=[bool(v[0].strip()) for k,v in values.items() if 'token' in k.lower() and ('trakt' in k.lower() or addon=='script.trakt')]
    return identity, ('present' if any(tokens) else 'empty' if tokens else 'not found')

def value(values, fields, key):
    if key in values:return values[key][0], 'saved'
    if key in fields:return fields[key][1],'default'
    return None,'unknown'

def describe(raw, source):
    if raw is None:return 'unknown'
    if raw.lower() in ('true','false'):return raw.lower()+' ('+source+')'
    if raw=='':return 'empty ('+source+')'
    return 'set ('+source+')'

def compare(snapshots, manifests):
    lines=['Read-only saved settings comparison. No token, adult account name or raw text values shown.',
           'A token being present does not prove that Trakt accepted it. Missing saved values may be defaults.',
           'Add-on enablement and live sync are not established by this report.']
    for addon in ADDONS:
        fields=manifests.get(addon,{})
        lines.extend(['',addon])
        sources={}
        for p in PROFILES:
            state,values=snapshots[p][addon][:2];sources[p]=(state,values)
            ident,tok=account(values,addon,p)
            lines.append('%s: %s; account %s; Trakt token %s'%(p,state,ident,tok))
        keys=sorted(k for k in fields if RELATED.search(k) and not SECRET.search(k) and not IDENTITY.search(k))
        if not keys:lines.append('No matching installed setting definitions found.')
        for k in keys:
            vals=[value(sources[p][1],fields,k) if sources[p][0] in ('read','absent') else (None,'unknown') for p in PROFILES]
            raw=[v[0] for v in vals]
            if len(set(raw))<=1:continue
            columns=[]
            for p,(v,source) in zip(PROFILES,vals):
                description=describe(v,source)
                if v is not None and v.lower() not in ('true','false') and v!='':
                    description+='; '+('matches Cricky' if raw[0]==v else 'differs from Cricky' if raw[0] is not None else 'comparison unavailable')
                columns.append(p+': '+description)
            lines.append(k+' | '+' | '.join(columns))
        lines.append('Only differing declared integration fields listed.')
    return '\n'.join(lines)

def main():
    import xbmc,xbmcgui,xbmcvfs,xbmcaddon
    d=xbmcgui.Dialog();master=Path(xbmcvfs.translatePath('special://masterprofile/'));active=xbmc.getInfoLabel('System.ProfileName');opened=False
    def live_menu():
        import live,playback_probe
        root=g.canonical(xbmcvfs.translatePath('special://profile/'))
        def active_guard():
            g.need(active in ('Cricky','Standard','Ross') and xbmc.getInfoLabel('System.ProfileName')==active,'active profile changed')
            g.need(g.canonical(xbmcvfs.translatePath('special://profile/'))==root,'active profile directory changed')
            g.need(not xbmc.Monitor().abortRequested(),'Kodi shutting down')
        active_guard()
        options=['Test active profile live integration','Observe next playback','View last playback observation']
        if active!='Ross':options.append('Compare saved family settings')
        choice=d.select(TITLE,options)
        if choice==0:
            def idle_guard():
                active_guard();g.need(not xbmc.Player().isPlaying(),'stop playback; Kodi must be idle')
            idle_guard()
            if d.yesno(TITLE,'Run read-only native Continue Watching request in this profile? It may take a moment.'):
                d.textviewer(TITLE,active+'\n'+live.run(xbmc,xbmcaddon,idle_guard))
        elif choice==1:playback_probe.run(xbmc,xbmcgui,xbmcaddon,active,active_guard)
        elif choice==2:playback_probe.report(xbmcgui,active,active_guard)
        elif choice==3 and active!='Ross':return True
        return False
    if active in ('Cricky','Standard','Ross'):
        try:
            if not live_menu():return
        except Exception:
            d.ok(TITLE,'Live audit unavailable; no settings changed.');return
    def guard(unlocked=True):
        g.need(active in ('Cricky','Standard') and xbmc.getInfoLabel('System.ProfileName')==active,'Cricky profile required')
        g.need(g.canonical(xbmcvfs.translatePath('special://profile/'))==g.canonical(master),'native master profile required')
        g.need(xbmc.getCondVisibility('System.HasLocks'),'master lock required')
        g.need(not xbmc.Player().isPlaying() and not xbmc.Monitor().abortRequested(),'stop playback; Kodi must be idle')
        if unlocked:g.need(xbmc.getCondVisibility('System.IsMaster'),'master authentication required')
    try:
        guard(False);reg=master/'profiles.xml';before=g.read(reg);ps=g.registry(master,before,active)
        if not xbmc.getCondVisibility('System.IsMaster'):
            if not d.yesno(TITLE,'Unlock using the native Kodi master PIN for this read-only comparison?'):return
            guard(False);g.need(g.read(reg)==before,'profile registry changed')
            opened=True;xbmc.executebuiltin('Mastermode',True)
        def checked():guard();g.need(g.read(reg)==before,'profile registry changed')
        checked();snaps={}
        for p in PROFILES:
            checked();root=ps[active if p=='Cricky' else p];snaps[p]={}
            for addon in ADDONS:
                checked();snaps[p][addon]=g.load_settings(root,root/'addon_data'/addon/'settings.xml')
        fields={}
        for addon in ADDONS:
            checked()
            try:
                base=Path(xbmcvfs.translatePath(xbmcaddon.Addon(addon).getAddonInfo('path')))
            except Exception:
                base=Path(xbmcvfs.translatePath('special://home/addons/'))/addon
            fields[addon]=manifest(base/'resources'/'settings.xml')
        checked();report=compare(snaps,fields);del snaps
        d.textviewer(TITLE,report)
    except g.Hold as e:d.ok(TITLE,'HOLD: '+str(e))
    except Exception:d.ok(TITLE,'HOLD: unsupported local configuration. No sensitive details displayed.')
    finally:
        if opened:
            try:
                if xbmc.getCondVisibility('System.IsMaster'):xbmc.executebuiltin('Mastermode',True)
                if xbmc.getCondVisibility('System.IsMaster'):d.ok(TITLE,'HOLD: master mode still unlocked. Relock or restart before switching.')
            except Exception:d.ok(TITLE,'HOLD: relock could not be verified. Restart Kodi before switching.')
if __name__=='__main__':main()
