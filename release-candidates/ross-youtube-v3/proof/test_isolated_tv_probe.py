"""Offline diagnostic tests, using literal synthetic source and fixed responses."""
import hashlib
import json
import unittest
from unittest.mock import patch

import isolated_tv_probe as tv
import isolated_web_probe as base
from test_isolated_web_probe import Response, Transport, SOURCE, MP4

RAW = b"""
raise AssertionError('must never execute source')
class YouTubeRequestClient:
    CLIENTS = {
        '_common': {'json': {'contentCheckOk': True, 'racyCheckOk': True}},
        'tv': {
            '_id': {'client_id': 7, 'client_name': 'TVHTML5', 'client_version': 'fixture',
                    'device_make':'fixture', 'device_model':'TV', 'os_name':'OS',
                    'os_version':'1', 'platform':'TV'},
            '_auth_type': 'tv',
            '_auth_user_agent': 'not permitted',
            'url': V1_API_URL,
            'json': {'context': {'client': {
                'clientName':'{_id[client_name]}','clientVersion':'{_id[client_version]}',
                'deviceMake':'{_id[device_make]}','deviceModel':'{_id[device_model]}',
                'osName':'{_id[os_name]}','osVersion':'{_id[os_version]}','platform':'{_id[platform]}'}}},
            'headers': {'User-Agent':'fixture browser',
                        'X-YouTube-Client-Name':'{_id[client_id]}',
                        'X-YouTube-Client-Version':'{_id[client_version]}'}
        }
    }
"""
PLAYER = b"""
raise AssertionError('must never execute source')
class YouTubePlayerClient:
    def __init__(self, clients):
        self._client_groups = (
            ('custom', clients if clients else ()),
            ('auth_enabled|initial_request|no_playable_streams', ('tv_unplugged', 'tv')),
        )
"""


def response(**overrides):
    data = {'playabilityStatus': {'status': 'OK'},
            'videoDetails': {'videoId': tv.SAMPLE_VIDEO, 'channelId': tv.SAMPLE_CHANNEL},
            'streamingData': {'formats': [{'itag':18,
                  'mimeType':'video/mp4; codecs="avc1, mp4a"', 'url':SOURCE}]}}
    data.update(overrides)
    return data


class TVProbeTests(unittest.TestCase):
    def setUp(self):
        for module, name, raw in [(base, 'SOURCE_SHA256', RAW), (tv, 'PLAYER_SHA256', PLAYER)]:
            p = patch.object(module, name, hashlib.sha256(raw).hexdigest())
            p.start()
            self.addCleanup(p.stop)

    def simulate(self, meta):
        a = Transport([Response(json.dumps(meta).encode(), base.ENDPOINT)])
        b = Transport([Response(MP4, SOURCE, status=206, content_type='video/mp4',
                                Content_Range='bytes 0-23/300')])
        with patch.object(base, 'fresh_transport', side_effect=[a,b]) as transport:
            result = tv.tv_probe(RAW, PLAYER)
        return result, a.requests, b.requests, transport.call_count

    def test_extracts_only_pinned_actual_playback_template(self):
        client, headers = tv.extract_tv_template(RAW, PLAYER)
        self.assertEqual('TVHTML5', client['clientName'])
        self.assertEqual('TV', client['platform'])
        self.assertEqual('fixture browser', headers['User-Agent'])
        for req, player in [(RAW+b' ', PLAYER), (RAW, PLAYER+b' ')]:
            with self.assertRaises(base.ProbeFailure):
                tv.extract_tv_template(req, player)

    def test_wrong_player_group_rejected_even_with_matching_fingerprint(self):
        changed = PLAYER.replace(b"'tv_unplugged', 'tv'", b"'tv_embed', 'tv'")
        with patch.object(tv, 'PLAYER_SHA256', hashlib.sha256(changed).hexdigest()):
            with self.assertRaises(base.ProbeFailure):
                tv.extract_tv_template(RAW, changed)

    def test_required_auth_rejected_even_with_matching_fingerprint(self):
        changed = RAW.replace(b"'_auth_type': 'tv',", b"'_auth_type': 'tv', '_auth_required': True,")
        with patch.object(base, 'SOURCE_SHA256', hashlib.sha256(changed).hexdigest()):
            with self.assertRaises(base.ProbeFailure):
                tv.extract_tv_template(changed, PLAYER)

    def test_previous_refused_video_and_other_sample_never_request(self):
        with patch.object(base, 'fresh_transport') as fresh:
            self.assertEqual('PREVIOUSLY_REFUSED_SAMPLE', tv.tv_probe(RAW,PLAYER,video=tv.REFUSED_WEB_SAMPLE))
            self.assertEqual('DIAGNOSTIC_SAMPLE_REQUIRED', tv.tv_probe(RAW,PLAYER,channel='UC'+'z'*22))
            fresh.assert_not_called()

    def test_verified_identity_range_and_no_auth_or_bypass_flags(self):
        result, calls, media, n = self.simulate(response())
        self.assertEqual('VERIFIED_MEDIA_RANGE', result)
        self.assertEqual(2, n)
        self.assertEqual(1, len(calls))
        req = calls[0]
        body = json.loads(req.data)
        self.assertEqual(tv.SAMPLE_VIDEO, body['videoId'])
        self.assertEqual('TVHTML5', body['context']['client']['clientName'])
        self.assertFalse(body['contentCheckOk'])
        self.assertFalse(body['racyCheckOk'])
        self.assertNotIn('user', body)
        self.assertFalse({'authorization','cookie','proxy-authorization'} &
                         {k.lower() for k,_ in req.header_items()})
        self.assertEqual(SOURCE, media[0].full_url)

    def test_denial_never_attempts_another_client_or_media(self):
        for status in ('LOGIN_REQUIRED','AGE_CHECK_REQUIRED','UNPLAYABLE','CONTENT_NOT_AVAILABLE_IN_THIS_APP'):
            result, calls, media, n = self.simulate(response(playabilityStatus={'status':status}))
            self.assertNotEqual('VERIFIED_MEDIA_RANGE', result)
            self.assertEqual(1, len(calls))
            self.assertEqual([], media)
            self.assertEqual(1, n)

    def test_positive_identity_without_progressive_formats_is_diagnostic_only(self):
        cases = [
            ({'adaptiveFormats':[{'url':SOURCE}]}, 'PROVIDER_OK_ADAPTIVE_ONLY'),
            ({'formats':[{'signatureCipher':SOURCE}]}, 'PROVIDER_OK_CIPHERED_FORMAT'),
            ({'formats':[{'itag':99,'url':SOURCE}]}, 'PROVIDER_OK_NO_ACCEPTABLE_PROGRESSIVE_FORMAT'),
            ({'serverAbrStreamingUrl':SOURCE}, 'PROVIDER_OK_MANIFEST_OR_SABR'),
            ({}, 'PROVIDER_OK_NO_STREAM_DATA'),
        ]
        for stream, expected in cases:
            result, _, media, n = self.simulate(response(streamingData=stream))
            self.assertEqual(expected, result)
            self.assertEqual([], media)
            self.assertEqual(1, n)
            self.assertNotIn(SOURCE, result)

    def test_identity_mismatch_never_reports_format_availability(self):
        result, _, media, _ = self.simulate(response(videoDetails={
            'videoId':tv.SAMPLE_VIDEO,'channelId':'UC'+'z'*22},
            streamingData={'adaptiveFormats':[{'url':SOURCE}]}))
        self.assertEqual('IDENTITY_MISMATCH', result)
        self.assertEqual([], media)


if __name__ == '__main__':
    unittest.main(verbosity=2)
