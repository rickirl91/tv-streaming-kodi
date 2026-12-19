"""Offline regression tests for the standalone proof; no external requests."""
import hashlib
import io
import json
import ssl
import tempfile
import unittest
import zipfile
from email.message import Message
from pathlib import Path
from unittest.mock import patch
from urllib import error, request

import isolated_web_probe as p

VIDEO = 'a1234567890'
CHANNEL = 'UC' + 'x' * 22
SOURCE = 'https://r1.googlevideo.com/videoplayback?fixture=not-a-real-url'
RAW = b"""
raise AssertionError('must never execute source')
class YouTubeRequestClient:
    CLIENTS = {
        '_common': {'json': {'contentCheckOk': True, 'racyCheckOk': True}},
        'web': {
            '_id': {'client_id': 1, 'client_name': 'WEB', 'client_version': 'fixture'},
            '_auth_type': False,
            'headers': {'User-Agent': 'fixture browser',
                        'X-YouTube-Client-Name': '{_id[client_id]}',
                        'X-YouTube-Client-Version': '{_id[client_version]}'}
        }
    }
"""
MP4 = b'\x00\x00\x00\x18ftypisom' + b'\0' * 12


def provider(**changes):
    data = {'playabilityStatus': {'status': 'OK'},
            'videoDetails': {'videoId': VIDEO, 'channelId': CHANNEL},
            'streamingData': {'formats': [{'itag': 18,
                                           'mimeType': 'video/mp4; codecs="avc1, mp4a"',
                                           'url': SOURCE}]}}
    for key, value in changes.items():
        data[key].update(value)
    return data


class Response(io.BytesIO):
    def __init__(self, body, url, status=200, content_type='application/json', **headers):
        super().__init__(body)
        self.url = url
        self.status = status
        self.headers = Message()
        self.headers['Content-Type'] = content_type
        for key, value in headers.items():
            self.headers[key.replace('_', '-')] = value

    def geturl(self):
        return self.url


class Transport:
    def __init__(self, responses):
        self.responses = iter(responses)
        self.requests = []

    def open(self, req, timeout):
        self.requests.append(req)
        assert 0 < timeout <= 8
        response = next(self.responses)
        if isinstance(response, Exception):
            raise response
        return response


class ProbeTest(unittest.TestCase):
    def setUp(self):
        self.fingerprint = patch.object(p, 'SOURCE_SHA256', hashlib.sha256(RAW).hexdigest())
        self.fingerprint.start()
        self.addCleanup(self.fingerprint.stop)

    def simulate(self, metadata=None, media=None, **kwargs):
        if metadata is None:
            metadata = provider()
        if not isinstance(metadata, (Response, Exception)):
            metadata = Response(json.dumps(metadata).encode(), p.ENDPOINT)
        if media is None:
            media = Response(MP4, SOURCE, status=206, content_type='video/mp4',
                             Content_Range='bytes 0-23/300')
        a, b = Transport([metadata]), Transport([media])
        with patch.object(p, 'fresh_transport', side_effect=[a, b]) as fresh:
            result = p.probe(RAW, CHANNEL, VIDEO, **kwargs)
        return result, a.requests, b.requests, fresh.call_count

    def test_exact_fingerprint_and_source_never_executes(self):
        client, headers = p.extract_web_template(RAW)
        self.assertEqual('WEB', client['clientName'])
        self.assertEqual('1', headers['X-YouTube-Client-Name'])
        with self.assertRaises(p.ProbeFailure):
            p.extract_web_template(RAW + b' ')

    def test_template_with_auth_is_rejected(self):
        bad = RAW.replace(b"'_auth_type': False", b"'_auth_type': True")
        with patch.object(p, 'SOURCE_SHA256', hashlib.sha256(bad).hexdigest()):
            with self.assertRaises(p.ProbeFailure):
                p.extract_web_template(bad)

    def test_request_has_no_auth_cookie_bypass_or_personal_state(self):
        req = p.player_request(RAW, VIDEO, 'IE')
        body = json.loads(req.data)
        self.assertEqual(p.ENDPOINT, req.full_url)
        self.assertEqual('POST', req.method)
        self.assertEqual(VIDEO, body['videoId'])
        self.assertEqual('IE', body['context']['client']['gl'])
        self.assertFalse(body['contentCheckOk'])
        self.assertFalse(body['racyCheckOk'])
        self.assertNotIn('user', body)
        self.assertNotIn('visitorData', body['context']['client'])
        self.assertFalse({'authorization', 'cookie', 'proxy-authorization'} &
                         {k.lower() for k, _ in req.header_items()})

    def test_fresh_transport_no_proxy_auth_cookies_redirect_or_tls_keylog(self):
        a, b = p.fresh_transport(), p.fresh_transport()
        self.assertIsNot(a, b)
        for handler in a.handlers:
            self.assertNotIsInstance(handler, (request.HTTPCookieProcessor,
                                               request.HTTPBasicAuthHandler,
                                               request.ProxyBasicAuthHandler))
            if isinstance(handler, request.ProxyHandler):
                self.assertFalse(handler.proxies)
        tls, = [h for h in a.handlers if isinstance(h, request.HTTPSHandler)]
        self.assertTrue(tls._context.check_hostname)
        self.assertEqual(ssl.CERT_REQUIRED, tls._context.verify_mode)
        self.assertIsNone(tls._context.keylog_filename)
        redirect, = [h for h in a.handlers if isinstance(h, request.HTTPRedirectHandler)]
        self.assertIsNone(redirect.redirect_request(None, None, 302, '', {}, SOURCE))

    def test_positive_range_exact_source_fresh_transports(self):
        result, calls, media, n = self.simulate()
        self.assertEqual('VERIFIED_MEDIA_RANGE', result)
        self.assertEqual(2, n)
        self.assertEqual(p.ENDPOINT, calls[0].full_url)
        self.assertEqual(SOURCE, media[0].full_url)
        self.assertEqual('bytes=0-4095', media[0].get_header('Range'))
        self.assertNotIn('Cookie', media[0].headers)
        self.assertNotIn('Authorization', media[0].headers)

    def test_identity_mismatch_no_media(self):
        for changed in [{'videoId': 'z1234567890'}, {'channelId': 'UC' + 'z' * 22}]:
            with self.subTest(changed=changed):
                result, _, media, n = self.simulate(provider(videoDetails=changed))
                self.assertEqual('IDENTITY_MISMATCH', result)
                self.assertEqual([], media)
                self.assertEqual(1, n)

    def test_provider_restrictions_never_attempt_media(self):
        for fields in [{'status': 'LOGIN_REQUIRED'}, {'status': 'AGE_CHECK_REQUIRED'},
                       {'status': 'UNPLAYABLE'}, {'desktopLegacyAgeGateReason': 'restricted'},
                       {'ageGate': True}, {'playableInEmbed': False}]:
            with self.subTest(fields=fields):
                result, _, media, n = self.simulate(provider(playabilityStatus=fields))
                self.assertNotEqual('VERIFIED_MEDIA_RANGE', result)
                self.assertEqual([], media)
                self.assertEqual(1, n)

    def test_denial_classification_redacts_provider_reason_and_never_falls_back(self):
        cases = [
            ('LOGIN_REQUIRED', 'Sign in to confirm you’re not a bot. ' + SOURCE, 'PROVIDER_BOT_CHECK'),
            ('LOGIN_REQUIRED', 'Sign in to confirm your age. ' + SOURCE, 'PROVIDER_AGE_OR_CONTENT_CHECK'),
            ('LOGIN_REQUIRED', SOURCE, 'PROVIDER_LOGIN_REQUIRED'),
            ('CONTENT_NOT_AVAILABLE_IN_THIS_APP', SOURCE, 'PROVIDER_CLIENT_UNSUPPORTED'),
            ('UNPLAYABLE', 'Not available in your country. ' + SOURCE, 'PROVIDER_REGION_RESTRICTED'),
            ('UNPLAYABLE', SOURCE, 'PROVIDER_UNPLAYABLE'),
            ('UNKNOWN', SOURCE, 'PROVIDER_DENIED_OR_UNAVAILABLE'),
        ]
        for status, reason, expected in cases:
            with self.subTest(status=status):
                result, _, media, n = self.simulate(provider(playabilityStatus={'status':status,'reason':reason}))
                self.assertEqual(expected, result)
                self.assertNotIn(SOURCE, result)
                self.assertEqual([], media)
                self.assertEqual(1, n)

    def test_live_and_private_fail_closed(self):
        for key in ('isLive', 'isLiveContent', 'isPrivate', 'isAgeRestricted'):
            with self.subTest(key=key):
                result, _, media, _ = self.simulate(provider(videoDetails={key: True}))
                self.assertNotEqual('VERIFIED_MEDIA_RANGE', result)
                self.assertEqual([], media)

    def test_no_cipher_manifest_non_mp4_or_bad_host(self):
        for item in [{'itag': 18, 'signatureCipher': SOURCE},
                     {'itag': 137, 'url': SOURCE, 'mimeType': 'video/mp4; avc1 mp4a'},
                     {'itag': 18, 'url': 'https://googlevideo.com.evil.test/videoplayback?a=b',
                      'mimeType': 'video/mp4; avc1 mp4a'}]:
            with self.subTest(item=item):
                result, _, media, _ = self.simulate(provider(streamingData={'formats': [item]}))
                self.assertEqual('NO_VERIFIED_PROGRESSIVE_STREAM', result)
                self.assertEqual([], media)

    def test_bad_media_status_wrong_url_content_or_range(self):
        for response in [
            Response(MP4, SOURCE, status=200, content_type='video/mp4'),
            Response(MP4, SOURCE + 'x', status=206, content_type='video/mp4',
                     Content_Range='bytes 0-23/300'),
            Response(MP4, SOURCE, status=206, content_type='text/html', Content_Range='bytes 0-23/300'),
            Response(MP4, SOURCE, status=206, content_type='video/mp4', Content_Range='bytes 1-24/300'),
            Response(b'x' * 24, SOURCE, status=206, content_type='video/mp4', Content_Range='bytes 0-23/300'),
        ]:
            with self.subTest():
                self.assertEqual('MEDIA_RANGE_UNAVAILABLE', self.simulate(media=response)[0])

    def test_provider_failure_has_no_fallback(self):
        response = error.HTTPError(p.ENDPOINT, 403, 'private detail', {}, io.BytesIO())
        result, _, media, n = self.simulate(metadata=response)
        self.assertEqual('PROVIDER_HTTP_403', result)
        self.assertEqual([], media)
        self.assertEqual(1, n)

    def test_media_exception_is_sanitized(self):
        result, _, _, _ = self.simulate(media=RuntimeError(SOURCE))
        self.assertEqual('PROBE_FAILED', result)
        self.assertNotIn(SOURCE, result)

    def test_guard_failure_prevents_request(self):
        with patch.object(p, 'fresh_transport') as fresh:
            def cancel():
                raise RuntimeError(SOURCE)
            result = p.probe(RAW, CHANNEL, VIDEO, guard=cancel)
        self.assertEqual('PROBE_FAILED', result)
        fresh.assert_not_called()

    def test_wrong_source_and_invalid_id_prevent_request(self):
        with patch.object(p, 'fresh_transport') as fresh:
            self.assertEqual('SOURCE_MISMATCH', p.probe(RAW + b' ', CHANNEL, VIDEO))
            self.assertEqual('INVALID_INPUT', p.probe(RAW, 'bad', VIDEO))
            self.assertEqual('INVALID_INPUT', p.probe(RAW, CHANNEL, 'bad'))
        fresh.assert_not_called()

    def test_backup_reads_only_one_source_member(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'backup.zip'
            name = 'addons/plugin.video.youtube/' + p.SOURCE_RELATIVE.as_posix()
            with zipfile.ZipFile(path, 'w') as archive:
                archive.writestr(name, RAW)
                archive.writestr('settings.xml', 'not accessed')
            self.assertEqual(RAW, p.source_from_backup(path))
            with zipfile.ZipFile(path, 'a') as archive:
                archive.writestr('second/' + name, RAW)
            with self.assertRaises(p.ProbeFailure):
                p.source_from_backup(path)


if __name__ == '__main__':
    unittest.main(verbosity=2)
