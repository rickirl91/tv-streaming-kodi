"""Validate provider response identity before accepting Ross streams.

Pure validation only; does not resolve, authorize or dispatch playback.
"""
import re


def verified_response(response, video, channel):
    if not isinstance(video, str) or not re.fullmatch(r"[A-Za-z0-9_-]{11}", video):
        return False
    if not isinstance(channel, str) or not re.fullmatch(r"UC[A-Za-z0-9_-]{22}", channel):
        return False
    if not isinstance(response, dict):
        return False
    details = response.get("videoDetails")
    status = response.get("playabilityStatus")
    streams = response.get("streamingData")
    if not all(isinstance(x, dict) for x in (details, status, streams)):
        return False
    return (
        details.get("videoId") == video
        and details.get("channelId") == channel
        and status.get("status") == "OK"
        and not status.get("desktopLegacyAgeGateReason")
        and details.get("isLive") is not True
        and details.get("isLiveContent") is not True
        and details.get("isPrivate") is not True
        and bool(streams)
    )
