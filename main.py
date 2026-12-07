#!/usr/bin/env python3
"""Smail 0.3.0 — Outlook-style mail client for macOS High Sierra 10.13.6.

Python 3.12, stdlib only (tkinter, imaplib, smtplib, email).
Gmail + iCloud, authenticated with app-specific / app passwords only —
never your main Google or Apple password. See README.md.

Features: multiple accounts; Inbox / Sent / Drafts / Trash / Archive /
Junk plus custom folders; read/unread, flag/star, mark read/unread;
search (subject / sender / body); sort by date / sender / subject;
compose with To / Cc / Bcc, attachments, reply, reply-all, forward;
move to folder, delete (to Trash), archive; draft saving; signatures
per account; basic rules/filters; unread counts per folder; keyboard
shortcuts; colour + photo-background themes.

v0.3.0: accounts can be added, removed, and have their app password
replaced from inside the app (File → Accounts…); Preferences works
on macOS instead of sitting greyed out; account settings live in
one place, ~/.smail/accounts.json, with passwords in the macOS
Keychain. See README and NOTES.md.

Run:  python3 main.py
"""
import os
import platform
import subprocess
import sys
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk

import accounts
import contacts
import logger
import mailcore
import rules
import signatures
import themes
from logger import error, info

VERSION = "0.3.0"

# Shortcuts: Control on Linux/Windows, Command on macOS (Tk maps the
# Command key as the "Command" modifier). Both are bound where possible.
SHORTCUTS = [
    ("<Control-n>", "new_mail"),
    ("<Command-n>", "new_mail"),
    ("<Control-r>", "reply"),
    ("<Command-r>", "reply"),
    ("<Control-R>", "reply_all"),
    ("<Command-R>", "reply_all"),
    ("<Control-f>", "forward"),
    ("<Command-f>", "forward"),
    ("<Delete>", "delete_selected"),
    ("<BackSpace>", "delete_selected"),
    ("<F5>", "refresh"),
    ("<Control-m>", "mark_read"),
    ("<Command-m>", "mark_read"),
    ("<Control-M>", "mark_unread"),
    ("<Command-M>", "mark_unread"),
    ("<Control-k>", "toggle_flag"),
    ("<Command-k>", "toggle_flag"),
    ("<Control-a>", "archive_selected"),
    ("<Command-a>", "archive_selected"),
]


def _split_addresses(text):
    """Split a comma/semicolon separated address field into a list."""
    out = []
    for part in (text or "").replace(";", ",").split(","):
        addr = part.strip()
        if addr:
            out.append(addr)
    return out


def _extract_email(header_value):
    """Return the bare email address from a From/To header value."""
    from email.utils import parseaddr
    _name, addr = parseaddr(header_value or "")
    return addr or header_value


class ComposeWindow(tk.Toplevel):
    """New Mail / Reply / Forward window. Labels above every field."""

    def __init__(self, parent, account, to="", cc="", bcc="", subject="",
                 body="", reply_to=None):
        super().__init__(parent)
        self.parent_app = parent
        self.account = account
        self.reply_to = reply_to
        self.attachments = []
        self.sent = False
        self.title("New Mail — Smail")
        self.geometry("680x600")

        ttk.Label(self, text="To:").pack(anchor="w", padx=10, pady=(10, 0))
        self.to_entry = ttk.Entry(self, width=70)
        self.to_entry.pack(fill="x", padx=10)
        self.to_entry.insert(0, to)

        ttk.Label(self, text="Cc:").pack(anchor="w", padx=10, pady=(8, 0))
        self.cc_entry = ttk.Entry(self, width=70)
        self.cc_entry.pack(fill="x", padx=10)
        self.cc_entry.insert(0, cc)

        ttk.Label(self, text="Bcc:").pack(anchor="w", padx=10, pady=(8, 0))
        self.bcc_entry = ttk.Entry(self, width=70)
        self.bcc_entry.pack(fill="x", padx=10)
        self.bcc_entry.insert(0, bcc)

        ttk.Label(self, text="Subject:").pack(anchor="w", padx=10, pady=(8, 0))
        self.subject_entry = ttk.Entry(self, width=70)
        self.subject_entry.pack(fill="x", padx=10)
        self.subject_entry.insert(0, subject)

        ttk.Label(self, text="Message:").pack(anchor="w", padx=10, pady=(8, 0))
        self.body_text = tk.Text(self, wrap="word")
        self.body_text.pack(fill="both", expand=True, padx=10, pady=(0, 6))
        self.body_text.insert("1.0", body)
        _theme = themes.load_theme()
        self.body_text.configure(
            background=_theme["reading_background"],
            foreground=_theme["text"],
            insertbackground=_theme["text"],
            selectbackground=_theme["selected_background"],
            selectforeground=_theme["selected_text"])

        attach_row = ttk.Frame(self)
        attach_row.pack(fill="x", padx=10, pady=(0, 4))
        ttk.Button(attach_row, text="Attach…",
                   command=self.add_attachment).pack(side="left")
        ttk.Button(attach_row, text="Remove Attachment",
                   command=self.remove_attachment).pack(side="left", padx=6)
        ttk.Button(attach_row, text="Contacts…",
                   command=self.pick_contact).pack(side="left")
        self.attach_list = tk.Listbox(attach_row, height=2)
        self.attach_list.pack(side="left", fill="x", expand=True, padx=6)

        self.status = ttk.Label(self, text="")
        self.status.pack(anchor="w", padx=10)

        btns = ttk.Frame(self)
        btns.pack(fill="x", padx=10, pady=(0, 10))
        ttk.Button(btns, text="Send", command=self.send).pack(side="left")
        ttk.Button(btns, text="Save Draft",
                   command=self.save_draft).pack(side="left", padx=6)
        ttk.Button(btns, text="Discard",
                   command=self.discard).pack(side="left")
        self.to_entry.focus_set()
        self.bind("<Control-Return>", lambda _e: self.send())
        self.bind("<Command-Return>", lambda _e: self.send())
        self.protocol("WM_DELETE_WINDOW", self.discard)

    # -- helpers ---------------------------------------------------------
    def _body_with_signature(self):
        body = self.body_text.get("1.0", "end").strip()
        sig = signatures.get_signature(self.account["email"])
        return signatures.append_signature(body, sig)

    def _collect_recipients(self):
        """Validate To/Cc/Bcc. Returns (to, cc, bcc) or None + status."""
        to = _split_addresses(self.to_entry.get())
        cc = _split_addresses(self.cc_entry.get())
        bcc = _split_addresses(self.bcc_entry.get())
        if not to:
            self.status.config(
                text="Error: add at least one recipient in the To field.")
            self.to_entry.focus_set()
            return None
        for label, addrs in (("To", to), ("Cc", cc), ("Bcc", bcc)):
            for addr in addrs:
                if "@" not in _extract_email(addr):
                    self.status.config(
                        text=f"Error: “{addr}” in {label} does not look "
                             "like an email address.")
                    return None
        return (to, cc, bcc)

    # -- actions -----------------------------------------------------------
    def add_attachment(self):
        path = filedialog.askopenfilename(title="Attach a file")
        if not path:
            return
        if len(self.attachments) >= mailcore.MAX_ATTACHMENTS:
            self.status.config(
                text=f"Error: at most {mailcore.MAX_ATTACHMENTS} attachments.")
            return
        self.attachments.append(path)
        self.attach_list.insert("end", os.path.basename(path))

    def remove_attachment(self):
        sel = self.attach_list.curselection()
        if not sel:
            return
        del self.attachments[sel[0]]
        self.attach_list.delete(sel[0])

    def pick_contact(self):
        all_contacts = contacts.load_contacts()
        if not all_contacts:
            self.status.config(
                text="No contacts yet — add one from Contacts in the main window.")
            return
        win = tk.Toplevel(self)
        win.title("Contacts — Smail")
        win.geometry("420x300")
        lst = tk.Listbox(win)
        lst.pack(fill="both", expand=True, padx=10, pady=10)
        for c in all_contacts:
            lst.insert("end", f"{c['name']} <{c['email']}>")

        def insert():
            sel = lst.curselection()
            if not sel:
                return
            email = all_contacts[sel[0]]["email"]
            current = self.to_entry.get().strip()
            self.to_entry.delete(0, "end")
            self.to_entry.insert(
                0, (current + ", " if current else "") + email)
            win.destroy()

        lst.bind("<Double-Button-1>", lambda _e: insert())
        ttk.Button(win, text="Insert into To",
                   command=insert).pack(pady=(0, 10))

    def send(self):
        collected = self._collect_recipients()
        if collected is None:
            return
        to, cc, bcc = collected
        subject = self.subject_entry.get().strip()
        body = self._body_with_signature()
        password = accounts.get_password(self.account["email"])
        if not password:
            self.status.config(
                text="Error: no app password stored for this account. "
                     "Open File → Accounts… and set one.")
            return
        self.status.config(text="Sending…")
        self.update_idletasks()
        ok = mailcore.send_mail(
            self.account["provider"], self.account["email"],
            password, to, subject, body,
            reply_to=self.reply_to, cc=cc, bcc=bcc,
            attachments=self.attachments)
        if ok:
            self.status.config(text="Sent.")
            info("compose send ok")
            self.sent = True
            self.after(600, self.destroy)
        else:
            self.status.config(
                text="Error: send failed. Check your app password and connection, "
                     "then try again. See ~/Documents/Smail/logs/smail.log")
            error("compose send failed")

    def save_draft(self):
        # Drafts do not need valid recipients yet — save whatever is
        # typed, so an unfinished draft is never lost to validation.
        to = _split_addresses(self.to_entry.get())
        cc = _split_addresses(self.cc_entry.get())
        bcc = _split_addresses(self.bcc_entry.get())
        conn = self.parent_app._connect()
        if conn is None:
            self.status.config(text="Error: could not connect to save the draft.")
            return
        try:
            ok = mailcore.save_draft(
                conn, self.account["email"], to,
                self.subject_entry.get().strip(),
                self._body_with_signature(), cc=cc, bcc=bcc)
        finally:
            try:
                conn.logout()
            except Exception:
                pass
        if ok:
            self.status.config(text="Draft saved.")
            info("draft saved from compose")
        else:
            self.status.config(text="Error: draft could not be saved. See the log.")

    def discard(self):
        if self.sent:
            self.destroy()
            return
        body = self.body_text.get("1.0", "end").strip()
        if not body and not self.to_entry.get().strip():
            self.destroy()
            return
        choice = messagebox.askyesnocancel(
            "Discard message",
            "Save this message as a draft before discarding it?")
        if choice is None:
            return
        if choice:
            self.save_draft()
        self.destroy()


class AddAccountDialog(tk.Toplevel):
    """Add account. Explains app passwords in the dialog itself."""

    def __init__(self, parent, on_saved):
        super().__init__(parent)
        self.on_saved = on_saved
        self.title("Add Account — Smail")
        self.geometry("520x520")

        ttk.Label(self, text="Provider:").pack(anchor="w", padx=10, pady=(10, 0))
        self.provider = tk.StringVar(value="gmail")
        ttk.Radiobutton(self, text="Gmail", variable=self.provider,
                        value="gmail", command=self._update_note).pack(anchor="w", padx=10)
        ttk.Radiobutton(self, text="iCloud Mail", variable=self.provider,
                        value="icloud", command=self._update_note).pack(anchor="w", padx=10)

        ttk.Label(self, text="Email address:").pack(anchor="w", padx=10, pady=(8, 0))
        self.email_entry = ttk.Entry(self, width=50)
        self.email_entry.pack(fill="x", padx=10)

        ttk.Label(self, text="App password:").pack(anchor="w", padx=10, pady=(8, 0))
        self.pw_entry = ttk.Entry(self, width=50, show="•")
        self.pw_entry.pack(fill="x", padx=10)

        ttk.Label(self, text="Signature (optional, added to sent mail):").pack(
            anchor="w", padx=10, pady=(8, 0))
        self.sig_text = tk.Text(self, height=3, wrap="word")
        self.sig_text.pack(fill="x", padx=10)

        self.note = ttk.Label(self, text="", wraplength=480, justify="left")
        self.note.pack(anchor="w", padx=10, pady=10)
        self._update_note()

        self.status = ttk.Label(self, text="")
        self.status.pack(anchor="w", padx=10)

        ttk.Button(self, text="Save Account",
                   command=self.save).pack(anchor="w", padx=10, pady=8)
        self.email_entry.focus_set()

    def _update_note(self):
        preset = mailcore.PRESETS[self.provider.get()]
        self.note.config(
            text="Use an APP password, never your main password.\n"
                 + preset["auth_note"])

    def save(self):
        provider = self.provider.get()
        email_address = self.email_entry.get().strip()
        password = self.pw_entry.get()
        if "@" not in email_address:
            self.status.config(
                text="Error: enter a full email address, e.g. you@gmail.com")
            return
        if len(password) < 8:
            self.status.config(
                text="Error: the app password looks too short. "
                     "Gmail app passwords are 16 characters; "
                     "iCloud app-specific passwords are 16 characters.")
            return
        if accounts.add_account(provider, email_address, password):
            sig = self.sig_text.get("1.0", "end").strip()
            if sig:
                signatures.set_signature(email_address, sig)
            info("account added", provider=provider)
            self.on_saved()
            self.destroy()
        else:
            self.status.config(
                text="Error: could not save the account. "
                     "See ~/Documents/Smail/logs/smail.log")


class AccountsDialog(tk.Toplevel):
    """Manage accounts: add, remove, or replace an app password.

    This is the fix for the v0.2.0 defect where an account could not
    be removed at all. Remove deletes the account from every store
    (accounts.json, Keychain, signature) through
    accounts.remove_account(), so a relaunch shows an empty list.
    """

    def __init__(self, parent, on_saved, on_removed):
        super().__init__(parent)
        self.parent_app = parent
        self.on_saved = on_saved
        self.on_removed = on_removed
        self.title("Accounts — Smail")
        self.geometry("520x360")

        ttk.Label(self, text="Accounts").pack(anchor="w", padx=10, pady=(10, 0))
        self.listbox = tk.Listbox(self)
        self.listbox.pack(fill="both", expand=True, padx=10, pady=6)
        self.status = ttk.Label(self, text="")
        self.status.pack(anchor="w", padx=10)

        row = ttk.Frame(self)
        row.pack(fill="x", padx=10, pady=(0, 10))
        ttk.Button(row, text="Add…",
                   command=self.add_account).pack(side="left")
        ttk.Button(row, text="Remove",
                   command=self.remove_selected).pack(side="left", padx=6)
        ttk.Button(row, text="Change Password…",
                   command=self.change_password).pack(side="left")
        ttk.Button(row, text="Close",
                   command=self.destroy).pack(side="right")
        self._refresh_list()

    def _refresh_list(self):
        self.accounts = accounts.load_accounts()
        self.listbox.delete(0, "end")
        for acc in self.accounts:
            stored = "password stored" if acc.get("has_password") else "no password stored"
            self.listbox.insert(
                "end",
                f"{acc['email']} ({mailcore.PRESETS[acc['provider']]['label']}) — {stored}")

    def _selected_email(self):
        sel = self.listbox.curselection()
        if not sel or sel[0] >= len(self.accounts):
            self.status.config(text="Select an account first.")
            return None
        return self.accounts[sel[0]]["email"]

    def add_account(self):
        AddAccountDialog(self, self._on_added)

    def _on_added(self):
        self._refresh_list()
        self.on_saved()

    def remove_selected(self):
        email = self._selected_email()
        if email is None:
            return
        if not messagebox.askyesno(
                "Remove account",
                f"Remove {email} from Smail?\n\n"
                "This deletes the account, its stored app password, "
                "and its signature from this Mac. Your mail stays on "
                "the server; nothing is deleted from Gmail or iCloud."):
            return
        if accounts.remove_account(email):
            self.status.config(text=f"Removed {email}.")
            info("account removed from dialog", account=email)
            self._refresh_list()
            self.on_removed(email)
        else:
            self.status.config(
                text="Error: that account could not be removed. "
                     "See ~/Documents/Smail/logs/smail.log")

    def change_password(self):
        email = self._selected_email()
        if email is None:
            return
        ChangePasswordDialog(self, email, self._refresh_list)


class ChangePasswordDialog(tk.Toplevel):
    """Replace one account's stored app password, in place.

    The account itself is untouched. The new password goes to the
    Keychain on macOS (or the accounts file fallback elsewhere) via
    accounts.set_password(). Hit Refresh in the main window after
    saving to check the new password connects.
    """

    def __init__(self, parent, email, on_saved):
        super().__init__(parent)
        self.email = email
        self.on_saved = on_saved
        self.title("Change App Password — Smail")
        self.geometry("480x260")
        ttk.Label(self, text=f"Account: {email}").pack(
            anchor="w", padx=10, pady=(10, 0))
        ttk.Label(
            self,
            text="Use an APP password, never your main password.\n"
                 "Gmail app passwords are 16 characters; iCloud "
                 "app-specific passwords are 16 characters.",
            wraplength=440, justify="left").pack(anchor="w", padx=10, pady=8)
        ttk.Label(self, text="New app password:").pack(
            anchor="w", padx=10, pady=(8, 0))
        self.pw_entry = ttk.Entry(self, width=50, show="•")
        self.pw_entry.pack(fill="x", padx=10)
        self.status = ttk.Label(self, text="")
        self.status.pack(anchor="w", padx=10, pady=6)
        ttk.Button(self, text="Save Password",
                   command=self.save).pack(anchor="w", padx=10, pady=8)
        self.pw_entry.focus_set()

    def save(self):
        password = self.pw_entry.get()
        if len(password) < 8:
            self.status.config(
                text="Error: the app password looks too short. "
                     "Gmail and iCloud app passwords are 16 characters.")
            return
        if accounts.set_password(self.email, password):
            self.status.config(
                text="Password saved. Hit Refresh in the main window "
                     "to check it connects.")
            self.on_saved()
            self.after(900, self.destroy)
        else:
            self.status.config(
                text="Error: password could not be saved. "
                     "See ~/Documents/Smail/logs/smail.log")


class SimpleListDialog(tk.Toplevel):
    """A small list dialog used by Contacts / Rules / Signatures."""

    def __init__(self, parent, title, items, on_open=None):
        super().__init__(parent)
        self.title(title)
        self.geometry("520x360")
        self.items = items
        self.on_open = on_open
        self.listbox = tk.Listbox(self)
        self.listbox.pack(fill="both", expand=True, padx=10, pady=10)
        for item in items:
            self.listbox.insert("end", item)
        if on_open is not None:
            self.listbox.bind("<Double-Button-1>",
                              lambda _e: on_open(self.selected_index()))

    def selected_index(self):
        sel = self.listbox.curselection()
        return sel[0] if sel else None


class SmailApp(tk.Tk):
    """Outlook-style three-pane window."""

    def __init__(self):
        super().__init__()
        self.title(f"Smail {VERSION}")
        self.geometry("1100x650")
        self.accounts = accounts.load_accounts()
        self.current_account = self.accounts[0] if self.accounts else None
        self.current_folder = "INBOX"
        self.messages = []          # list of dicts from mailcore
        self.displayed_messages = []
        self.selected_uid = None
        self.server_folders = []
        self.folder_counts = {}
        self.folder_display_map = []  # display text -> real folder name
        self.sort_key = "date"
        self.sort_reverse = True
        self.sort_var = tk.StringVar(value="Date (newest)")
        self.theme = themes.load_theme()
        self.theme_name = self.theme["name"]
        self.theme_var = tk.StringVar(value=self.theme_name)
        self._bg_photo = None
        self._build_ui()
        self._apply_theme()
        self._bind_shortcuts()
        # macOS puts a Preferences item in the app menu. It stays
        # greyed out unless the app answers tk::mac::ShowPreferences.
        # v0.2.0 never answered it, so Preferences did nothing. This
        # wires it; off macOS the command simply never fires.
        try:
            self.createcommand("tk::mac::ShowPreferences",
                               self.open_preferences)
        except Exception:
            pass
        self._refresh_account_list()
        if self.current_account:
            self.refresh()

    # -- UI construction -------------------------------------------------
    def _build_ui(self):
        menubar = tk.Menu(self)
        self.config(menu=menubar)
        self._build_menus(menubar)

        # Theme photo banner (hidden when the theme has no usable image).
        self.banner_label = tk.Label(self)

        self.toolbar = ttk.Frame(self)
        self.toolbar.pack(fill="x", padx=6, pady=4)
        ttk.Button(self.toolbar, text="New Mail",
                   command=self.new_mail).pack(side="left")
        ttk.Button(self.toolbar, text="Reply",
                   command=self.reply).pack(side="left", padx=4)
        ttk.Button(self.toolbar, text="Reply All",
                   command=self.reply_all).pack(side="left")
        ttk.Button(self.toolbar, text="Forward",
                   command=self.forward).pack(side="left", padx=4)
        ttk.Button(self.toolbar, text="Archive",
                   command=self.archive_selected).pack(side="left")
        ttk.Button(self.toolbar, text="Delete",
                   command=self.delete_selected).pack(side="left", padx=4)
        ttk.Button(self.toolbar, text="Flag",
                   command=self.toggle_flag).pack(side="left")
        ttk.Button(self.toolbar, text="Mark Read",
                   command=self.mark_read).pack(side="left", padx=4)
        ttk.Button(self.toolbar, text="Refresh",
                   command=self.refresh).pack(side="left")
        ttk.Button(self.toolbar, text="Add Account",
                   command=self.add_account).pack(side="left", padx=4)
        self.search_var = tk.StringVar()
        search = ttk.Entry(self.toolbar, textvariable=self.search_var, width=24)
        search.pack(side="right", padx=4)
        search.bind("<Return>", lambda _e: self.apply_search(full=True))
        search.bind("<KeyRelease>", lambda _e: self.apply_search(full=False))
        ttk.Label(self.toolbar, text="Search:").pack(side="right")
        sort_box = ttk.Combobox(
            self.toolbar, textvariable=self.sort_var, width=16,
            values=["Date (newest)", "Date (oldest)", "Sender A–Z",
                    "Subject A–Z"], state="readonly")
        sort_box.pack(side="right", padx=4)
        sort_box.bind("<<ComboboxSelected>>", lambda _e: self._on_sort_change())
        ttk.Label(self.toolbar, text="Sort:").pack(side="right")

        self.status = ttk.Label(self, text="Ready.", anchor="w")
        self.status.pack(side="bottom", fill="x", padx=6, pady=2)

        panes = ttk.PanedWindow(self, orient="horizontal")
        panes.pack(fill="both", expand=True)

        # Left: accounts + folders
        left = ttk.Frame(panes)
        ttk.Label(left, text="Accounts").pack(anchor="w", padx=4)
        self.account_list = tk.Listbox(left, height=4, exportselection=False)
        self.account_list.pack(fill="x", padx=4)
        self.account_list.bind("<<ListboxSelect>>", self._on_account_select)
        ttk.Label(left, text="Folders").pack(anchor="w", padx=4, pady=(8, 0))
        self.folder_list = tk.Listbox(left, exportselection=False)
        self.folder_list.pack(fill="both", expand=True, padx=4, pady=(0, 4))
        self.folder_list.bind("<<ListboxSelect>>", self._on_folder_select)
        panes.add(left, weight=1)

        # Middle: message list
        middle = ttk.Frame(panes)
        ttk.Label(middle, text="Messages").pack(anchor="w", padx=4)
        self.msg_list = tk.Listbox(middle, exportselection=False)
        self.msg_list.pack(fill="both", expand=True, padx=4, pady=(0, 4))
        self.msg_list.bind("<<ListboxSelect>>", self._on_message_select)
        panes.add(middle, weight=2)

        # Right: reading pane
        right = ttk.Frame(panes)
        ttk.Label(right, text="Reading Pane").pack(anchor="w", padx=4)
        self.reading = tk.Text(right, wrap="word", state="disabled")
        self.reading.pack(fill="both", expand=True, padx=4, pady=(0, 4))
        panes.add(right, weight=3)

    def _build_menus(self, menubar):
        file_menu = tk.Menu(menubar, tearoff=0)
        file_menu.add_command(label="New Mail", command=self.new_mail)
        file_menu.add_command(label="Refresh", command=self.refresh)
        file_menu.add_command(label="Add Account…", command=self.add_account)
        file_menu.add_command(label="Accounts…",
                              command=self.open_accounts_dialog)
        file_menu.add_command(label="Preferences…",
                              command=self.open_preferences)
        file_menu.add_separator()
        file_menu.add_command(label="Quit", command=self.destroy)
        menubar.add_cascade(label="File", menu=file_menu)

        msg_menu = tk.Menu(menubar, tearoff=0)
        msg_menu.add_command(label="Reply", command=self.reply)
        msg_menu.add_command(label="Reply All", command=self.reply_all)
        msg_menu.add_command(label="Forward", command=self.forward)
        msg_menu.add_separator()
        msg_menu.add_command(label="Mark Read", command=self.mark_read)
        msg_menu.add_command(label="Mark Unread", command=self.mark_unread)
        msg_menu.add_command(label="Flag / Unflag", command=self.toggle_flag)
        msg_menu.add_separator()
        msg_menu.add_command(label="Move to Folder…",
                             command=self.move_to_folder_dialog)
        msg_menu.add_command(label="Archive", command=self.archive_selected)
        msg_menu.add_command(label="Delete", command=self.delete_selected)
        msg_menu.add_command(label="Delete Permanently",
                             command=self.delete_permanently)
        msg_menu.add_command(label="Add Sender to Contacts",
                             command=self.add_sender_to_contacts)
        menubar.add_cascade(label="Message", menu=msg_menu)

        folder_menu = tk.Menu(menubar, tearoff=0)
        folder_menu.add_command(label="New Folder…", command=self.new_folder)
        folder_menu.add_command(label="Refresh Folders", command=self.refresh)
        menubar.add_cascade(label="Folders", menu=folder_menu)

        sort_menu = tk.Menu(menubar, tearoff=0)
        for label, key, reverse in (
                ("Date (newest)", "date", True),
                ("Date (oldest)", "date", False),
                ("Sender A–Z", "sender", False),
                ("Subject A–Z", "subject", False)):
            sort_menu.add_command(
                label=label,
                command=lambda k=key, r=reverse, l=label: self._set_sort(k, r, l))
        menubar.add_cascade(label="Sort", menu=sort_menu)

        contacts_menu = tk.Menu(menubar, tearoff=0)
        contacts_menu.add_command(label="Contacts…",
                                  command=self.open_contacts_dialog)
        contacts_menu.add_command(label="Signatures…",
                                  command=self.open_signatures_dialog)
        contacts_menu.add_command(label="Rules / Filters…",
                                  command=self.open_rules_dialog)
        menubar.add_cascade(label="Contacts", menu=contacts_menu)

        self.themes_menu = tk.Menu(menubar, tearoff=0)
        menubar.add_cascade(label="Themes", menu=self.themes_menu)
        self._rebuild_themes_menu()

    def _bind_shortcuts(self):
        # Shortcuts must not fire while the user is typing in a field:
        # Delete / Ctrl-A / Ctrl-R in an entry or the compose box belong
        # to that widget, not to the message list.
        def guarded(method):
            def handler(_event):
                widget = self.focus_get()
                if isinstance(widget, (tk.Entry, tk.Text, ttk.Entry)):
                    return None
                method()
                return "break"
            return handler

        for sequence, method_name in SHORTCUTS:
            method = getattr(self, method_name)
            try:
                self.bind(sequence, guarded(method))
            except Exception:
                pass

    # -- Themes ----------------------------------------------------------
    def _rebuild_themes_menu(self):
        """Rebuild the Themes menu from the theme files on disk."""
        self.themes_menu.delete(0, "end")
        for name in sorted(themes.list_themes()):
            self.themes_menu.add_radiobutton(
                label=name, variable=self.theme_var, value=name,
                command=lambda n=name: self.set_theme(n))
        self.themes_menu.add_separator()
        self.themes_menu.add_command(
            label="Reload Themes", command=self.reload_themes)
        self.themes_menu.add_command(
            label="Open Themes Folder", command=self.open_themes_folder)
        self.theme_var.set(self.theme_name)

    def _apply_theme(self):
        """Apply the current theme to every pane, immediately."""
        t = self.theme
        try:
            # "clam" lets ttk honour background/foreground colours; on
            # macOS Aqua they are mostly ignored. Fall back silently.
            ttk.Style(self).theme_use("clam")
        except Exception:
            pass
        style = ttk.Style(self)
        style.configure("TFrame", background=t["panel"])
        style.configure("TLabel", background=t["panel"],
                        foreground=t["text"])
        style.configure("TButton",
                        background=t["button_background"],
                        foreground=t["button_text"])
        style.configure("TEntry",
                        fieldbackground=t["list_background"],
                        foreground=t["text"])
        style.configure("TRadiobutton", background=t["panel"],
                        foreground=t["text"])
        style.configure("TPanedwindow", background=t["panel"])
        style.map("TButton",
                  background=[("active", t["accent"])],
                  foreground=[("active", t["button_text"])])
        self.configure(background=t["background"])
        for lst in (self.account_list, self.folder_list, self.msg_list):
            lst.configure(background=t["list_background"],
                          foreground=t["text"],
                          selectbackground=t["selected_background"],
                          selectforeground=t["selected_text"],
                          highlightbackground=t["border"],
                          highlightcolor=t["accent"])
        self.reading.configure(background=t["reading_background"],
                               foreground=t["text"],
                               insertbackground=t["text"],
                               selectbackground=t["selected_background"],
                               selectforeground=t["selected_text"],
                               highlightbackground=t["border"],
                               highlightcolor=t["accent"])
        self._apply_photo_banner(t)

    def _apply_photo_banner(self, theme):
        """Show the theme's photo as a banner strip, or hide the banner.

        Stock Tkinter panes are opaque, so a full-bleed photo behind
        the panes is not possible on High Sierra — the photo is a
        banner across the top of the window instead. A missing or
        unreadable image hides the banner and the plain colour is used.
        """
        self._bg_photo = None
        self.banner_label.pack_forget()
        img_path = themes.prepare_background_image(theme)
        if img_path is None:
            return
        try:
            photo = tk.PhotoImage(file=str(img_path))
            # Integer subsample only (stock Tkinter): fit ~1000px wide
            # and at most ~140px tall.
            factor = max(1, (photo.width() + 999) // 1000,
                         (photo.height() + 139) // 140)
            if factor > 1:
                photo = photo.subsample(factor, factor)
            self._bg_photo = photo
            self.banner_label.configure(image=photo,
                                        background=theme["panel"])
            self.banner_label.pack(fill="x", before=self.toolbar)
        except Exception as exc:  # noqa: BLE001
            error("photo banner failed", error_type=type(exc).__name__)
            self._bg_photo = None
            self.banner_label.pack_forget()

    def set_theme(self, name):
        """Pick a theme, apply it at once, and persist the choice."""
        self.theme = themes.set_current_theme(name)
        self.theme_name = self.theme["name"]
        self._apply_theme()
        self._rebuild_themes_menu()
        self.status.config(text=f"Theme: {self.theme_name}.")

    def reload_themes(self):
        """Re-scan the theme folders so a newly added JSON appears."""
        available = themes.list_themes()
        if self.theme_name not in available:
            self.theme_name = themes.DEFAULT_THEME_NAME
        self.theme = themes.load_theme(self.theme_name)
        self.theme_var.set(self.theme_name)
        self._apply_theme()
        self._rebuild_themes_menu()
        self.status.config(
            text=f"Themes reloaded — {len(available)} available.")

    def open_themes_folder(self):
        """Open ~/.smail/themes/ in Finder (macOS) so Noah can add themes."""
        folder = themes.ensure_user_themes_dir()
        try:
            system = platform.system()
            if system == "Darwin":
                subprocess.Popen(["open", str(folder)])
            elif system == "Windows":
                os.startfile(str(folder))  # noqa: S606
            else:
                subprocess.Popen(["xdg-open", str(folder)])
            self.status.config(text=f"Themes folder: {folder}")
        except Exception as exc:  # noqa: BLE001
            error("open themes folder failed",
                  error_type=type(exc).__name__)
            self.status.config(
                text=f"Error: could not open {folder}. "
                     "Open it in Finder yourself.")

    # -- Accounts / folders ----------------------------------------------
    def _refresh_account_list(self):
        self.account_list.delete(0, "end")
        for acc in self.accounts:
            self.account_list.insert(
                "end", f"{acc['email']} ({mailcore.PRESETS[acc['provider']]['label']})")
        if self.current_account:
            idx = self.accounts.index(self.current_account)
            self.account_list.selection_set(idx)

    def _on_account_select(self, _event):
        sel = self.account_list.curselection()
        if not sel:
            return
        self.current_account = self.accounts[sel[0]]
        self.current_folder = "INBOX"
        self.refresh()

    def _ordered_folders(self):
        """Standard folders first (INBOX, Sent, Drafts, Trash, Archive,
        Junk), then any other server folders, in server order."""
        ordered = []
        for wanted in mailcore.STANDARD_FOLDERS:
            found = mailcore.find_folder(self.server_folders, wanted)
            if found in self.server_folders and found not in ordered:
                ordered.append(found)
        for folder in self.server_folders:
            if folder not in ordered:
                ordered.append(folder)
        return ordered

    def _refresh_folder_list(self):
        self.folder_list.delete(0, "end")
        self.folder_display_map = []
        for folder in self._ordered_folders():
            count = self.folder_counts.get(folder, 0)
            display = f"{folder} ({count})" if count else folder
            self.folder_display_map.append((display, folder))
            self.folder_list.insert("end", display)
        for idx, (_display, folder) in enumerate(self.folder_display_map):
            if folder == self.current_folder:
                self.folder_list.selection_set(idx)
                break

    def _on_folder_select(self, _event):
        sel = self.folder_list.curselection()
        if not sel:
            return
        self.current_folder = self.folder_display_map[sel[0]][1]
        self.refresh()

    def new_folder(self):
        if not self.current_account:
            self.status.config(text="Add an account first.")
            return
        name = simpledialog.askstring(
            "New Folder", "Folder name:", parent=self)
        if not name or not name.strip():
            return
        conn = self._connect()
        if conn is None:
            return
        try:
            ok = mailcore.create_folder(conn, name.strip())
        finally:
            try:
                conn.logout()
            except Exception:
                pass
        if ok:
            self.status.config(text=f"Folder “{name.strip()}” created.")
            self.refresh()
        else:
            self.status.config(text="Error: folder could not be created.")

    # -- Mail operations ---------------------------------------------------
    def _connect(self):
        if not self.current_account:
            self.status.config(text="Add an account first (Add Account button).")
            return None
        password = accounts.get_password(self.current_account["email"])
        if not password:
            self.status.config(
                text="Error: no app password stored for this account. "
                     "Open File → Accounts… and set one.")
            error("imap connect refused: no stored password",
                  account=self.current_account["email"])
            return None
        try:
            return mailcore.connect_imap(
                self.current_account["provider"],
                self.current_account["email"],
                password)
        except Exception as exc:  # noqa: BLE001
            error("imap connect failed", error_type=type(exc).__name__)
            self.status.config(
                text="Error: could not connect. Check your app password — "
                     "it must be the app password, not your main password.")
            return None

    def refresh(self):
        if not self.current_account:
            self.status.config(text="No account yet — click Add Account.")
            return
        self.status.config(text="Loading…")
        self.update_idletasks()
        conn = self._connect()
        if conn is None:
            return
        try:
            self.server_folders = mailcore.list_folders(conn)
            self.folder_counts = mailcore.get_unread_counts(
                conn, self.server_folders)
            self._refresh_folder_list()
            self.messages = mailcore.fetch_headers(
                conn, self.current_folder)
            self._apply_rules(conn)
            self.messages = mailcore.sort_messages(
                self.messages, key=self.sort_key, reverse=self.sort_reverse)
            self._show_message_list(self.messages)
            self.status.config(
                text=f"{len(self.messages)} messages in {self.current_folder}.")
        finally:
            try:
                conn.logout()
            except Exception:
                pass

    def _apply_rules(self, conn):
        """Run enabled rules on unread mail in INBOX only.

        Rules move matching unread mail out of INBOX. Read mail is
        left alone, and rules never run in other folders.
        """
        if self.current_folder.upper() != "INBOX":
            return
        active = [r for r in rules.load_rules() if r.get("enabled", True)]
        if not active:
            return
        unread = [m for m in self.messages if not m.get("seen")]
        moves = rules.apply_rules(unread, active)
        for uid, dest in moves.items():
            folders = self.server_folders
            real_dest = mailcore.find_folder(folders, dest)
            if mailcore.move_message(conn, self.current_folder, uid, real_dest):
                info("rule moved message", uid=str(uid)[:20], dest=real_dest)
                self.messages = [m for m in self.messages
                                 if m.get("uid") != uid]

    def _format_message(self, m):
        unread_mark = "● " if not m.get("seen") else "  "
        flag_mark = "★ " if m.get("flagged") else ""
        return (f"{unread_mark}{flag_mark}{m.get('date', '')[:25]}  "
                f"{m.get('from', '')[:40]}  —  {m.get('subject', '')}")

    def _show_message_list(self, messages):
        # Preserve the selection across rebuilds where possible.
        sel = self.msg_list.curselection()
        self.displayed_messages = list(messages)
        self.msg_list.delete(0, "end")
        for m in messages:
            self.msg_list.insert("end", self._format_message(m))
        if sel and sel[0] < len(messages):
            self.msg_list.selection_set(sel[0])

    def _on_sort_change(self):
        label = self.sort_var.get()
        mapping = {
            "Date (newest)": ("date", True),
            "Date (oldest)": ("date", False),
            "Sender A–Z": ("sender", False),
            "Subject A–Z": ("subject", False),
        }
        key, reverse = mapping.get(label, ("date", True))
        self._set_sort(key, reverse, label)

    def _set_sort(self, key, reverse, label):
        self.sort_key = key
        self.sort_reverse = reverse
        self.sort_var.set(label)
        self.messages = mailcore.sort_messages(
            self.messages, key=key, reverse=reverse)
        self._show_message_list(self.messages)

    def apply_search(self, full=False):
        q = self.search_var.get().strip()
        if not q:
            self.messages = mailcore.sort_messages(
                self.messages, key=self.sort_key, reverse=self.sort_reverse)
            self._show_message_list(self.messages)
            return
        if full:
            # Full search covers bodies too: fetch any missing bodies
            # (bounded — at most the loaded messages in this folder).
            conn = self._connect()
            if conn is not None:
                try:
                    for m in self.messages:
                        if not m.get("body"):
                            m["body"] = mailcore.fetch_body(
                                conn, self.current_folder, m.get("uid"))
                finally:
                    try:
                        conn.logout()
                    except Exception:
                        pass
            filtered = mailcore.search_messages(self.messages, q)
            if not filtered and self.current_account:
                # Fall back to a server-side TEXT search.
                conn = self._connect()
                if conn is not None:
                    try:
                        uids = mailcore.server_search(
                            conn, self.current_folder, q)
                        if uids:
                            self.messages = mailcore.fetch_headers(
                                conn, self.current_folder)
                            self.messages = [
                                m for m in self.messages
                                if m.get("uid") in uids]
                    finally:
                        try:
                            conn.logout()
                        except Exception:
                            pass
                    filtered = self.messages
            self._show_message_list(filtered)
            self.status.config(text=f"{len(filtered)} matching messages.")
        else:
            # Live filtering while typing: subject / sender only.
            filtered = [m for m in self.messages
                        if q.lower() in str(m.get("subject", "")).lower()
                        or q.lower() in str(m.get("from", "")).lower()]
            self._show_message_list(filtered)

    def _on_message_select(self, _event):
        sel = self.msg_list.curselection()
        if not sel or not self.current_account:
            return
        msg = (self.displayed_messages[sel[0]]
               if sel[0] < len(self.displayed_messages) else None)
        if msg is None:
            return
        self.selected_uid = msg.get("uid")
        self.reading.config(state="normal")
        self.reading.delete("1.0", "end")
        self.reading.insert("1.0",
                            f"From: {msg.get('from', '')}\n"
                            f"To: {msg.get('to', '')}\n"
                            f"Cc: {msg.get('cc', '')}\n"
                            f"Date: {msg.get('date', '')}\n"
                            f"Subject: {msg.get('subject', '')}\n\n"
                            "Loading body…")
        self.reading.config(state="disabled")
        conn = self._connect()
        if conn is None:
            return
        try:
            body = mailcore.fetch_body(conn, self.current_folder,
                                       msg.get("uid"))
            if not msg.get("seen"):
                mailcore.mark_read(conn, self.current_folder, msg.get("uid"))
                msg["seen"] = True
                self._show_message_list(self.displayed_messages)
        finally:
            try:
                conn.logout()
            except Exception:
                pass
        msg["body"] = body
        self.reading.config(state="normal")
        self.reading.delete("1.0", "end")
        self.reading.insert("1.0",
                            f"From: {msg.get('from', '')}\n"
                            f"To: {msg.get('to', '')}\n"
                            f"Cc: {msg.get('cc', '')}\n"
                            f"Date: {msg.get('date', '')}\n"
                            f"Subject: {msg.get('subject', '')}\n\n"
                            f"{body}")
        self.reading.config(state="disabled")

    def _selected_message(self):
        sel = self.msg_list.curselection()
        if not sel:
            self.status.config(text="Select a message first.")
            return None
        if sel[0] >= len(self.displayed_messages):
            return None
        return self.displayed_messages[sel[0]]

    def _flag_selected(self, flag, add):
        msg = self._selected_message()
        if msg is None or not self.current_account:
            return
        conn = self._connect()
        if conn is None:
            return
        try:
            ok = mailcore.set_flag(conn, self.current_folder,
                                   msg.get("uid"), flag, add=add)
        finally:
            try:
                conn.logout()
            except Exception:
                pass
        if ok:
            if flag == "\\Seen":
                msg["seen"] = add
            elif flag == "\\Flagged":
                msg["flagged"] = add
            self._show_message_list(self.displayed_messages)

    # -- Actions -----------------------------------------------------------
    def new_mail(self):
        if not self.current_account:
            self.status.config(text="Add an account first.")
            return
        ComposeWindow(self, self.current_account)

    def reply(self):
        msg = self._selected_message()
        if msg is None or not self.current_account:
            return
        ComposeWindow(self, self.current_account,
                      to=_extract_email(msg.get("from", "")),
                      subject="Re: " + msg.get("subject", ""),
                      body="\n\n—\n" + (msg.get("body") or ""),
                      reply_to=msg.get("message_id") or None)

    def reply_all(self):
        msg = self._selected_message()
        if msg is None or not self.current_account:
            return
        own = self.current_account["email"].lower()
        recipients = []
        for header in (msg.get("from", ""), msg.get("to", ""),
                       msg.get("cc", "")):
            for addr in _split_addresses(header):
                email = _extract_email(addr).lower()
                if email and email != own and email not in recipients:
                    recipients.append(email)
        to = recipients[0] if recipients else ""
        cc = ", ".join(recipients[1:])
        ComposeWindow(self, self.current_account, to=to, cc=cc,
                      subject="Re: " + msg.get("subject", ""),
                      body="\n\n—\n" + (msg.get("body") or ""),
                      reply_to=msg.get("message_id") or None)

    def forward(self):
        msg = self._selected_message()
        if msg is None or not self.current_account:
            return
        ComposeWindow(self, self.current_account,
                      subject="Fwd: " + msg.get("subject", ""),
                      body="\n\n— Forwarded —\n" + (msg.get("body") or ""))

    def mark_read(self):
        self._flag_selected("\\Seen", True)

    def mark_unread(self):
        self._flag_selected("\\Seen", False)

    def toggle_flag(self):
        msg = self._selected_message()
        if msg is None:
            return
        self._flag_selected("\\Flagged", not msg.get("flagged"))

    def _move_selected(self, dest_folder):
        msg = self._selected_message()
        if msg is None or not self.current_account:
            return False
        conn = self._connect()
        if conn is None:
            return False
        try:
            real_dest = mailcore.find_folder(self.server_folders, dest_folder)
            ok = mailcore.move_message(conn, self.current_folder,
                                       msg.get("uid"), real_dest)
        finally:
            try:
                conn.logout()
            except Exception:
                pass
        if ok:
            self.status.config(text=f"Moved to {dest_folder}.")
            self.refresh()
        else:
            self.status.config(text="Error: move failed. See the log.")
        return ok

    def move_to_folder_dialog(self):
        if self._selected_message() is None:
            return
        folders = self._ordered_folders()
        if not folders:
            return
        win = tk.Toplevel(self)
        win.title("Move to Folder — Smail")
        win.geometry("360x320")
        lst = tk.Listbox(win)
        lst.pack(fill="both", expand=True, padx=10, pady=10)
        for folder in folders:
            lst.insert("end", folder)

        def move():
            sel = lst.curselection()
            if not sel:
                return
            win.destroy()
            self._move_selected(folders[sel[0]])

        lst.bind("<Double-Button-1>", lambda _e: move())
        ttk.Button(win, text="Move", command=move).pack(pady=(0, 10))

    def archive_selected(self):
        if self._selected_message() is None:
            return
        self._move_selected("Archive")

    def delete_selected(self):
        msg = self._selected_message()
        if msg is None or not self.current_account:
            return
        # In Trash, Delete means permanent delete; elsewhere it moves
        # the message to Trash (Outlook behaviour).
        if self.current_folder.lower() == "trash":
            self.delete_permanently()
            return
        if not messagebox.askyesno(
                "Delete",
                f"Move “{msg.get('subject', '')}” to Trash?"):
            return
        self._move_selected("Trash")

    def delete_permanently(self):
        msg = self._selected_message()
        if msg is None or not self.current_account:
            return
        if not messagebox.askyesno(
                "Delete Permanently",
                f"Permanently delete “{msg.get('subject', '')}”?\n"
                "This cannot be undone."):
            return
        conn = self._connect()
        if conn is None:
            return
        try:
            ok = mailcore.delete_message(conn, self.current_folder,
                                         msg.get("uid"))
        finally:
            try:
                conn.logout()
            except Exception:
                pass
        if ok:
            self.status.config(text="Deleted permanently.")
            self.refresh()
        else:
            self.status.config(text="Error: delete failed. See the log.")

    def add_account(self):
        AddAccountDialog(self, self._on_account_saved)

    def _on_account_saved(self):
        self.accounts = accounts.load_accounts()
        self.current_account = self.accounts[-1] if self.accounts else None
        self._refresh_account_list()
        self.refresh()

    def open_accounts_dialog(self):
        AccountsDialog(self, self._on_account_saved,
                       self._on_account_removed)

    def _on_account_removed(self, email):
        """Reload after an account is removed from the Accounts dialog.

        If the removed account was the current one, clear the panes
        and pick the next account (or none). The removed account
        never comes back on relaunch: remove_account() already
        deleted it from every store.
        """
        self.accounts = accounts.load_accounts()
        if self.current_account and self.current_account["email"] == email:
            self.current_account = self.accounts[0] if self.accounts else None
            self.current_folder = "INBOX"
            self.messages = []
            self.displayed_messages = []
            self.selected_uid = None
            self.msg_list.delete(0, "end")
            self.folder_list.delete(0, "end")
            self.reading.config(state="normal")
            self.reading.delete("1.0", "end")
            self.reading.config(state="disabled")
        self._refresh_account_list()
        if self.current_account:
            self.refresh()
        else:
            self.status.config(text="No account yet — click Add Account.")

    def open_preferences(self):
        """Preferences window. Always reachable, never greyed out.

        On macOS this is also the app-menu Preferences item
        (wired in __init__ via tk::mac::ShowPreferences).
        """
        win = tk.Toplevel(self)
        win.title("Preferences — Smail")
        win.geometry("560x400")
        ttk.Label(win, text="Smail " + VERSION).pack(
            anchor="w", padx=12, pady=(10, 0))
        ttk.Label(win, text="Where Smail keeps things on this Mac:",
                  wraplength=520, justify="left").pack(
                      anchor="w", padx=12, pady=(8, 0))
        ttk.Label(win, text=(
            f"Accounts: {accounts.ACCOUNTS_FILE}\n"
            "Passwords: macOS Keychain (service “S-mail”)\n"
            f"Log: {logger.LOG_FILE}\n"
            f"Settings: {themes.SETTINGS_FILE}"),
            wraplength=520, justify="left").pack(anchor="w", padx=12)
        ttk.Label(win, text="Theme:").pack(anchor="w", padx=12, pady=(10, 0))
        theme_box = ttk.Combobox(win, textvariable=self.theme_var,
                                 values=sorted(themes.list_themes()),
                                 state="readonly")
        theme_box.pack(fill="x", padx=12)
        theme_box.bind("<<ComboboxSelected>>",
                       lambda _e: self.set_theme(self.theme_var.get()))
        row = ttk.Frame(win)
        row.pack(fill="x", padx=12, pady=12)
        ttk.Button(row, text="Accounts…",
                   command=lambda: (win.destroy(),
                                    self.open_accounts_dialog())).pack(side="left")
        ttk.Button(row, text="Open Log Folder",
                   command=self.open_log_folder).pack(side="left", padx=6)
        ttk.Button(row, text="Close",
                   command=win.destroy).pack(side="right")

    def open_log_folder(self):
        """Open ~/Documents/Smail/logs/ in Finder (macOS)."""
        folder = logger.LOG_DIR
        try:
            folder.mkdir(parents=True, exist_ok=True)
            system = platform.system()
            if system == "Darwin":
                subprocess.Popen(["open", str(folder)])
            elif system == "Windows":
                os.startfile(str(folder))  # noqa: S606
            else:
                subprocess.Popen(["xdg-open", str(folder)])
            self.status.config(text=f"Log folder: {folder}")
        except Exception as exc:  # noqa: BLE001
            error("open log folder failed",
                  error_type=type(exc).__name__)
            self.status.config(
                text=f"Error: could not open {folder}. "
                     "Open it in Finder yourself.")

    # -- Contacts / signatures / rules -----------------------------------
    def add_sender_to_contacts(self):
        msg = self._selected_message()
        if msg is None:
            return
        from email.utils import parseaddr
        name, email = parseaddr(msg.get("from", ""))
        if not email:
            self.status.config(text="Error: no sender address on this message.")
            return
        if contacts.add_contact(name or email, email):
            self.status.config(text=f"Added {email} to contacts.")
        else:
            self.status.config(text="Error: could not add that contact.")

    def open_contacts_dialog(self):
        all_contacts = contacts.load_contacts()
        items = [f"{c['name']} <{c['email']}>" for c in all_contacts]
        win = SimpleListDialog(self, "Contacts — Smail", items or ["(no contacts yet)"])
        row = ttk.Frame(win)
        row.pack(fill="x", padx=10, pady=(0, 10))
        ttk.Button(row, text="Add…",
                   command=lambda: self._add_contact_dialog(win)).pack(side="left")
        ttk.Button(row, text="Delete",
                   command=lambda: self._delete_contact(win, all_contacts)).pack(
                       side="left", padx=6)
        ttk.Button(row, text="Close",
                   command=win.destroy).pack(side="left")

    def _add_contact_dialog(self, parent_win):
        name = simpledialog.askstring("Add Contact", "Name:", parent=self)
        if name is None:
            return
        email = simpledialog.askstring("Add Contact", "Email:", parent=self)
        if not email:
            return
        if contacts.add_contact(name, email):
            self.status.config(text=f"Added {email} to contacts.")
            parent_win.destroy()
            self.open_contacts_dialog()
        else:
            self.status.config(text="Error: enter a valid email address.")

    def _delete_contact(self, win, all_contacts):
        idx = win.selected_index()
        if idx is None or idx >= len(all_contacts):
            return
        contacts.remove_contact(all_contacts[idx]["email"])
        win.destroy()
        self.open_contacts_dialog()

    def open_signatures_dialog(self):
        if not self.accounts:
            self.status.config(text="Add an account first.")
            return
        win = tk.Toplevel(self)
        win.title("Signatures — Smail")
        win.geometry("520x360")
        ttk.Label(win, text="Account:").pack(anchor="w", padx=10, pady=(10, 0))
        email_var = tk.StringVar(value=self.current_account["email"])
        box = ttk.Combobox(win, textvariable=email_var,
                           values=[a["email"] for a in self.accounts],
                           state="readonly")
        box.pack(fill="x", padx=10)
        text = tk.Text(win, height=10, wrap="word")
        text.pack(fill="both", expand=True, padx=10, pady=8)

        def load_sig(_event=None):
            text.delete("1.0", "end")
            text.insert("1.0", signatures.get_signature(email_var.get()))

        box.bind("<<ComboboxSelected>>", load_sig)
        load_sig()

        def save_sig():
            if signatures.set_signature(
                    email_var.get(), text.get("1.0", "end").strip()):
                self.status.config(text="Signature saved.")
            else:
                self.status.config(text="Error: signature could not be saved.")

        ttk.Button(win, text="Save Signature",
                   command=save_sig).pack(padx=10, pady=(0, 10))

    def open_rules_dialog(self):
        all_rules = rules.load_rules()
        items = []
        for r in all_rules:
            state = "" if r.get("enabled", True) else " (off)"
            conds = []
            if r.get("sender_contains"):
                conds.append(f"from {r['sender_contains']}")
            if r.get("subject_contains"):
                conds.append(f"subject {r['subject_contains']}")
            items.append(f"{r['name']}: {' + '.join(conds)} → {r['move_to']}{state}")
        win = SimpleListDialog(self, "Rules / Filters — Smail",
                               items or ["(no rules yet — rules run on refresh, "
                                         "in INBOX, on unread mail only)"])
        row = ttk.Frame(win)
        row.pack(fill="x", padx=10, pady=(0, 10))
        ttk.Button(row, text="Add Rule…",
                   command=lambda: self._add_rule_dialog(win)).pack(side="left")
        ttk.Button(row, text="Delete",
                   command=lambda: self._delete_rule(win, all_rules)).pack(
                       side="left", padx=6)
        ttk.Button(row, text="Close",
                   command=win.destroy).pack(side="left")

    def _add_rule_dialog(self, parent_win):
        name = simpledialog.askstring("Add Rule", "Rule name:", parent=self)
        if not name:
            return
        sender = simpledialog.askstring(
            "Add Rule", "Sender contains (leave blank for any):", parent=self)
        if sender is None:
            return
        subject = simpledialog.askstring(
            "Add Rule", "Subject contains (leave blank for any):", parent=self)
        if subject is None:
            return
        dest = simpledialog.askstring(
            "Add Rule", "Move matching mail to folder:", parent=self)
        if not dest:
            return
        rule = rules.add_rule(name, sender or "", subject or "", dest)
        if rule is None:
            self.status.config(
                text="Error: a rule needs a sender or subject condition "
                     "and a destination folder.")
            return
        parent_win.destroy()
        self.open_rules_dialog()

    def _delete_rule(self, win, all_rules):
        idx = win.selected_index()
        if idx is None or idx >= len(all_rules):
            return
        rules.remove_rule(all_rules[idx]["id"])
        win.destroy()
        self.open_rules_dialog()


def main():
    logger.install_excepthook()
    logger.startup()
    try:
        app = SmailApp()
    except Exception as exc:  # noqa: BLE001
        error("startup failed", error_type=type(exc).__name__)
        logger.shutdown(ok=False, error_type=type(exc).__name__)
        raise
    try:
        app.mainloop()
    except Exception as exc:  # noqa: BLE001
        error("main loop failed", error_type=type(exc).__name__)
        logger.shutdown(ok=False, error_type=type(exc).__name__)
        raise
    logger.shutdown(ok=True)


if __name__ == "__main__":
    main()
