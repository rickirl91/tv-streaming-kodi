"""Supervised, resolve-and-range-read proof only; NOT a Kodi playback route.

Reads a fingerprinted installed YouTube request-client template as data. Does not
import the YouTube add-on, instantiate its clients, read settings, or access its
network session. Never performs a login, client fallback, cipher or age bypass.
"""
import argparse
import ast
import hashlib
import json
import re
import ssl
import sys
import time
import zipfile
from pathlib import Path
from urllib import error, request

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'overlay'))
from youtube_verified_stream import direct_stream

SOURCE_SHA256 = '27905410d64069c1d1f6ee2ddc5eabc08dff089fdbccc1920f731d0b55826fdf'
SOURCE_RELATIVE = Path('resources/lib/youtube_plugin/youtube/client/request_client.py')
ENDPOINT = 'https://www.youtube.com/youtubei/v1/player'
MAX_SOURCE = 128 * 1024
MAX_JSON = 4 * 1024 * 1024
RANGE_BYTES = 4096
VIDEO_RE = re.compile(r'[A-Za-z0-9_-]{11}')
CHANNEL_RE = re.compile(r'UC[A-Za-z0-9_-]{22}')


class NoRedirect(request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


class ProbeFailure(Exception):
    """Only fixed outcome codes, never network messages or payloads."""


def extract_web_template(raw):
    if len(raw) > MAX_SOURCE or hashlib.sha256(raw).hexdigest() != SOURCE_SHA256:
        raise ProbeFailure('SOURCE_MISMATCH')
    try:
        tree = ast.parse(raw)
        cls, = [node for node in tree.body if isinstance(node, ast.ClassDef)
                and node.name == 'YouTubeRequestClient']
        clients, = [node.value for node in cls.body if isinstance(node, ast.Assign)
                    and any(isinstance(t, ast.Name) and t.id == 'CLIENTS'
                            for t in node.targets)]
        web, = [value for key, value in zip(clients.keys, clients.values)
                if isinstance(key, ast.Constant) and key.value == 'web']
        template = ast.literal_eval(web)
        ident = template['_id']
        if (template['_auth_type'] is not False or template.get('_auth_required')
                or ident['client_name'] != 'WEB' or ident['client_id'] != 1):
            raise ValueError()
        # Copy only the literal anonymous WEB identity and its three headers.
        # Deliberately do not use _common (contentCheckOk/racyCheckOk=True).
        allowed = ('User-Agent', 'X-YouTube-Client-Name', 'X-YouTube-Client-Version')
        headers = {key: template['headers'][key].format(_id=ident) for key in allowed}
        return {'clientName': ident['client_name'],
                'clientVersion': ident['client_version']}, headers
    except Exception:
        raise ProbeFailure('SOURCE_UNSUPPORTED') from None


def source_from_addon(root, relative=SOURCE_RELATIVE, limit=MAX_SOURCE):
    try:
        with (Path(root) / relative).open('rb') as f:
            return f.read(limit + 1)
    except OSError:
        raise ProbeFailure('SOURCE_UNAVAILABLE') from None


def source_from_backup(path, relative=SOURCE_RELATIVE, limit=MAX_SOURCE):
    # Read only one source file, never extract the backup or inspect settings,
    # databases, cookies, credentials, or other family data.
    suffix = 'plugin.video.youtube/' + relative.as_posix()
    try:
        with zipfile.ZipFile(path) as archive:
            members = [info for info in archive.infolist()
                       if info.filename == suffix or info.filename.endswith('/' + suffix)]
            if len(members) != 1 or members[0].file_size > limit:
                raise ProbeFailure('SOURCE_UNAVAILABLE')
            with archive.open(members[0]) as source:
                return source.read(limit + 1)
    except (OSError, zipfile.BadZipFile, RuntimeError):
        raise ProbeFailure('SOURCE_UNAVAILABLE') from None


def player_request(raw, video, region):
    return build_player_request(*extract_web_template(raw), video, region)


def build_player_request(client, headers, video, region):
    if not VIDEO_RE.fullmatch(video) or not re.fullmatch(r'[A-Z]{2}', region):
        raise ProbeFailure('INVALID_INPUT')
    payload = {
        'videoId': video,
        'context': {'client': dict(client, hl='en_US', gl=region),
                    'request': {'useSsl': True}},
        'contentCheckOk': False,
        'racyCheckOk': False,
    }
    headers.update({'Content-Type': 'application/json', 'Accept': 'application/json',
                    'Accept-Encoding': 'identity'})
    return request.Request(ENDPOINT, data=json.dumps(payload).encode('utf-8'),
                           headers=headers, method='POST')


def fresh_transport():
    # No ProxyHandler from environment, no cookies, no auth handlers, no shared
    # opener, no redirect, no requests.Session or adult add-on import.
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.load_default_certs()
    if not ctx.check_hostname or ctx.verify_mode != ssl.CERT_REQUIRED:
        raise ProbeFailure('TLS_NOT_VERIFIED')
    return request.build_opener(request.ProxyHandler({}), NoRedirect(),
                                request.HTTPSHandler(context=ctx, debuglevel=0))


def read_bounded(response, limit, guard):
    data = bytearray()
    while len(data) <= limit:
        guard()
        chunk = response.read(min(65536, limit + 1 - len(data)))
        if not chunk:
            break
        data.extend(chunk)
    guard()
    if len(data) > limit:
        raise ProbeFailure('RESPONSE_TOO_LARGE')
    return bytes(data)


def classify_denial(status):
    """Emit only allowlisted categories, never provider-supplied strings."""
    code = status.get('status')
    reason = status.get('reason')
    # Language is requested as en_US; text classification is advisory only.
    # Unknown/localized reasons are deliberately not echoed.
    reason = reason[:512].lower().replace('’', "'") if isinstance(reason, str) else ''
    if code in ('AGE_CHECK_REQUIRED', 'CONTENT_CHECK_REQUIRED') or (
            'confirm your age' in reason or 'age-restricted' in reason
            or 'age restricted' in reason):
        return 'PROVIDER_AGE_OR_CONTENT_CHECK'
    if 'not a bot' in reason or 'not a robot' in reason:
        return 'PROVIDER_BOT_CHECK'
    if 'not available in your country' in reason or 'not available in your region' in reason:
        return 'PROVIDER_REGION_RESTRICTED'
    if code == 'LOGIN_REQUIRED':
        return 'PROVIDER_LOGIN_REQUIRED'
    if code == 'CONTENT_NOT_AVAILABLE_IN_THIS_APP':
        return 'PROVIDER_CLIENT_UNSUPPORTED'
    if code == 'LIVE_STREAM_OFFLINE':
        return 'PROVIDER_LIVE_OFFLINE'
    if code == 'UNPLAYABLE':
        return 'PROVIDER_UNPLAYABLE'
    if code == 'ERROR':
        return 'PROVIDER_ERROR'
    return 'PROVIDER_DENIED_OR_UNAVAILABLE'


def inspect_response(response, channel, video):
    # The existing direct_stream helper already checks precise video/channel,
    # provider status and conservative HTTPS progressive format/host.
    if not isinstance(response, dict):
        return 'PROVIDER_UNAVAILABLE', None
    status = response.get('playabilityStatus')
    details = response.get('videoDetails')
    micro = response.get('microformat', {})
    micro = micro.get('playerMicroformatRenderer', {}) if isinstance(micro, dict) else {}
    if not isinstance(status, dict):
        return 'PROVIDER_UNAVAILABLE', None
    if status.get('status') != 'OK':
        return classify_denial(status), None
    if not isinstance(details, dict) or not isinstance(micro, dict):
        return 'PROVIDER_UNAVAILABLE', None
    if details.get('videoId') != video or details.get('channelId') != channel:
        return 'IDENTITY_MISMATCH', None
    if (status.get('reason') or status.get('messages')
            or status.get('desktopLegacyAgeGateReason') or status.get('ageGate')
            or status.get('ageRestricted') or details.get('isAgeRestricted')
            or status.get('playableInEmbed') is False
            or details.get('isPrivate') is True or details.get('isLive') is True
            or details.get('isLiveContent') is True
            or micro.get('isUnlisted') is True or micro.get('isFamilySafe') is False):
        return 'PROVIDER_RESTRICTED', None
    source = direct_stream(response, channel, video)
    return ('SOURCE_VERIFIED', source) if source else ('NO_VERIFIED_PROGRESSIVE_STREAM', None)


def probe(raw, channel, video, region='IE', guard=lambda: None, request_factory=player_request, inspector=inspect_response):
    """One metadata request plus one range read. Returns only a fixed code.

    This cannot authorize playback. It is intentionally not called by Ross's
    service. In particular no fallback after any provider rejection.
    """
    if not isinstance(channel, str) or not CHANNEL_RE.fullmatch(channel):
        return 'INVALID_INPUT'
    if not isinstance(video, str) or not VIDEO_RE.fullmatch(video):
        return 'INVALID_INPUT'
    deadline = time.monotonic() + 30

    def check():
        guard()
        if time.monotonic() >= deadline:
            raise ProbeFailure('TIME_LIMIT')

    stage = 'PROVIDER'
    try:
        check()
        req = request_factory(raw, video, region)
        opener = fresh_transport()
        with opener.open(req, timeout=8) as resp:
            if resp.status != 200 or resp.geturl() != ENDPOINT:
                return 'PROVIDER_UNAVAILABLE'
            if resp.headers.get_content_type() != 'application/json':
                return 'PROVIDER_UNAVAILABLE'
            data = json.loads(read_bounded(resp, MAX_JSON, check))
        check()
        outcome, source = inspector(data, channel, video)
        if not source:
            return outcome
        # Same exact URL returned by the verified provider response, no
        # transformation or handoff. Fresh opener prevents provider cookies
        # or any other state carrying across to media.
        stage = 'MEDIA'
        media = request.Request(source, method='GET',
                                headers={'Range': 'bytes=0-' + str(RANGE_BYTES - 1),
                                         'Accept-Encoding': 'identity'})
        check()
        with fresh_transport().open(media, timeout=8) as resp:
            if resp.status != 206 or resp.geturl() != source:
                return 'MEDIA_RANGE_UNAVAILABLE'
            if resp.headers.get_content_type() not in ('video/mp4', 'application/octet-stream'):
                return 'MEDIA_RANGE_UNAVAILABLE'
            content_range = resp.headers.get('Content-Range', '')
            match = re.fullmatch(r'bytes 0-(\d+)/(\d+)', content_range)
            if not match or not 0 <= int(match[1]) < RANGE_BYTES or int(match[2]) <= int(match[1]):
                return 'MEDIA_RANGE_UNAVAILABLE'
            body = read_bounded(resp, RANGE_BYTES, check)
            if len(body) != int(match[1]) + 1 or len(body) < 12 or body[4:8] != b'ftyp':
                return 'MEDIA_RANGE_UNAVAILABLE'
        check()
        return 'VERIFIED_MEDIA_RANGE'
    except ProbeFailure as exc:
        # ProbeFailure codes are generated internally. Do not stringify guard
        # errors or networking exceptions (could contain source query strings).
        return exc.args[0] if exc.args[0] in {
            'SOURCE_MISMATCH', 'SOURCE_UNSUPPORTED', 'INVALID_INPUT',
            'TLS_NOT_VERIFIED', 'TIME_LIMIT', 'RESPONSE_TOO_LARGE'} else 'PROBE_FAILED'
    except error.HTTPError as exc:
        # Close without reading or printing the error body.
        code = exc.code
        exc.close()
        return stage + '_HTTP_' + str(code) if type(code) is int and 300 <= code <= 599 else stage + '_HTTP_ERROR'
    except error.URLError as exc:
        # Only the category, never str(exc) or exc.reason.
        if isinstance(exc.reason, ssl.SSLError):
            return stage + '_TLS_FAILED'
        if isinstance(exc.reason, TimeoutError):
            return stage + '_TIMEOUT'
        return stage + '_NETWORK_UNAVAILABLE'
    except (TimeoutError, ssl.SSLError) as exc:
        return stage + ('_TLS_FAILED' if isinstance(exc, ssl.SSLError) else '_TIMEOUT')
    except Exception:
        return 'PROBE_FAILED'


def main():
    parser = argparse.ArgumentParser(description='Parent-supervised YouTube resolver/range proof; no playback')
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--addon-root')
    source.add_argument('--backup')
    parser.add_argument('--video', required=True)
    parser.add_argument('--channel', required=True)
    parser.add_argument('--region', default='IE')
    args = parser.parse_args()
    try:
        raw = (source_from_addon(args.addon_root) if args.addon_root
               else source_from_backup(args.backup))
        result = probe(raw, args.channel, args.video, args.region.upper())
    except ProbeFailure:
        result = 'SOURCE_UNAVAILABLE'
    print('PETFLIX resolver proof:', result)
    return 0 if result == 'VERIFIED_MEDIA_RANGE' else 1


if __name__ == '__main__':
    sys.exit(main())
