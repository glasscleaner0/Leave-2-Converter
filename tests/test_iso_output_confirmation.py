from pathlib import Path
import sys,tempfile,unittest,tkinter as tk
from tkinter import ttk
from unittest.mock import patch
from l4d2_converter.iso_output_confirmation import choose_iso_output,confirm_nonstandard_iso
from l4d2_converter.containers import ContainerOptions,command
from l4d2_converter.container_gui import ContainerPage


class IsoOutputConfirmation(unittest.TestCase):
    def test_accept_appends_and_decline_requires_separate_consent(self):
        for first,second,expected in [(True,False,('test.iso',False)),(False,True,('test',True)),(False,False,None)]:
            with self.subTest(first=first,second=second),patch('l4d2_converter.iso_output_confirmation.messagebox.askyesno',return_value=first),patch('l4d2_converter.iso_output_confirmation.confirm_nonstandard_iso',return_value=second)as warning:
                self.assertEqual(choose_iso_output(None,'test'),expected)
                self.assertEqual(warning.call_count,0 if first else 1)

    def test_iso_suffix_case_and_empty_input_need_no_prompt(self):
        with patch('l4d2_converter.iso_output_confirmation.messagebox.askyesno')as ask:
            for value in ('test.iso','test.ISO',''):
                self.assertEqual(choose_iso_output(None,value),(value,False))
            ask.assert_not_called()

    def test_explicit_consent_preserves_name_and_output_protection(self):
        with tempfile.TemporaryDirectory()as temp:
            root=Path(temp);source=root/'input';source.write_bytes(b'synthetic')
            options=ContainerOptions(sys.executable,'Create ISO',str(source),str(root/'custom.bin'),allow_non_iso_output=True)
            self.assertEqual(Path(command(options)[3]).name,'custom.bin')
            (root/'custom.bin').write_bytes(b'preserve')
            with self.assertRaisesRegex(ValueError,'already exists'):command(options)
            self.assertEqual((root/'custom.bin').read_bytes(),b'preserve')


class IsoOutputGui(unittest.TestCase):
    def setUp(self):
        self.root=tk.Tk();self.root.withdraw();self.addCleanup(self.root.destroy)
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.page=ContainerPage(ttk.Frame(self.root),Path(self.temp.name));self.addCleanup(self.page.destroy)
        self.page.values['action'].set('Create ISO');self.page.values['output'].set('custom')

    def test_cancel_never_starts_job_or_saves_settings(self):
        with patch('l4d2_converter.iso_output_confirmation.choose_iso_output',return_value=None),patch('l4d2_converter.container_gui.command')as validate,patch('l4d2_converter.container_gui.threading.Thread')as thread:
            self.page.launch()
        validate.assert_not_called();thread.assert_not_called()
        self.assertFalse(self.page.running);self.assertFalse(self.page.settings_path.exists())

    def test_user_consent_is_forwarded_to_conversion(self):
        for choice in [('custom.iso',False),('custom',True)]:
            with self.subTest(choice=choice),patch('l4d2_converter.iso_output_confirmation.choose_iso_output',return_value=choice),patch('l4d2_converter.container_gui.command')as validate,patch('l4d2_converter.container_gui.threading.Thread'):
                self.page.launch()
                options=validate.call_args.args[0]
                self.assertEqual((options.output,options.allow_non_iso_output),choice)
                self.page.running=False

    def test_warning_has_exact_buttons_and_cancel_is_available(self):
        self.root.deiconify();self.root.update()
        self.root.deiconify();self.root.update()
        def dismiss():
            def buttons(widget):
                result=[]
                for child in widget.winfo_children():
                    if isinstance(child,ttk.Button):result.append(child)
                    result.extend(buttons(child))
                return result
            dialog=next(w for w in self.root.winfo_children()if isinstance(w,tk.Toplevel))
            found={b.cget('text'):b for b in buttons(dialog)}
            self.assertEqual(set(found),{'Proceed Anyway','Cancel'})
            found['Cancel'].invoke()
        self.root.after(100,dismiss)
        self.assertFalse(confirm_nonstandard_iso(self.root))
