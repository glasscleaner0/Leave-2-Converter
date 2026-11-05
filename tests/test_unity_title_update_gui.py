from pathlib import Path
import tkinter as tk
from tkinter import ttk
import unittest
from unittest.mock import Mock, patch
from l4d2_converter.loader_patch_gui import LoaderPatchPage


class ImmediateThread:
    def __init__(self, target, daemon):
        self.target = target

    def start(self):
        self.target()


class UnityGuiTests(unittest.TestCase):
    def setUp(self):
        self.root = tk.Tk()
        self.root.withdraw()
        self.addCleanup(self.root.destroy)
        self.page = LoaderPatchPage(ttk.Frame(self.root), Path(__file__).resolve().parents[1])
        self.page.backend = Mock()
        self.page.backend.inspect.return_value = {'status': 'ready'}
        self.page.game.set('test game')
        self.addCleanup(patch.stopall)
        patch('l4d2_converter.loader_patch_gui.threading.Thread', ImmediateThread).start()
        patch('l4d2_converter.loader_patch_gui.messagebox.askyesno', return_value=True).start()
        self.download = patch('l4d2_converter.unity_title_update.obtain_title_update').start()
        self.root.update_idletasks()

    def test_download_failure_never_applies_patch(self):
        self.page.backend.apply.side_effect = ValueError('Download failed')
        self.page.start('apply')
        self.page.backend.inspect.assert_called_once_with('test game')
        self.page.backend.apply.assert_called_once()
        self.assertTrue(self.page.backend.runtime_download)
        self.assertEqual(self.page.events.get()[0], 'error')

    def test_patch_automatically_allows_download(self):
        self.page.start('apply')
        self.download.assert_not_called()
        self.page.backend.apply.assert_called_once()
        self.assertTrue(self.page.backend.runtime_download)

    def test_already_installed_does_not_download(self):
        self.page.backend.inspect.return_value = {'status': 'already-installed'}
        self.page.start('apply')
        self.download.assert_not_called()

    def test_import_needs_no_game_and_does_not_patch_or_download(self):
        self.page.game.set('')
        with patch('l4d2_converter.unity_title_update.import_title_update') as importer:
            self.page.start('import','my update')
        importer.assert_called_once()
        self.assertEqual(importer.call_args.args[0],'my update')
        self.download.assert_not_called()
        self.page.backend.apply.assert_not_called()
        self.page.backend.inspect.assert_not_called()

    def test_import_picker_cancel_does_nothing(self):
        with patch('l4d2_converter.loader_patch_gui.filedialog.askopenfilename',return_value='') as picker:
            self.page.import_update()
        picker.assert_called_once()
        self.assertFalse(self.page.running)
        self.page.backend.apply.assert_not_called()
