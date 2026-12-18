"""Parent-only Uploads catalogue and policy check. No playback dispatch."""
import json
import hashlib
import secrets
import time
import re
import socket
import ssl
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, build_opener

from lease_guard import LeaseGuard
from ross_lease_http import NoRedirect

CHANNEL_ID = re.compile(r'UC[A-Za-z0-9_-]{22}')
VIDEO_ID = re.compile(r'[A-Za-z0-9_-]{11}')
PAGE = re.compile(r'[A-Za-z0-9_=-]{1,256}')
BEARER = re.compile(r'[A-Za-z0-9_-]{43,128}')


class ReaderDiagnostic(ValueError):
    """Fixed, safe-to-display text for the configuration path."""


def network_error(reason):
    if isinstance(reason, ssl.SSLCertVerificationError):
        return 'Xbox rejected the HTTPS certificate.'
    if isinstance(reason, ssl.SSLError):
        return 'Xbox could not complete TLS.'
    if isinstance(reason, socket.gaierror):
        return 'Xbox could not resolve the Worker hostname.'
    if isinstance(reason, TimeoutError):
        return 'The Worker request timed out.'
    return 'Xbox could not connect to the Worker.'


def client(origin, credential, opener=None, *, schema_version=2, allow_grant=False):
    if type(schema_version) is not int or schema_version not in (2,3):
        raise ReaderDiagnostic('Unsupported catalogue protocol.')
    try:
        url = urlsplit(origin)
        valid_origin = (url.scheme == 'https' and url.hostname and url.username is None
                        and url.password is None and url.port is None and not url.query
                        and not url.fragment and url.path in ('', '/'))
    except ValueError:
        valid_origin = False
    if not valid_origin:
        raise ReaderDiagnostic('Enter the HTTPS Worker origin only, without an API path or explicit port.')
    if not BEARER.fullmatch(credential):
        raise ReaderDiagnostic('The reader input is incomplete or contains extra characters. Copy the full reader token again.')
    endpoint = 'https://' + url.netloc + ('/api/kodi/youtube/v3/pilot/' if schema_version==3 else '/api/kodi/youtube/pilot/')
    connection = opener or build_opener(NoRedirect())

    def request(action, params=None, nonce=None):
        if schema_version==3:
            params=dict(params or {})
            if action=='playback-probe' or (action=='playback-grant' and allow_grant is True):
                if set(params)!={'channel','video'} or not isinstance(params['channel'],str) or not isinstance(params['video'],str) or not CHANNEL_ID.fullmatch(params['channel']) or not VIDEO_ID.fullmatch(params['video']) or not isinstance(nonce,str) or not BEARER.fullmatch(nonce):
                    raise ReaderDiagnostic('Invalid diagnostic selection.')
            else:
                if action not in ('channels','wall') or nonce is not None:
                    raise ReaderDiagnostic('V3 catalogue preview has no playback authorization.')
                params.setdefault('scope','home')
                if params['scope'] not in ('home','discover'):
                    raise ReaderDiagnostic('Invalid catalogue scope.')
        headers = {'Authorization': 'Bearer ' + credential,
                   'User-Agent': 'TVStreaming-Ross-Catalogue/0.5.28'}
        if nonce:
            headers['X-Policy-Nonce'] = nonce
        request_url = endpoint + action + ('?' + urlencode(params) if params else '')
        try:
            with connection.open(Request(request_url, headers=headers), timeout=12) as result:
                if result.status != 200:
                    raise ReaderDiagnostic('Worker returned HTTP %d.' % result.status)
                if (result.headers.get_content_type() != 'application/json'
                        or 'no-store' not in result.headers.get('Cache-Control', '')):
                    raise ReaderDiagnostic('Worker response failed JSON or no-store validation.')
                raw = result.read(65537)
        except HTTPError as exc:
            with exc:
                if exc.code == 403 and b'error code: 1010' in exc.read(512).lower():
                    raise ReaderDiagnostic('Cloudflare rejected the client before the Worker ran (1010).') from None
                if 300 <= exc.code < 400:
                    raise ReaderDiagnostic('The HTTPS endpoint redirected the request.') from None
                if exc.code in (401, 403):
                    raise ReaderDiagnostic('Reader access denied (HTTP %d). Check the token and test policy.' % exc.code) from None
                raise ReaderDiagnostic('Worker returned HTTP %d.' % exc.code) from None
        except URLError as exc:
            raise ReaderDiagnostic(network_error(exc.reason)) from None
        except OSError as exc:
            raise ReaderDiagnostic(network_error(exc)) from None
        if len(raw) > 65536:
            raise ReaderDiagnostic('Worker response exceeded the size limit.')
        try:
            value = json.loads(raw)
        except (ValueError, UnicodeError):
            raise ReaderDiagnostic('Worker returned invalid JSON.') from None
        if not isinstance(value, dict):
            raise ReaderDiagnostic('Worker returned an unexpected response shape.')
        return value
    request.schema_version=schema_version
    request.cache_identity=hashlib.sha256((origin.rstrip('/')+'\0'+credential+'\0'+str(schema_version)).encode('utf-8')).hexdigest()
    return request


def verify_selection(request, channel, video):
    if getattr(request,'schema_version',2)==3:return False
    if not CHANNEL_ID.fullmatch(channel) or not VIDEO_ID.fullmatch(video):
        return False
    lease = LeaseGuard()
    nonce = lease.begin(video)['nonce']
    response = request('check', {'channel': channel, 'video': video}, nonce=nonce)
    return lease.accept(200, response)


def show(dialog, gui, guard):
    guard()
    origin = dialog.input('Offline test Worker HTTPS origin')
    if not origin:
        return
    credential = dialog.input('Disposable reader credential', option=gui.ALPHANUM_HIDE_INPUT)
    if not credential:
        return
    try:
        request = client(origin.strip(), credential)
        guard()
        channels = request('channels').get('channels', [])
        guard()
        if not channels or len(channels) > 50:
            dialog.ok('YouTube pilot', 'No approved test channels.')
            return
        choice = dialog.select('Your Channels · supervised preview', [item['title'] for item in channels])
        if choice < 0:
            return
        channel = channels[choice]
        if not CHANNEL_ID.fullmatch(channel['channelId']):
            return
        current = None
        while True:
            guard()
            params = {'channel': channel['channelId']}
            if current:
                params['page'] = current
            page = request('uploads', params)
            guard()
            if page.get('channel') != channel['channelId'] or not isinstance(page.get('videos'), list):
                raise ValueError('Unexpected catalogue response.')
            videos = page['videos']
            if len(videos) > 50:
                raise ValueError('Unexpected catalogue response.')
            next_page = page.get('nextPage')
            actions = ['Refresh latest uploads']
            if isinstance(next_page, str) and PAGE.fullmatch(next_page) and next_page != current:
                actions.append('Next page')
            index = dialog.select(channel['title'], [item['title'] for item in videos] + actions)
            if index < 0:
                return
            if index == len(videos):
                current = None
            elif index > len(videos):
                current = next_page
            else:
                guard()
                result = verify_selection(request, channel['channelId'], videos[index]['id'])
                guard()
                dialog.ok('Video policy check', 'Approved by the test policy.' if result else 'Video unavailable.')
    except Exception:
        dialog.ok('YouTube pilot', 'Catalogue or policy unavailable. Check the test service from the parent profile.')


def probe_selection(request,channel,video,clock=time.monotonic):
    """Diagnostic only: never return a playable URL or call the player."""
    if getattr(request,'schema_version',2)!=3 or not isinstance(channel,str) or not CHANNEL_ID.fullmatch(channel) or not isinstance(video,str) or not VIDEO_ID.fullmatch(video):return False
    nonce=secrets.token_urlsafe(32);start=clock()
    try:
        response=request('playback-probe',{'channel':channel,'video':video},nonce=nonce)
        issued=response.get('issuedAt');expires=response.get('expiresAt');version=response.get('policyVersion')
        return (response.get('probeOnly') is True and response.get('authorized') is True
                and response.get('channelId')==channel and response.get('videoId')==video and response.get('nonce')==nonce
                and type(version) is int and 1<=version<2**53 and type(issued) is int and type(expires) is int
                and 0<expires-issued<=15000 and 0<=clock()-start<(expires-issued)/1000)
    except Exception:return False
