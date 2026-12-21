"""Recognise the one observed delegated report shape, not independent media proof."""
import re
from ross_identity_report import tag_item

FORMAT='series_id_compat'

def exact_fields(item,identity):
    if type(item) is not dict:return False
    for field,want in (('title',identity['episode_title']),('showtitle',identity['title']),
                       ('season',identity['season']),('episode',identity['episode'])):
        got=item.get(field)
        if isinstance(want,str):
            if type(got) is not str or got.strip().casefold()!=want.strip().casefold():return False
        elif type(want) is not int or type(got) is not int or got!=want:return False
    return True

def series_shape(item,identity):
    try:
        if identity.get('kind')!='tv' or not re.fullmatch(r'tv:[1-9][0-9]{0,8}',identity['key']):return False
        if not exact_fields(item,identity):return False
        series=identity['key'].split(':')[1]
        ids=item.get('uniqueid')
        if type(ids) is not dict:return False
        value=ids.get('tmdb')
        if type(value) not in (str,int) or str(value)!=series:return False
        # Observed shape is a missing separate parent ID. Don't accept any
        # conflicting explicit parent, or any alternate episode identifier.
        if ids.get('tvshow.tmdb') not in (None,''):return False
        if str(identity['episode_id'])==series:return False
        return True
    except (TypeError,KeyError,AttributeError,ValueError):return False

def compatible(rpc_item,tag,identity):
    return series_shape(rpc_item,identity) and series_shape(tag,identity)

def runtime_compatible(player,rpc_item,identity):
    try:return compatible(rpc_item,tag_item(player),identity)
    except Exception:return False
