"""Confirm nonstandard ISO filenames before any conversion or settings writes."""
from pathlib import Path
import tkinter as tk
from tkinter import ttk, messagebox


def confirm_nonstandard_iso(parent):
    dialog=tk.Toplevel(parent)
    dialog.title('ISO compatibility warning')
    dialog.transient(parent.winfo_toplevel())
    dialog.resizable(False,False)
    accepted=False
    def close(proceed=False):
        nonlocal accepted
        accepted=proceed
        dialog.destroy()
    frame=ttk.Frame(dialog,padding=18);frame.pack(fill='both',expand=True)
    ttk.Label(frame,text='The output filename does not end in .iso.\n\nThis may cause compatibility issues. Programs such as Aurora may not recognize the file as an ISO.',wraplength=430).pack(anchor='w')
    buttons=ttk.Frame(frame);buttons.pack(fill='x',pady=(18,0))
    ttk.Button(buttons,text='Proceed Anyway',command=lambda:close(True)).pack(side='left')
    cancel=ttk.Button(buttons,text='Cancel',command=close);cancel.pack(side='right')
    dialog.protocol('WM_DELETE_WINDOW',close)
    dialog.bind('<Escape>',lambda _:close())
    dialog.wait_visibility();dialog.grab_set();cancel.focus_set()
    dialog.wait_window()
    return accepted


def choose_iso_output(parent,output):
    """Return (filename, explicit nonstandard consent), or None to cancel."""
    if not output.strip() or Path(output.strip()).suffix.lower()=='.iso':
        return output,False
    if messagebox.askyesno('Add ISO file extension?',
            'The output filename does not end in .iso.\n\nWould you like to automatically append the .iso file extension?',
            parent=parent,default=messagebox.YES):
        return output.strip()+'.iso',False
    if confirm_nonstandard_iso(parent):return output,True
    return None
