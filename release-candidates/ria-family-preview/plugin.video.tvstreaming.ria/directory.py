"""No playback, fallback, external navigation, autoplay or provider credentials."""
import sys
from pathlib import Path
from urllib.parse import parse_qs,urlencode
import catalogue as cat
import layout

def parse(query):
    if not isinstance(query,str) or len(query)>150:raise ValueError('Invalid selection.')
    q=parse_qs(query.lstrip('?'),keep_blank_values=True,strict_parsing=True,max_num_fields=2) if query else {}
    if any(len(v)!=1 for v in q.values()):raise ValueError('Invalid selection.')
    if set(q)=={'title'} and q['title'][0] in cat.SHOWS:return 'title',q['title'][0]
    if set(q) in ({'group'},{'group','view'}) and q['group'][0] in ('all',*cat.GROUPS):
        if 'view' not in q or q['view']==['home']:return 'group',q['group'][0]
    if not q:return 'group','all'
    raise ValueError('Invalid selection.')

def run(handle,query):
    import xbmcgui,xbmcplugin
    from context import ria,parent,rpc
    ok=False
    try:
        if rpc('Profiles.GetCurrentProfile').get('label')=='Cricky' and query in ('','?','?setup=1'):
            parent()
            if query=='?setup=1':
                from parent import main
                main()
            else:
                li=xbmcgui.ListItem(label='Open Ria parent setup',offscreen=True)
                li.setProperty('IsPlayable','false')
                xbmcplugin.addDirectoryItem(handle,layout.URL+'?setup=1',li,isFolder=True)
            ok=True
            return
        root=ria();kind,key=parse(query);data=cat.decode(layout.read(layout.target(root,layout.POLICY),cat.LIMIT))
        if kind=='title':
            name,year,desc,_=cat.title(data,key)
            if ria()!=root:raise ValueError('Profile changed.')
            xbmcgui.Dialog().textviewer(name,f'{name} ({year})\n\n{desc}\n\nPlayback is not enabled yet. Ask Mum or Dad.')
        else:
            xbmcplugin.setContent(handle,'videos')
            for slug in cat.shown(data,key):
                name,year,desc,_=cat.title(data,slug)
                li=xbmcgui.ListItem(label=name,offscreen=True)
                li.setInfo('video',{'title':name,'plot':desc,'year':year})
                li.setProperty('IsPlayable','false')
                poster=cat.poster(data,slug) or str(Path(__file__).parent/'resources'/'media'/(slug+'.png'))
                art={'poster':poster,'thumb':poster,'icon':poster}
                hero=cat.backdrop(data,slug)
                if hero:art['fanart']=hero;art['landscape']=hero
                li.setArt(art)
                if ria()!=root:raise ValueError('Profile changed.')
                xbmcplugin.addDirectoryItem(handle,layout.URL+'?'+urlencode({'title':slug}),li,isFolder=True)
        ok=True
    except Exception:pass
    finally:xbmcplugin.endOfDirectory(handle,succeeded=ok,cacheToDisc=False)
if __name__=='__main__':run(int(sys.argv[1]),sys.argv[2] if len(sys.argv)>2 else '')
