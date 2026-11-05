import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from l4d2_converter import unity_title_update as tu


class Response(io.BytesIO):
    def __init__(self, data, url, headers=None):
        super().__init__(data)
        self.url = url
        self.headers = headers or {}

    def geturl(self):
        return self.url


class UnityTitleUpdateTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.cache = Path(self.temp.name)
        data = bytearray(2048)
        data[:4] = b'LIVE'
        data[0x344:0x348] = bytes.fromhex('000B0000')
        data[0x354:0x358] = bytes.fromhex(tu.MEDIA_ID)
        data[0x35c:0x360] = bytes.fromhex(tu.BASE_VERSION)
        data[0x360:0x364] = bytes.fromhex(tu.TITLE_ID)
        self.package = bytes(data)
        self.catalog = {'MediaIDS': [{'MediaID': tu.MEDIA_ID, 'Updates': [
            {'TitleUpdateID': tu.UPDATE_ID, 'Version': '6', 'BaseVersion': tu.BASE_VERSION,
             'hash': 'This is deliberately NOT a whole-file SHA1'}]}]}
        self.addCleanup(patch.stopall)
        patch.object(tu, 'PACKAGE_SIZE', len(data)).start()
        patch.object(tu, 'PACKAGE_SHA256', hashlib.sha256(data).hexdigest()).start()

    def opener(self, package=None, headers=None, final_url=None):
        def request(url):
            if url == tu.INFO_URL:
                return Response(json.dumps(self.catalog).encode(), url)
            self.assertEqual(url, tu.DOWNLOAD_URL)
            return Response(self.package if package is None else package,
                            final_url or url, headers)
        return request

    def test_import_verified_package_then_use_offline(self):
        source=self.cache/'user-selected-update'
        source.write_bytes(self.package)
        with patch.object(tu,'_open',side_effect=AssertionError('Import must not use network')):
            result=tu.import_title_update(source,self.cache/'saved')
            self.assertTrue(result['imported'])
            self.assertEqual(Path(result['path']).read_bytes(),self.package)
            self.assertTrue(tu.obtain_title_update(self.cache/'saved')['cached'])
        self.assertEqual(source.read_bytes(),self.package)

    def test_bad_import_keeps_valid_cache(self):
        target=self.cache/tu.PACKAGE_NAME;target.write_bytes(self.package)
        source=self.cache/'bad-import';source.write_bytes(b'not a title update')
        with self.assertRaises(ValueError):tu.import_title_update(source,self.cache)
        self.assertEqual(target.read_bytes(),self.package)
        self.assertEqual(list(self.cache.glob('.import-tu-*')),[])

    def test_import_existing_cache_is_safe(self):
        target=self.cache/tu.PACKAGE_NAME;target.write_bytes(self.package)
        tu.import_title_update(target,self.cache)
        self.assertEqual(target.read_bytes(),self.package)

    def test_verified_download_and_offline_cache(self):
        with patch.object(tu, '_open', side_effect=self.opener()) as request:
            result = tu.obtain_title_update(self.cache)
            self.assertFalse(result['cached'])
            self.assertEqual(request.call_count, 2)
        self.assertEqual(Path(result['path']).read_bytes(), self.package)
        with patch.object(tu, '_open', side_effect=AssertionError('Cache must work offline')):
            self.assertTrue(tu.obtain_title_update(self.cache)['cached'])

    def test_corrupt_cache_is_replaced_only_after_validation(self):
        target = self.cache / tu.PACKAGE_NAME
        target.write_bytes(b'bad cache')
        with patch.object(tu, '_open', side_effect=self.opener()):
            tu.obtain_title_update(self.cache)
        self.assertEqual(target.read_bytes(), self.package)

    def test_reject_truncated_oversized_and_wrong_hash(self):
        for data in (self.package[:-1], self.package+b'x', self.package[:-1]+b'x'):
            with self.subTest(size=len(data)):
                with patch.object(tu, '_open', side_effect=self.opener(data)):
                    with self.assertRaises(ValueError):
                        tu.obtain_title_update(self.cache)
                self.assertEqual(list(self.cache.iterdir()), [])

    def test_failed_refresh_preserves_existing_file(self):
        target = self.cache / tu.PACKAGE_NAME
        target.write_bytes(b'old bytes')
        with patch.object(tu, '_open', side_effect=self.opener(b'bad')):
            with self.assertRaises(ValueError):
                tu.obtain_title_update(self.cache)
        self.assertEqual(target.read_bytes(), b'old bytes')
        self.assertEqual(len(list(self.cache.iterdir())), 1)

    def test_reject_changed_media_or_revision(self):
        for key, value in (('MediaID', '00000000'), ('Version', '7'), ('BaseVersion', '00000004')):
            catalog = json.loads(json.dumps(self.catalog))
            if key == 'MediaID':
                catalog['MediaIDS'][0][key] = value
            else:
                catalog['MediaIDS'][0]['Updates'][0][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                tu.validate_catalog(catalog)

    def test_reject_foreign_identity_even_with_matching_hash(self):
        data = bytearray(self.package)
        data[0x360:0x364] = bytes.fromhex('12345678')
        with patch.object(tu, 'PACKAGE_SHA256', hashlib.sha256(data).hexdigest()):
            with patch.object(tu, '_open', side_effect=self.opener(bytes(data))):
                with self.assertRaisesRegex(ValueError, 'not the supported'):
                    tu.obtain_title_update(self.cache)

    def test_reject_bad_content_length(self):
        with patch.object(tu, '_open', side_effect=self.opener(headers={'Content-Length': '2'})):
            with self.assertRaises(ValueError):
                tu.obtain_title_update(self.cache)
        self.assertEqual(list(self.cache.iterdir()), [])

    def test_reject_html_listing(self):
        with patch.object(tu, '_open', return_value=Response(b'<html>Error</html>', tu.INFO_URL)):
            with self.assertRaises(ValueError):
                tu.obtain_title_update(self.cache)

    def test_redirect_restrictions(self):
        for url in ('http://xboxunity.net/download', 'https://example.com/file',
                    'https://user@xboxunity.net/file', 'https://xboxunity.net:8443/file'):
            with self.subTest(url=url), self.assertRaises(ValueError):
                tu._UnityRedirect().redirect_request(None, None, 302, '', {}, url)
        with patch.object(tu, '_open', side_effect=self.opener(final_url='https://example.com/file')):
            with self.assertRaises(ValueError):
                tu.obtain_title_update(self.cache)

    def test_deadline(self):
        with self.assertRaises(TimeoutError):
            tu._read(io.BytesIO(b'x'), 1, -1)
