"""Pure catalogue display contract; never authorizes playback."""
class ChannelSnapshot(dict):
    def __init__(self,schema,scope,version):
        super().__init__()
        self.schema=schema
        self.scope=scope
        self.version=version

def scope_for(section,schema):
    if schema not in (2,3):raise ValueError('Invalid protocol')
    if section=='discover' and schema!=3:raise ValueError('Discover unavailable')
    return 'discover' if schema==3 and section in ('discover','favourites','info') else 'home'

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

def next_cursor(value,schema,version,normalize):
    result=normalize(value)
    if result is None:return None
    if set(result)!={'before','after'}:raise ValueError('Unexpected server cursor')
    if schema==3:result['version']=str(version)
    return result
