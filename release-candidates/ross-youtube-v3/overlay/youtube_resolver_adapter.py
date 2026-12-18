"""Offline-testable adapter for a dedicated, version-verified player client.

Caller must establish the installed source fingerprint and child-only client
context before invoking. Never pass a shared or adult client.
"""
from youtube_verified_stream import direct_stream


def resolve_client(client, channel, video, guard):
    captured = []
    original = client.request
    def observe(*args, **kwargs):
        guard()
        if kwargs.get('has_auth') is not False:
            raise ValueError('Unverified anonymous request')
        response = original(*args, **kwargs)
        guard()
        if kwargs.get('error_title') == 'Player request failed':
            source = direct_stream(response, channel, video)
            if source:
                captured.append(source)
        return response
    try:
        guard()
        if client.logged_in:
            return None
        client.request = observe
        client.load_stream_info(video_id=video, ask_for_quality=False,
                                audio_only=False, incognito=True, use_mpd=False)
        guard()
        # Never use the merged resolver result or a manifest as provenance.
        return captured[0] if captured else None
    except Exception:
        return None
    finally:
        client.request = original
        captured.clear()
