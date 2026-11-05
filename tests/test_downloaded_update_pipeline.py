import hashlib,json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from contextlib import contextmanager
from l4d2_converter.loader_patcher import LoaderPatcher
from l4d2_converter import downloaded_title_update as d
sha=lambda b:hashlib.sha256(b).hexdigest()
class DownloadedPipelineTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name);self.game=self.root/'game';self.game.mkdir();self.bundle=self.root/'bundle';self.bundle.mkdir()
        (self.game/'default.xex').write_bytes(b'original');(self.game/'left4dead2').mkdir()
        for n in(0,1):(self.game/f'left4dead2/zip{n}.360.zip').write_bytes(b'reference')
        self.manifest={'schema':1,'update_source':'verified-xboxunity','patch_id':'test','files':[{'path':'default.xex','original_sha256':sha(b'original'),'target_sha256':sha(b'updated-loader'),'target_bytes':14,'variants':[]}]}
        self.save();self.patcher=LoaderPatcher(self.bundle)
        self.addCleanup(patch.stopall);patch('l4d2_converter.loader_patcher.emulator_running',return_value=False).start()
    def save(self):(self.bundle/'manifest.json').write_text(json.dumps(self.manifest))
    def test_inspection_needs_no_update_or_network(self):
        with patch.object(d,'obtain_title_update',side_effect=AssertionError('No network')):
            self.assertEqual(self.patcher.inspect(self.game)['status'],'ready')
        self.assertFalse((self.game/'.leave2-loader').exists())
    def test_unknown_target_rejected_before_download(self):
        (self.game/'default.xex').write_bytes(b'unknown')
        with patch.object(d,'obtain_title_update')as download:
            with self.assertRaisesRegex(ValueError,'Unknown or modified'):self.patcher.apply(self.game)
            download.assert_not_called()
        self.assertEqual((self.game/'default.xex').read_bytes(),b'unknown')
    def test_cache_only_missing_update_fails_without_game_changes(self):
        self.patcher.runtime_cache=self.root/'empty-cache';self.patcher.runtime_download=False
        with patch.object(d,'obtain_title_update')as download:
            with self.assertRaisesRegex(ValueError,'cached title update is required'):self.patcher.apply(self.game)
            download.assert_not_called()
        self.assertEqual((self.game/'default.xex').read_bytes(),b'original')
        self.assertFalse((self.game/'.leave2-loader').exists())
    def test_cache_only_invalid_update_fails_without_game_changes(self):
        self.patcher.runtime_cache=self.root/'cache';self.patcher.runtime_cache.mkdir();self.patcher.runtime_download=False
        (self.patcher.runtime_cache/d.PACKAGE_NAME).write_bytes(b'not an official update')
        with self.assertRaises(ValueError):self.patcher.apply(self.game)
        self.assertEqual((self.game/'default.xex').read_bytes(),b'original')
    def test_prepare_requires_verified_staging(self):
        with self.assertRaisesRegex(ValueError,'staged'):self.patcher.prepare(self.game)
    def test_source_changed_after_staging_is_refused(self):
        self.patcher._runtime_data={'default.xex':{'before':sha(b'original'),'data':b'updated-loader'}}
        (self.game/'default.xex').write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError,'changed while staging'):self.patcher.prepare(self.game)
    def test_completed_install_never_downloads(self):
        (self.game/'default.xex').write_bytes(b'updated-loader')
        with patch.object(d,'obtain_title_update',side_effect=AssertionError('No network')):
            self.assertEqual(self.patcher.apply(self.game)['status'],'already-installed')
        self.assertTrue((self.game/'left4dead2/addons').is_dir())
    def test_verified_staging_keeps_transactional_restore(self):
        @contextmanager
        def staged(p,g,progress):
            p._runtime_data={'default.xex':{'before':sha(b'original'),'data':b'updated-loader'}};p._runtime_meta={'source':'owned synthetic test'}
            try:yield
            finally:p._runtime_data=None
        with patch.object(d,'staged_update',staged):self.assertEqual(self.patcher.apply(self.game)['status'],'installed')
        self.assertEqual(self.patcher.restore(self.game)['status'],'restored')
        self.assertEqual((self.game/'default.xex').read_bytes(),b'original')
    def test_invalid_tool_report_is_refused(self):
        from types import SimpleNamespace
        for stdout in('not json','{"schema_version":1,"status":"error"}','{"schema_version":2,"status":"ok"}'):
            with self.subTest(stdout=stdout),patch.object(d.subprocess,'run',return_value=SimpleNamespace(returncode=0,stdout=stdout,stderr='')):
                with self.assertRaises(ValueError):d.run_json(['owned-test'])
    def test_executable_integrity_is_required(self):
        self.patcher.manifest['tools']={'patch':{'path':'tool.exe','sha256':sha(b'expected')}}
        (self.bundle/'tool.exe').write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError,'integrity'):d.tool(self.patcher,'patch')
