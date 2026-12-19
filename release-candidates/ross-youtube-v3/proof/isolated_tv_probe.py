"""One independent supervised diagnostic of the installed ordinary TV template.

No alternate-client retries, no login, no stream access on restriction, and no
retesting the sample already refused by the WEB route. No production activation.
"""
import argparse
import ast
import hashlib
import sys
from pathlib import Path

import isolated_web_probe as base

PLAYER_RELATIVE = Path('resources/lib/youtube_plugin/youtube/client/player_client.py')
PLAYER_SHA256 = '13414f91dc671304b1d6d2eda6d7fe3ef4e55811b99db82d824b7c19c8c91ba5'
PLAYER_LIMIT = 256 * 1024
REFUSED_WEB_SAMPLE = 'jNQXAC9IVRw'
# One openly licensed, independently identified diagnostic sample. This is
# parent-side feasibility only, never Ross's allowlist or a generic resolver.
SAMPLE_VIDEO = 'YE7VzlLtp-4'
SAMPLE_CHANNEL = 'UCSMOQeBJ2RAnuFungnQOxLg'


def _class(raw, name):
    tree = ast.parse(raw)
    node, = [n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == name]
    return node


def _assignment(nodes, name):
    value, = [n.value for n in nodes if isinstance(n, ast.Assign)
              and any(isinstance(t, ast.Name) and t.id == name for t in n.targets)]
    return value


def _member(node, name):
    if not isinstance(node, ast.Dict):
        raise ValueError()
    value, = [v for k, v in zip(node.keys, node.values)
              if isinstance(k, ast.Constant) and k.value == name]
    return value


def _initial_tv_group(raw):
    cls = _class(raw, 'YouTubePlayerClient')
    init, = [n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name == '__init__']
    groups, = [n.value for n in init.body if isinstance(n, ast.Assign)
               and any(isinstance(t, ast.Attribute) and t.attr == '_client_groups'
                       and isinstance(t.value, ast.Name) and t.value.id == 'self'
                       for t in n.targets)]
    for group in groups.elts:
        if isinstance(group, ast.Tuple) and len(group.elts) == 2:
            tag = ast.literal_eval(group.elts[0])
            if tag == 'auth_enabled|initial_request|no_playable_streams':
                return ast.literal_eval(group.elts[1])
    raise ValueError()


def extract_tv_template(request_source, player_source):
    if (len(request_source) > base.MAX_SOURCE
            or hashlib.sha256(request_source).hexdigest() != base.SOURCE_SHA256
            or len(player_source) > PLAYER_LIMIT
            or hashlib.sha256(player_source).hexdigest() != PLAYER_SHA256):
        raise base.ProbeFailure('SOURCE_MISMATCH')
    try:
        # The installed player's normal initial group includes tv, unlike the
        # WEB metadata-client experiment. Never run or import the source.
        if _initial_tv_group(player_source) != ('tv_unplugged', 'tv'):
            raise ValueError()
        cls = _class(request_source, 'YouTubeRequestClient')
        clients = _assignment(cls.body, 'CLIENTS')
        tv = _member(clients, 'tv')
        # Original template declares token type tv, but does not require auth.
        # Do not read _common, _API_KEYS, login state or auth user agent.
        keys = {k.value for k in tv.keys if isinstance(k, ast.Constant)}
        if '_auth_required' in keys or '_disabled' in keys:
            raise ValueError()
        if ast.literal_eval(_member(tv, '_auth_type')) != 'tv':
            raise ValueError()
        ident = ast.literal_eval(_member(tv, '_id'))
        if ident['client_name'] != 'TVHTML5' or ident['client_id'] != 7:
            raise ValueError()
        literal = ast.literal_eval(_member(tv, 'json'))
        if set(literal) != {'context'} or set(literal['context']) != {'client'}:
            raise ValueError()
        c = literal['context']['client']
        allowed = {'clientName', 'clientVersion', 'deviceMake', 'deviceModel',
                   'osName', 'osVersion', 'platform'}
        if set(c) != allowed:
            raise ValueError()
        client = {k: v.format(_id=ident) for k, v in c.items()}
        if client['clientName'] != 'TVHTML5' or client['platform'] != 'TV':
            raise ValueError()
        h = ast.literal_eval(_member(tv, 'headers'))
        required = {'User-Agent', 'X-YouTube-Client-Name', 'X-YouTube-Client-Version'}
        if set(h) != required:
            raise ValueError()
        headers = {k: v.format(_id=ident) for k, v in h.items()}
        return client, headers
    except Exception:
        raise base.ProbeFailure('SOURCE_UNSUPPORTED') from None


def inspect_tv_response(response, channel, video):
    outcome, source = base.inspect_response(response, channel, video)
    if outcome != 'NO_VERIFIED_PROGRESSIVE_STREAM':
        return outcome, source
    # More precise fixed labels only after identity/playability validation.
    # Do not fetch a manifest, cipher, adaptive stream or non-approved format.
    streams = response.get('streamingData')
    if not isinstance(streams, dict) or not streams:
        return 'PROVIDER_OK_NO_STREAM_DATA', None
    formats = streams.get('formats')
    if isinstance(formats, list) and any(
            isinstance(f, dict) and (f.get('signatureCipher') or f.get('cipher'))
            for f in formats[:100]):
        return 'PROVIDER_OK_CIPHERED_FORMAT', None
    if isinstance(formats, list) and formats:
        return 'PROVIDER_OK_NO_ACCEPTABLE_PROGRESSIVE_FORMAT', None
    adaptive = streams.get('adaptiveFormats')
    if isinstance(adaptive, list) and adaptive:
        return 'PROVIDER_OK_ADAPTIVE_ONLY', None
    if any(streams.get(k) for k in ('dashManifestUrl', 'hlsManifestUrl', 'serverAbrStreamingUrl')):
        return 'PROVIDER_OK_MANIFEST_OR_SABR', None
    return 'PROVIDER_OK_NO_STREAM_DATA', None


def tv_probe(request_source, player_source, channel=SAMPLE_CHANNEL, video=SAMPLE_VIDEO, region='IE'):
    if video == REFUSED_WEB_SAMPLE:
        return 'PREVIOUSLY_REFUSED_SAMPLE'
    if (channel, video) != (SAMPLE_CHANNEL, SAMPLE_VIDEO):
        return 'DIAGNOSTIC_SAMPLE_REQUIRED'
    def factory(raw, vid, reg):
        return base.build_player_request(*extract_tv_template(raw, player_source), vid, reg)
    return base.probe(request_source, channel, video, region,
                      request_factory=factory, inspector=inspect_tv_response)


def main():
    parser = argparse.ArgumentParser(description='Parent-supervised single ordinary TV-client diagnostic')
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--backup')
    source.add_argument('--addon-root')
    parser.add_argument('--region', default='IE')
    args = parser.parse_args()
    try:
        if args.backup:
            req = base.source_from_backup(args.backup)
            player = base.source_from_backup(args.backup, PLAYER_RELATIVE, PLAYER_LIMIT)
        else:
            req = base.source_from_addon(args.addon_root)
            player = base.source_from_addon(args.addon_root, PLAYER_RELATIVE, PLAYER_LIMIT)
        outcome = tv_probe(req, player, region=args.region.upper())
    except base.ProbeFailure:
        outcome = 'SOURCE_UNAVAILABLE'
    print('PETFLIX TV resolver proof:', outcome)
    return 0 if outcome == 'VERIFIED_MEDIA_RANGE' else 1


if __name__ == '__main__':
    sys.exit(main())
