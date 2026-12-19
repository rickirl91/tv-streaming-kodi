"""One supervised, exact adult request proof, with no child configuration changes.

Only the saved TMDb Movies player template and reviewed backup entry.py are
read. Optional live mode calls the existing Kodi JSON-RPC endpoint in idle
Cricky. It never uses the adult route in a child profile, fetches provider
streams itself, prints a raw source, stops an unrelated player, or authorizes
child playback. Player metadata is NOT independent media provenance.
"""
import argparse
import ast
import base64
import getpass
import hashlib
import http.client
import json
import re
import sys
import time
import zipfile
from urllib.parse import urlsplit

from tmdbmovies_direct_contract import (
    ADDON, EXPECTED_ENTRY, FIELDS, MAX_DEFS, MAX_MEMBER, PH, bounded_read,
    contract, param_read_anchors, parse_direct, player_member, refers_tmdb,
    render, route_shape, safe_parts, unique_pairs,
)

HOST = '192.168.0.32'
PORT = 8081
VERSION = '1.1.382'
MAX_RPC = 512 * 1024
FIXTURES = {
    # Public metadata only; this does not assert availability or permission.
    'movie': dict(tmdb=920, imdb='tt0317219', title='Cars', year=2006),
    'episode': dict(tmdb=82728, imdb='tt7678620', season=1, episode=1,
                    title='Magic Xylophone', showname='Bluey', showyear=2018),
}
LABELS = {'movie': 'Cars (2006)', 'episode': 'Bluey S1E1 — Magic Xylophone'}
READ_METHODS = {
    'JSONRPC.Ping', 'Profiles.GetCurrentProfile', 'Addons.GetAddonDetails',
    'Player.GetActivePlayers', 'Player.GetItem', 'Playlist.GetProperties',
}
class Hold(Exception):
    """Fixed status text only; never report arbitrary exception details."""


def mode_matches(node, value):
    """Exact incoming mode comparison (not a loose same-literal AST match)."""
    def mode(x):
        return isinstance(x, ast.Name) and x.id == 'mode'
    def literal(x):
        return (isinstance(x, ast.Constant)
                and type(x.value) in (str, int) and str(x.value) == value)
    if not isinstance(node, ast.Compare) or len(node.ops) != 1:
        return False
    a, b = node.left, node.comparators[0]
    op = node.ops[0]
    if isinstance(op, ast.Eq):
        return (mode(a) and literal(b)) or (literal(a) and mode(b))
    if isinstance(op, ast.In) and mode(a) and isinstance(b, (ast.List, ast.Tuple, ast.Set)):
        return any(literal(x) for x in b.elts)
    return False


def dispatcher(entry, c):
    tree = ast.parse(entry)
    value = dict(c.pairs).get('mode')
    if not value or PH.fullmatch(value):
        return None
    scopes = [f for f in ast.walk(tree) if isinstance(f, ast.FunctionDef) and f.name == 'run_plugin']
    if len(scopes) != 1:
        return None
    matches = [n for n in ast.walk(scopes[0]) if isinstance(n, ast.If) and mode_matches(n.test, value)]
    if len(matches) != 1:
        return None
    branch = matches[0]
    # Analyze just the matching body, never later elif/else alternatives.
    body = ast.Module(body=branch.body, type_ignores=[])
    fields = {k for k, v in c.pairs if k in FIELDS}
    reads = set()
    calls = set()
    for node in ast.walk(body):
        if isinstance(node, ast.Call):
            f = node.func
            if (isinstance(f, ast.Attribute) and f.attr == 'get'
                    and isinstance(f.value, ast.Name) and f.value.id == 'params'
                    and node.args and isinstance(node.args[0], ast.Constant)
                    and isinstance(node.args[0].value, str) and node.args[0].value in fields):
                reads.add(node.args[0].value)
            name = f.attr if isinstance(f, ast.Attribute) else f.id if isinstance(f, ast.Name) else ''
            if re.fullmatch(r'[A-Za-z_][A-Za-z_0-9]{0,62}', name) and re.search(
                    r'play|resolv|source|stream|search|movie|episode|dispatch|provider', name, re.I):
                calls.add((name, node.lineno))
        elif (isinstance(node, ast.Subscript) and isinstance(node.value, ast.Name)
              and node.value.id == 'params' and isinstance(node.slice, ast.Constant)
              and isinstance(node.slice.value, str) and node.slice.value in fields):
            reads.add(node.slice.value)
    return branch.lineno, sorted(reads), sorted(calls, key=lambda x:x[1])[:16]


def load(z):
    definitions = []
    entries = []
    names = set()
    for m in z.infolist():
        parts = safe_parts(m.filename)
        if not parts or m.is_dir():
            continue
        if not player_member(parts) and parts[-5:] != ('addons', ADDON, 'resources', 'lib', 'entry.py'):
            continue
        if m.filename in names:
            raise Hold('DUPLICATE_BACKUP_MEMBER')
        names.add(m.filename)
        if player_member(parts):
            definitions.append(m)
        else:
            entries.append(m)
    if len(entries) != 1 or len(definitions) > MAX_DEFS:
        raise Hold('BACKUP_SOURCE_UNAVAILABLE')
    entry = bounded_read(z, entries[0], 1000000)
    if not hashlib.sha256(entry).hexdigest().startswith(EXPECTED_ENTRY):
        raise Hold('BACKUP_SOURCE_FINGERPRINT_MISMATCH')
    found = {kind: set() for kind in FIXTURES}
    held = {kind: set() for kind in FIXTURES}
    for m in definitions:
        try:
            d = json.loads(bounded_read(z, m, MAX_MEMBER), object_pairs_hook=unique_pairs)
            if not isinstance(d, dict):
                raise ValueError()
        except (ValueError, TypeError, UnicodeError, RuntimeError, zipfile.BadZipFile, RecursionError):
            raise Hold('UNREADABLE_PLAYER_DEFINITION')
        for kind in FIXTURES:
            raw = d.get('play_'+kind)
            if raw is None or not (refers_tmdb(raw) or refers_tmdb(d.get('plugin'))):
                continue
            c, decision = contract(raw, kind)
            if d.get('substitute'):
                c, decision = None, 'CUSTOM_SUBSTITUTION_REVIEW'
            if c is None:
                held[kind].add(decision)
                shape = route_shape(raw)
                if shape:
                    print(kind+' held template: '+shape)
            else:
                found[kind].add(c)
    result = {}
    for kind in FIXTURES:
        if held[kind] or len(found[kind]) != 1:
            print(kind+': HOLD '+(', '.join(sorted(held[kind])) or 'NO_UNIQUE_DIRECT_TEMPLATE'))
            continue
        c = next(iter(found[kind]))
        # Require the mode comparison in the exact reviewed backup code. A
        # branch match is still just source evidence, not proof of a stream.
        matched = dispatcher(entry, c)
        if matched is None:
            print(kind+': HOLD NO_UNIQUE_MODE_DISPATCH')
            continue
        line, reads, calls = matched
        try:
            payload = render(c, FIXTURES[kind])
        except ValueError:
            print(kind+': HOLD FIXTURE_METADATA_BINDING')
            continue
        print(kind+': exact request built from saved template; mode branch line '+str(line))
        print('  template: '+route_shape_from_contract(c))
        print('  branch reads: '+(', '.join(reads) or 'none directly; may delegate params'))
        for name, anchor in calls:
            print('  branch call: '+name+' line '+str(anchor))
        result[kind] = payload
    return result


def route_shape_from_contract(c):
    # Reconstruct only in memory to reuse the fixed-name redactor. No URI output.
    from urllib.parse import urlencode, urlunsplit
    return route_shape(urlunsplit(('plugin', ADDON, c.path, urlencode(c.pairs), ''))) or 'unavailable'


class Kodi:
    """Fixed trusted LAN endpoint, no redirects/proxies/retries or response logs."""
    def __init__(self, username, password):
        if not username or not password or ':' in username or any(ord(x)<32 for x in username+password):
            raise Hold('INVALID_HTTP_CREDENTIAL_INPUT')
        self.auth = 'Basic '+base64.b64encode((username+':'+password).encode()).decode('ascii')
        self.request_id = 0

    def call(self, method, params=None):
        if method not in READ_METHODS and method != 'Player.Open':
            raise Hold('RPC_METHOD_NOT_ALLOWED')
        self.request_id += 1
        data = json.dumps({'jsonrpc':'2.0','id':self.request_id,'method':method,
                           'params':params if params is not None else {}}).encode()
        conn = http.client.HTTPConnection(HOST, PORT, timeout=5)
        try:
            conn.request('POST','/jsonrpc',body=data,headers={
                'Authorization':self.auth, 'Content-Type':'application/json',
                'Connection':'close', 'Accept':'application/json'})
            response = conn.getresponse()
            if response.status in (401,403):
                raise Hold('HTTP_AUTHENTICATION_FAILED')
            if response.status != 200:
                raise Hold('HTTP_NON_SUCCESS')
            body = response.read(MAX_RPC+1)
            if len(body)>MAX_RPC:
                raise Hold('RPC_RESPONSE_TOO_LARGE')
            reply = json.loads(body)
            if (not isinstance(reply,dict) or reply.get('jsonrpc')!='2.0'
                    or reply.get('id')!=self.request_id or 'error' in reply or 'result' not in reply):
                raise Hold('RPC_REJECTED_OR_INVALID')
            return reply['result']
        except Hold:
            raise
        except (OSError,ValueError,TypeError,http.client.HTTPException,UnicodeError):
            raise Hold('KODI_TRANSPORT_OR_RESPONSE_FAILED') from None
        finally:
            conn.close()


def require_cricky(rpc):
    profile = rpc.call('Profiles.GetCurrentProfile')
    if not isinstance(profile,dict) or profile.get('label')!='Cricky':
        raise Hold('CRICKY_REQUIRED')


def require_idle(rpc):
    if rpc.call('Player.GetActivePlayers') != []:
        raise Hold('PLAYER_NOT_IDLE')


def require_addon(rpc):
    details = rpc.call('Addons.GetAddonDetails', {'addonid':ADDON,'properties':['version','enabled']})
    addon = details.get('addon') if isinstance(details,dict) else None
    if not isinstance(addon,dict) or addon.get('addonid')!=ADDON or addon.get('version')!=VERSION or addon.get('enabled') is not True:
        raise Hold('LIVE_ADDON_VERSION_OR_ENABLEMENT_MISMATCH')


def source_class(value):
    if not isinstance(value,str) or not value:
        return 'unavailable'
    try:
        # Never print host/path/query; only the transport category.
        scheme = urlsplit(value).scheme.lower()
    except ValueError:
        return 'unavailable'
    return ('opaque HTTP' if scheme in ('http','https') else 'plugin' if scheme=='plugin'
            else 'SMB' if scheme=='smb' else 'local/other')


def metadata_status(item, kind):
    """Metadata can be attached separately by the player. Never certify content."""
    expected = FIXTURES[kind]
    required = {'title':expected['title']}
    if kind == 'movie':
        required['year'] = expected['year']
    else:
        required.update(showtitle=expected['showname'],season=expected['season'],episode=expected['episode'])
    missing = False
    for field, want in required.items():
        got = item.get(field)
        if got is None or got == '' or type(got) is int and got <= 0:
            missing = True
        elif type(want) is str and (not isinstance(got,str) or got.strip().casefold()!=want.casefold()):
            return 'MISMATCH'
        elif type(want) is int and (type(got) is not int or got!=want):
            return 'MISMATCH'
    return 'INCOMPLETE' if missing else 'MATCH (metadata only)'


def observe(rpc, kind, timeout=45, clock=time.monotonic, sleep=time.sleep):
    deadline = clock()+timeout
    while clock()<deadline:
        require_cricky(rpc)
        active = rpc.call('Player.GetActivePlayers')
        if not isinstance(active,list):
            raise Hold('INVALID_PLAYER_RESPONSE')
        if active:
            if len(active)!=1 or not isinstance(active[0],dict) or active[0].get('type')!='video' or type(active[0].get('playerid')) is not int:
                raise Hold('UNEXPECTED_ACTIVE_PLAYER')
            playerid = active[0]['playerid']
            result = rpc.call('Player.GetItem',{'playerid':playerid,'properties':['title','year','showtitle','season','episode','file']})
            item = result.get('item') if isinstance(result,dict) else None
            if not isinstance(item,dict):
                raise Hold('PLAYING_ITEM_UNAVAILABLE')
            require_cricky(rpc)
            playlist = rpc.call('Playlist.GetProperties',{'playlistid':1,'properties':['size']})
            size = playlist.get('size') if isinstance(playlist,dict) else None
            if type(size) is not int or size<0:
                raise Hold('PLAYLIST_STATE_UNAVAILABLE')
            print('  active video observed: True')
            print('  player metadata: '+metadata_status(item,kind))
            print('  source classification: '+source_class(item.get('file')))
            print('  multiple video playlist items: '+str(size>1))
            print('  provider identity/provenance: NOT PROVEN')
            return
        sleep(1)
    print('  active video observed: False (direct request did not start within observation window)')


def launch(rpc, routes, kind, observe_fn=observe):
    """Exactly one route; no automatic stop, retry, fallback or profile change."""
    require_cricky(rpc)
    require_addon(rpc)
    require_idle(rpc)
    require_cricky(rpc)
    route = routes[kind]
    # Routes must originate in the confirmed backup contract, not arbitrary input.
    p = urlsplit(route)
    if p.scheme!='plugin' or p.netloc!=ADDON or p.fragment:
        raise Hold('UNEXPECTED_ROUTE')
    if rpc.call('Player.Open',{'item':{'file':route}})!='OK':
        raise Hold('PLAYER_OPEN_NOT_ACKNOWLEDGED')
    print('  Player.Open acknowledged')
    observe_fn(rpc,kind)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--backup',required=True)
    parser.add_argument('--supervised',action='store_true',help='Permit one ordinary playback request at a time in idle Cricky')
    args=parser.parse_args()
    print('PETFLIX supervised adult request proof')
    try:
        with zipfile.ZipFile(args.backup) as z:
            routes=load(z)
        if not routes:
            raise Hold('NO_REVIEWED_DIRECT_REQUEST')
        if not args.supervised:
            print('Offline preparation only; no Xbox request made.')
            return 0
        if not sys.stdin.isatty():
            raise Hold('INTERACTIVE_TERMINAL_REQUIRED')
        print('Trusted home LAN only. Keep Xbox in Cricky, supervise the screen, and do not switch profiles.')
        print('Only test a title you can lawfully play through your existing service.')
        name=input('Kodi HTTP username [kodi]: ').strip() or 'kodi'
        password=getpass.getpass('Kodi HTTP password: ')
        rpc=Kodi(name,password)
        del password
        if rpc.call('JSONRPC.Ping')!='pong':
            raise Hold('KODI_PING_FAILED')
        require_cricky(rpc)
        require_addon(rpc)
        for kind in FIXTURES:
            if kind not in routes:
                continue
            if input('Play '+LABELS[kind]+' in idle Cricky? [y/N]: ').strip().lower()!='y':
                print(kind+': SKIPPED')
                continue
            print(kind+' supervised playback:')
            print('  Keep the TV visible; if an unexpected title starts, stop it manually.')
            launch(rpc,routes,kind)
            input('Stop playback / dismiss any dialog manually, then press Enter: ')
            require_cricky(rpc)
            require_idle(rpc)
        print('Completed supervised adult check. No child permission, deployment, or configuration changed.')
        return 0
    except Hold as exc:
        print('HOLD: '+str(exc)+'. No automatic retry. Check the Xbox if a request was already sent.')
        return 1
    except (Exception,KeyboardInterrupt):
        print('HOLD: proof could not complete. No automatic retry. Check the Xbox if a request was already sent.')
        return 1


if __name__=='__main__':
    raise SystemExit(main())
