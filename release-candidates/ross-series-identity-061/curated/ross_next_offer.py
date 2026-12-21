"""Publish a short-lived display hint for the existing Next Episode service.

No stream URL, account data or new playback permission. The normal curated
selection route must independently revalidate the successor before launch.
"""
import json,time
import ross_episode_browser as episodes
import ross_local_media as local
import ross_supervised_media as sm
import ross_series_identity as series_identity

PROPERTY='TVStreaming.Ross.NextEpisode.Offer'
TTL=12

def clear(window):
    try:
        if window.getProperty(PROPERTY):window.clearProperty(PROPERTY)
    except Exception:pass

def target(root,identity,guard,now):
    if identity.get('kind')!='tv':return None
    if local.current_identity(root,local.selector(identity),guard,now)!=identity:return None
    cache=episodes.read(root,now)
    season=next((s for s in cache['seasons'] if s['season']==identity['season']),None)
    if not season:return None
    ep=next((e for e in season['episodes'] if e['episode']==identity['episode']+1),None)
    if not ep:return None # never guess a season boundary
    selected=(identity['key'],identity['season'],ep['episode'],ep['id'])
    successor=local.current_identity(root,selected,guard,now)
    display=episodes.read_display(root,cache) or {}
    still=display.get('episodes',{}).get(str(ep['id']),{}).get('still')
    item=episodes.eligible(root,identity['key'],now)
    art=episodes.image_path(still) or episodes.image_path((item or {}).get('backdrop'))
    guard()
    return {'issued':now,'current':identity,'next':successor,'art':art}

def update(runtime,source):
    window=runtime.window
    try:
        session=runtime.session
        if not session or not session.alive():
            clear(window);return
        if runtime.clock()-getattr(runtime,'next_offer_checked',-100)<4:return
        runtime.next_offer_checked=runtime.clock()
        identity=session.record['identity']
        if identity.get('kind')!='tv':
            clear(window);return
        observed=runtime.item(source)
        compatible=False
        if not sm.metadata_ok(observed,identity):
            # Only the daily delegated observer is allowed to recognise the
            # reported series ID shape. Re-sample both views, never fabricate IDs.
            check=getattr(session,'compatibility',None)
            if not callable(check) or not check(observed,identity):
                clear(window);return
            compatible=True
        context=runtime.context()
        def guard():
            if runtime.context()!=context or not session.alive():raise ValueError('context changed')
        offer=target(context[2],identity,guard,int(time.time()))
        if offer:
            if compatible:offer['identity_format']=series_identity.FORMAT
            window.setProperty(PROPERTY,json.dumps(offer,separators=(',',':')))
        else:clear(window)
    except Exception:clear(window)
