"""Read a curated exact-episode offer; never construct an adult player route."""
import json,re,time
from urllib.parse import urlencode

PROPERTY='TVStreaming.Ross.NextEpisode.Offer'

def resolve(raw,current,now=None):
    try:
        now=int(time.time()) if now is None else now
        if not raw or len(raw)>6000:return None
        row=json.loads(raw)
        if set(row) not in ({'issued','current','next','art'},{'issued','current','next','art','identity_format'}) or type(row['issued']) is not int or not 0<=now-row['issued']<=12:return None
        a,b=row['current'],row['next']
        fields={'key','kind','title','date','season','episode','episode_id','episode_title','episode_date'}
        for i in (a,b):
            if set(i)!=fields or i['kind']!='tv' or not re.fullmatch(r'tv:[1-9][0-9]{0,8}',i['key']):return None
            if type(i['episode_id']) is not int or not 0<i['episode_id']<=999999999:return None
            if type(i['season']) is not int or not 0<i['season']<=100 or type(i['episode']) is not int or not 0<i['episode']<=1000:return None
            if not all(isinstance(i[k],str) and 0<len(i[k])<=300 for k in ('title','episode_title')):return None
        if a['key']!=b['key'] or a['title']!=b['title'] or a['season']!=b['season'] or b['episode']!=a['episode']+1 or a['episode_id']==b['episode_id']:return None
        series=a['key'].split(':')[1]
        if current.get('group') or current['season']!=a['season'] or current['episode']!=a['episode']:return None
        if current['show'].casefold()!=a['title'].casefold() or current['title'].casefold()!=a['episode_title'].casefold():return None
        if 'identity_format' in row:
            # Exact observed alternate report shape: producer verified both
            # Kodi representations before publishing the fresh offer.
            if row['identity_format']!='series_id_compat' or current.get('parent_verified') or current['series_id']!=series or str(a['episode_id'])==series:return None
        elif current['series_id']!=(series if current.get('parent_verified') else str(a['episode_id'])):return None
        art=row['art']
        if not isinstance(art,str) or (art and not re.fullmatch(r'/[A-Za-z0-9_-]{1,100}\.(?:jpg|jpeg|png|webp)',art)):return None
        art='https://image.tmdb.org/t/p/w780'+art if art else ''
        q={'catalogueplay':b['key'],'season':b['season'],'episode':b['episode'],'id':b['episode_id']}
        return dict(show=b['title'],title=b['episode_title'],season=b['season'],episode=b['episode'],series_id=series,group=None,art=art,url='plugin://plugin.video.tvstreaming.curated/?'+urlencode(q),ross=True)
    except (ValueError,TypeError,KeyError,AttributeError):return None
