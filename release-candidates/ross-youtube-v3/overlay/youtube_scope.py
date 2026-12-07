"""Pure catalogue display contract; never authorizes playback."""
class ChannelSnapshot(dict):
    def __init__(self,schema,scope,version):
        super().__init__()
        self.schema=schema
        self.scope=scope
        self.version=version

FORMATS={'latest':'long','discover':'long','wall':'long','shorts':'short_candidate','wallshorts':'short_candidate','unknown':'unknown','wallunknown':'unknown','all':'all','wallall':'all','favourites':'all'}
CHANNEL_SECTIONS={'wall','wallshorts','wallunknown','wallall'}
NEW_SECTIONS={'shorts','unknown','all','wallshorts','wallunknown','wallall'}
def format_for(section,schema):
    if schema==2:
        if section in NEW_SECTIONS:raise ValueError('Format unavailable')
        return 'all'
    if schema!=3:raise ValueError('Invalid protocol')
    return FORMATS.get(section,'all')

def validate_format(response,expected):
    if response.get('format')!=expected:raise ValueError('Unexpected format')
    for v in response.get('videos',[]):
        duration=v.get('durationSeconds')
        kind='unknown' if duration is None else 'short_candidate' if type(duration) is int and 1<=duration<=180 else 'long' if type(duration) is int and 180<duration<=604800 else None
        if kind is None or v.get('format')!=kind or expected!='all' and kind!=expected:raise ValueError('Unexpected video format')

def scope_for(section,schema):
    if schema not in (2,3):raise ValueError('Invalid protocol')
    if (section=='discover' or section in NEW_SECTIONS) and schema!=3:raise ValueError('Discover unavailable')
    return 'discover' if schema==3 and section in ('discover','favourites','info','shorts','unknown','all') else 'home'

def check_scope(response,schema,scope):
    if schema==2:
        if 'scope' in response or any('placement' in x for x in response.get('channels',[]) if isinstance(x,dict)):
            raise ValueError('Unexpected new policy')
        return response.get('policyVersion')
    version=response.get('policyVersion')
    if (schema!=3 or scope not in ('home','discover') or response.get('scope')!=scope
            or type(version) is not int or not 1<=version<2**53
            or ('paused' in response and response['paused'] is not False)):
        raise ValueError('Catalogue scope or version invalid')
    return version

def next_cursor(value,schema,version,normalize,format='all'):
    result=normalize(value)
    if result is None:return None
    if set(result)!={'before','after'}:raise ValueError('Unexpected server cursor')
    if schema==3:result.update(version=str(version),format=format)
    return result
