"""Candidate preparation contract. No player calls or persistent stream URLs.

resolve_verified must be a trusted adapter that validates every contributing
provider response before stream extraction. Generic resolver output is not
sufficient. No production adapter is enabled by this module.
"""
import time
from youtube_playback_grant import PlaybackGrant


def prepare(channel, video, profile, request, resolve_verified, clock=time.monotonic):
    grant = PlaybackGrant(profile, clock)
    try:
        if getattr(request, 'schema_version', None) != 3:
            return None
        selection = grant.begin(channel, video)
        if selection is None:
            return None
        params = {'channel': channel, 'video': video}
        response = request('playback-grant', params, nonce=selection['nonce'])
        if not grant.consume(response):
            return None
        version = response['policyVersion']
        source = resolve_verified(channel, video)
        if not isinstance(source, str) or not source or profile() != 'ross':
            return None
        # Resolution can take longer than the initial grant. Reauthorize
        # after resolution, before handing anything to the watchdog.
        selection = grant.begin(channel, video)
        if selection is None:
            return None
        start = grant.pending[3]
        response = request('playback-grant', params, nonce=selection['nonce'])
        if not grant.consume(response) or response['policyVersion'] != version:
            return None
        deadline = start + (response['expiresAt'] - response['issuedAt']) / 1000
        if clock() >= deadline or profile() != 'ross':
            return None
        return {'channel': channel, 'video': video, 'source': source,
                'version': version, 'deadline': deadline}
    except Exception:
        return None
    finally:
        grant.cancel()
