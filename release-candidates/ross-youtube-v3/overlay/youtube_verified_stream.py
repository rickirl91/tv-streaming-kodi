"""Conservative progressive stream selection; no network or player calls."""
from urllib.parse import urlsplit
from youtube_identity import verified_response


def direct_stream(response, channel, video):
    if not verified_response(response, video, channel):
        return None
    formats = response['streamingData'].get('formats')
    if not isinstance(formats, list) or len(formats) > 100:
        return None
    candidates = []
    for item in formats:
        if not isinstance(item, dict):
            continue
        # Known combined audio/video MP4 formats only.
        if type(item.get('itag')) is not int or item['itag'] not in (18, 22):
            continue
        mime = item.get('mimeType')
        if not isinstance(mime, str) or not mime.startswith('video/mp4;') or 'avc1' not in mime or 'mp4a' not in mime:
            continue
        url = item.get('url')
        if not isinstance(url, str) or len(url) > 16384 or any(ord(c) <= 32 or ord(c) >= 127 or c in '|\\' for c in url):
            continue
        try:
            parsed = urlsplit(url)
            if (parsed.scheme != 'https' or not parsed.hostname
                    or not parsed.hostname.endswith('.googlevideo.com')
                    or parsed.username is not None or parsed.password is not None
                    or parsed.port is not None or parsed.fragment
                    or parsed.path != '/videoplayback' or not parsed.query):
                continue
        except ValueError:
            continue
        candidates.append((item['itag'], url))
    return max(candidates)[1] if candidates else None
