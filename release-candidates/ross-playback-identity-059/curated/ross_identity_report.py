"""Read-only, value-free diagnostics for a selected catalogue item."""
import json,re

PROPERTY='TVStreaming.Ross.Media.IdentityReport'
ENTRY='TVStreaming.Ross.Media.EntryKind'
ENTRY_KINDS=('RUNPLUGIN_ACTION','KODI_HANDLE_REQUEST','UNKNOWN')
STATES=('MATCH','MISSING','DIFFERENT','SERIES_TITLE','EPISODE_TITLE','SERIES_ID','INVALID','UNAVAILABLE','NOT_APPLICABLE')
FIELDS=('title','showtitle','season','episode','year','tmdb','tvshow.tmdb')

def compare(got,want,alternate=None,alternate_code='DIFFERENT'):
    if got is None or got=='' or got==-1:return 'MISSING'
    if isinstance(want,str):
        if not isinstance(got,str):return 'INVALID'
        got=got.strip().casefold();want=want.casefold()
        if got==want:return 'MATCH'
        if isinstance(alternate,str) and got==alternate.casefold():return alternate_code
    elif type(got) is not int:return 'INVALID'
    elif got==want:return 'MATCH'
    return 'DIFFERENT'

def identifier(got,expected,parent=None):
    if got in (None,''):return 'MISSING'
    if type(got) not in (int,str) or not re.fullmatch(r'[1-9][0-9]{0,8}',str(got)):return 'INVALID'
    if str(got)==str(expected):return 'MATCH'
    if parent is not None and str(got)==str(parent):return 'SERIES_ID'
    return 'DIFFERENT'

def fields(item,identity):
    if type(item) is not dict:return {k:'UNAVAILABLE' for k in FIELDS}
    result=dict.fromkeys(FIELDS,'NOT_APPLICABLE')
    ids=item.get('uniqueid')
    ids=ids if type(ids) is dict else {}
    parent=identity['key'].split(':')[1]
    if identity['kind']=='tv':
        result.update(
            title=compare(item.get('title'),identity['episode_title'],identity['title'],'SERIES_TITLE'),
            showtitle=compare(item.get('showtitle'),identity['title'],identity['episode_title'],'EPISODE_TITLE'),
            season=compare(item.get('season'),identity['season']),
            episode=compare(item.get('episode'),identity['episode']),
            tmdb=identifier(ids.get('tmdb'),identity['episode_id'],parent))
        result['tvshow.tmdb']=identifier(ids.get('tvshow.tmdb'),parent)
    else:
        result.update(title=compare(item.get('title'),identity['title']),
                      year=compare(item.get('year'),int(identity['date'][:4])),
                      tmdb=identifier(ids.get('tmdb'),parent))
    return result

def tag_item(player):
    tag=player.getVideoInfoTag()
    return {'title':tag.getTitle(),'showtitle':tag.getTVShowTitle(),'season':tag.getSeason(),
            'episode':tag.getEpisode(),'year':tag.getYear(),
            'uniqueid':{k:tag.getUniqueID(k) for k in ('tmdb','tvshow.tmdb')}}

def clear(window):
    try:
        for p in (PROPERTY,ENTRY):
            if window.getProperty(p):window.clearProperty(p)
    except Exception:pass

def entry(window,handle):
    try:
        window.clearProperty(PROPERTY)
        window.setProperty(ENTRY,'RUNPLUGIN_ACTION' if handle<0 else 'KODI_HANDLE_REQUEST')
    except Exception:pass

def record(runtime,observed,reason):
    """Fixed status words only, no raw titles/IDs/URLs or credentials."""
    try:
        if runtime.clock()-getattr(runtime,'identity_report_checked',-100)<3:return
        runtime.identity_report_checked=runtime.clock()
        identity=runtime.session.record['identity']
        try:tag=tag_item(runtime.player)
        except Exception:tag=None
        kind=runtime.window.getProperty(ENTRY)
        data={'entry':kind if kind in ENTRY_KINDS else 'UNKNOWN',
              'result':reason if reason in ('OBSERVED_METADATA_ONLY','SOURCE_REPORT_UNRECOGNISED','PLAYBACK_METADATA_MISMATCH','PLAYER_ITEM_UNAVAILABLE','WAITING_FOR_AVSTARTED') else 'UNKNOWN',
              'rpc':fields(observed,identity),'tag':fields(tag,identity),
              'offer':'PRESENT' if runtime.window.getProperty('TVStreaming.Ross.NextEpisode.Offer') else 'ABSENT'}
        encoded=json.dumps(data,sort_keys=True,separators=(',',':'))
        if runtime.window.getProperty(PROPERTY)!=encoded:runtime.window.setProperty(PROPERTY,encoded)
    except Exception:pass

def report(window):
    try:
        raw=window.getProperty(PROPERTY)
        if not raw or len(raw)>2500:return 'No observation yet. Play an episode, wait 15 seconds, stop, and reopen this report.'
        data=json.loads(raw)
        if set(data)!={'entry','result','rpc','tag','offer'} or data['entry'] not in ENTRY_KINDS or data['offer'] not in ('PRESENT','ABSENT'):raise ValueError()
        if data['result'] not in ('OBSERVED_METADATA_ONLY','SOURCE_REPORT_UNRECOGNISED','PLAYBACK_METADATA_MISMATCH','PLAYER_ITEM_UNAVAILABLE','WAITING_FOR_AVSTARTED','UNKNOWN'):raise ValueError()
        for section in ('rpc','tag'):
            if set(data[section])!=set(FIELDS) or any(v not in STATES for v in data[section].values()):raise ValueError()
        lines=['Entry: '+data['entry'],'Monitor: '+data['result'],'Next Episode offer: '+data['offer'],'','Field: JSON-RPC / VideoInfoTag']
        lines.extend(k+': '+data['rpc'][k]+' / '+data['tag'][k] for k in FIELDS)
        return '\n'.join(lines)
    except Exception:return 'No valid observation available.'
