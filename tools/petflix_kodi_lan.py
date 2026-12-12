"""Private LAN transport adapted from the existing Xbox diagnostics client."""
import base64
from datetime import datetime, timezone
import ipaddress
import json
import subprocess
import urllib.parse
import urllib.request

ENDPOINT = 'http://192.168.0.32:8081/jsonrpc'
ALLOWED = frozenset((
    'JSONRPC.Ping', 'Application.GetProperties', 'Profiles.GetCurrentProfile',
    'Profiles.GetProfiles', 'Addons.GetAddons', 'GUI.GetProperties',
    'XBMC.GetInfoLabels', 'XBMC.GetInfoBooleans', 'Player.GetActivePlayers',
    'Files.PrepareDownload',
))
LOGS = ('special://logpath/kodi.log', 'special://logpath/kodi.old.log')


def lan_endpoint(address, port):
    ip = ipaddress.IPv4Address(address)
    networks = ('192.168.0.0/16', '10.0.0.0/8', '172.16.0.0/12')
    if not any(ip in ipaddress.IPv4Network(network) for network in networks) or not 1 <= port <= 65535:
        raise ValueError('An authorized private IPv4 endpoint is required')
    return f'http://{ip}:{port}/jsonrpc'

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        raise ValueError('Redirect refused')

def stamp():
    return datetime.now(timezone.utc).isoformat()

def password_prompt(address='192.168.0.32'):
    # stdout is captured directly, never printed, persisted, or passed in argv/env.
    script = ('text returned of (display dialog "Kodi Xbox diagnostics: enter the '
        f'HTTP password for kodi at {address}. It stays in memory only." '
        'default answer "" with hidden answer buttons {"Cancel", "Connect"} '
        'default button "Connect" giving up after 120)')
    result = subprocess.run(['osascript', '-e', script], capture_output=True, timeout=125)
    if result.returncode:
        raise RuntimeError('Password prompt cancelled or unavailable')
    password = result.stdout.decode().rstrip('\r\n')
    if not password:
        raise RuntimeError('No password supplied')
    return password

class Client:
    def __init__(self, password, endpoint=ENDPOINT):
        parsed = urllib.parse.urlsplit(endpoint)
        if endpoint != lan_endpoint(parsed.hostname, parsed.port):
            raise ValueError('Unexpected authorized endpoint')
        self.endpoint = endpoint
        self.origin = ('http', parsed.hostname, parsed.port)
        self.authorization = 'Basic ' + base64.b64encode(('kodi:' + password).encode()).decode()
        self.opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
        self.sequence = 0

    def request(self, url, data=None, limit=16 * 1024 * 1024):
        parsed = urllib.parse.urlsplit(url)
        if (parsed.scheme, parsed.hostname, parsed.port) != self.origin or parsed.username or parsed.password:
            raise ValueError('Only the authorised Xbox origin is allowed')
        req = urllib.request.Request(url, data=data, headers={
            'Authorization': self.authorization, 'Content-Type': 'application/json'})
        with self.opener.open(req, timeout=6) as response:
            raw = response.read(limit + 1)
        if len(raw) > limit:
            raise ValueError('Response size limit exceeded')
        return raw

    def call(self, method, params=None):
        if method not in ALLOWED:
            raise ValueError('Read-only method allowlist refused this call')
        if method == 'Files.PrepareDownload' and (params or {}).get('path') not in LOGS:
            raise ValueError('Only the current and previous session logs may be requested')
        self.sequence += 1
        body = dict(jsonrpc='2.0', id=self.sequence, method=method)
        if params is not None:
            body['params'] = params
        result = json.loads(self.request(self.endpoint, json.dumps(body).encode()))
        if result.get('id') != self.sequence or result.get('jsonrpc') != '2.0':
            raise ValueError('Unexpected RPC response')
        return result
