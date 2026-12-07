"""Headless tests for Smail 0.3.0 — accounts, keychain, logger.

Covers the v0.2.0 defects that forced the rewrite:
- an account can be added, removed, and stays removed on relaunch
- the stored app password can be replaced without deleting the account
- account settings live in exactly one documented location
  (~/.smail/accounts.json); passwords live in the macOS Keychain
  (mocked here) or, off macOS only, in that same file
- startup / shutdown / uncaught errors are logged in HoverDock format

No Tkinter, no real login, no real Keychain. The `security` CLI is
faked with an in-memory store. Module-level paths are pointed at a
temp dir per test, the same pattern tests/test_features.py uses.
"""
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import accounts
import logger
import mailcore
import signatures


class FakeSecurity:
    """In-memory stand-in for the macOS `security` CLI."""

    def __init__(self):
        self.store = {}
        self.calls = []

    def run(self, argv, **kwargs):
        self.calls.append(list(argv))
        cmd = argv[1]
        email = argv[argv.index("-a") + 1]
        if cmd == "add-generic-password":
            self.store[email] = argv[argv.index("-w") + 1]
            return subprocess.CompletedProcess(argv, 0, "", "")
        if cmd == "find-generic-password":
            if email in self.store:
                return subprocess.CompletedProcess(
                    argv, 0, self.store[email] + "\n", "")
            return subprocess.CompletedProcess(argv, 1, "", "not found")
        if cmd == "delete-generic-password":
            if email in self.store:
                del self.store[email]
                return subprocess.CompletedProcess(argv, 0, "", "")
            return subprocess.CompletedProcess(argv, 44, "", "not found")
        return subprocess.CompletedProcess(argv, 1, "", "unknown command")


class AccountsTestBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name)
        self._orig = {
            (accounts, "ACCOUNTS_DIR"): accounts.ACCOUNTS_DIR,
            (accounts, "ACCOUNTS_FILE"): accounts.ACCOUNTS_FILE,
            (logger, "LOG_DIR"): logger.LOG_DIR,
            (logger, "LOG_FILE"): logger.LOG_FILE,
            (signatures, "SIGNATURES_FILE"): signatures.SIGNATURES_FILE,
        }
        accounts.ACCOUNTS_DIR = self.home / ".smail"
        accounts.ACCOUNTS_FILE = accounts.ACCOUNTS_DIR / "accounts.json"
        logger.LOG_DIR = self.home / "Documents" / "Smail" / "logs"
        logger.LOG_FILE = logger.LOG_DIR / "smail.log"
        signatures.SIGNATURES_FILE = self.home / ".smail" / "signatures.json"
        self._keychain_patch = None
        self._run_patch = None
        self.fake_security = FakeSecurity()

    def tearDown(self):
        if self._run_patch is not None:
            self._run_patch.stop()
        if self._keychain_patch is not None:
            self._keychain_patch.stop()
        for (module, attr), value in self._orig.items():
            setattr(module, attr, value)
        self.tmp.cleanup()

    def use_keychain(self):
        """Pretend to be on macOS with a working `security` CLI."""
        self._keychain_patch = patch.object(
            accounts, "_keychain_available", return_value=True)
        self._keychain_patch.start()
        self._run_patch = patch.object(
            accounts.subprocess, "run", self.fake_security.run)
        self._run_patch.start()

    def use_fallback(self):
        """Pretend there is no Keychain (Linux VM): file fallback."""
        self._keychain_patch = patch.object(
            accounts, "_keychain_available", return_value=False)
        self._keychain_patch.start()

    def log_text(self):
        if not logger.LOG_FILE.exists():
            return ""
        return logger.LOG_FILE.read_text(encoding="utf-8")


class TestAccountAddRemove(AccountsTestBase):
    def test_add_remove_relaunch_shows_empty(self):
        """The Dec 7 defect: remove must survive a relaunch."""
        self.use_fallback()
        self.assertTrue(accounts.add_account(
            "gmail", "noahatnitro@gmail.com", "abcdefghijklmnop"))
        self.assertEqual(
            [a["email"] for a in accounts.load_accounts()],
            ["noahatnitro@gmail.com"])
        self.assertTrue(accounts.remove_account("noahatnitro@gmail.com"))
        # A fresh load is what a relaunch does.
        self.assertEqual(accounts.load_accounts(), [])
        self.assertEqual(
            json.loads(accounts.ACCOUNTS_FILE.read_text()), [])

    def test_remove_deletes_signature_too(self):
        self.use_fallback()
        accounts.add_account("gmail", "a@gmail.com", "abcdefghijklmnop")
        signatures.set_signature("a@gmail.com", "Noah\nAsmbli")
        self.assertEqual(signatures.get_signature("a@gmail.com"),
                         "Noah\nAsmbli")
        accounts.remove_account("a@gmail.com")
        self.assertEqual(signatures.get_signature("a@gmail.com"), "")

    def test_remove_nonexistent_returns_false(self):
        self.use_fallback()
        self.assertFalse(accounts.remove_account("nobody@example.com"))

    def test_password_replace_without_delete(self):
        """The second Dec 7 defect: replace the password in place."""
        self.use_fallback()
        accounts.add_account("gmail", "a@gmail.com", "oldpassword000000")
        self.assertTrue(accounts.set_password("a@gmail.com",
                                              "newpassword000000"))
        self.assertEqual(accounts.get_password("a@gmail.com"),
                         "newpassword000000")
        self.assertEqual(
            [a["email"] for a in accounts.load_accounts()], ["a@gmail.com"])
        self.assertNotIn("oldpassword000000",
                         accounts.ACCOUNTS_FILE.read_text())

    def test_set_password_rejects_unknown_account(self):
        self.use_fallback()
        self.assertFalse(accounts.set_password("ghost@example.com",
                                               "newpassword000000"))

    def test_add_rejects_bad_provider_or_email(self):
        self.use_fallback()
        self.assertFalse(accounts.add_account(
            "yahoo", "a@gmail.com", "abcdefghijklmnop"))
        self.assertFalse(accounts.add_account(
            "gmail", "not-an-email", "abcdefghijklmnop"))
        self.assertFalse(accounts.add_account("gmail", "a@gmail.com", ""))


class TestSingleDocumentedLocation(AccountsTestBase):
    def test_only_accounts_json_is_created(self):
        """Account settings live in exactly one documented file."""
        self.use_fallback()
        accounts.add_account("gmail", "a@gmail.com", "abcdefghijklmnop")
        created = {p.name for p in accounts.ACCOUNTS_DIR.iterdir()}
        self.assertEqual(created, {"accounts.json"})
        data = json.loads(accounts.ACCOUNTS_FILE.read_text())
        self.assertEqual(len(data), 1)
        self.assertEqual(set(data[0].keys()),
                         {"provider", "email", "password"})

    def test_no_password_in_file_when_keychain_used(self):
        """On macOS the file holds metadata only, never the password."""
        self.use_keychain()
        accounts.add_account("gmail", "a@gmail.com", "abcdefghijklmnop")
        file_text = accounts.ACCOUNTS_FILE.read_text()
        self.assertNotIn("abcdefghijklmnop", file_text)
        self.assertNotIn("password", file_text)
        self.assertEqual(self.fake_security.store.get("a@gmail.com"),
                         "abcdefghijklmnop")
        self.assertEqual(accounts.get_password("a@gmail.com"),
                         "abcdefghijklmnop")

    def test_remove_calls_keychain_delete(self):
        self.use_keychain()
        accounts.add_account("gmail", "a@gmail.com", "abcdefghijklmnop")
        accounts.remove_account("a@gmail.com")
        self.assertNotIn("a@gmail.com", self.fake_security.store)
        deletes = [c for c in self.fake_security.calls
                   if c[1] == "delete-generic-password"]
        self.assertEqual(len(deletes), 1)
        self.assertIn("a@gmail.com", deletes[0])
        self.assertEqual(accounts.load_accounts(), [])

    def test_legacy_v020_password_migrates_to_keychain(self):
        """A v0.2.0 file with a plaintext password moves it out."""
        self.use_keychain()
        accounts.ACCOUNTS_DIR.mkdir(parents=True, exist_ok=True)
        accounts.ACCOUNTS_FILE.write_text(json.dumps([{
            "provider": "gmail", "email": "a@gmail.com",
            "password": "abcdefghijklmnop"}]), encoding="utf-8")
        loaded = accounts.load_accounts()
        self.assertEqual([a["email"] for a in loaded], ["a@gmail.com"])
        self.assertTrue(loaded[0]["has_password"])
        self.assertNotIn("password", accounts.ACCOUNTS_FILE.read_text())
        self.assertEqual(self.fake_security.store.get("a@gmail.com"),
                         "abcdefghijklmnop")

    def test_keychain_failure_does_not_half_add(self):
        """If the Keychain refuses, the account is not left half-added."""
        self._keychain_patch = patch.object(
            accounts, "_keychain_available", return_value=True)
        self._keychain_patch.start()
        self._run_patch = patch.object(
            accounts.subprocess, "run",
            side_effect=RuntimeError("security not working"))
        self._run_patch.start()
        self.assertFalse(accounts.add_account(
            "gmail", "a@gmail.com", "abcdefghijklmnop"))
        self.assertEqual(accounts.load_accounts(), [])


class TestLoggerHoverDockFormat(AccountsTestBase):
    def test_startup_line_format(self):
        logger.startup()
        text = self.log_text()
        self.assertRegex(
            text,
            r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}\.\d{3} "
            r"\[smail-0\.3\.0\] INFO trigger=startup version=0\.3\.0")

    def test_shutdown_clean_and_failed(self):
        logger.shutdown(ok=True)
        logger.shutdown(ok=False, error_type="RuntimeError")
        text = self.log_text()
        self.assertIn("INFO trigger=shutdown version=0.3.0", text)
        self.assertIn("ERROR trigger=shutdown failed", text)
        self.assertIn("error_type=RuntimeError", text)

    def test_uncaught_exception_is_logged(self):
        previous = logger.install_excepthook()
        try:
            sys.excepthook(ValueError, ValueError("boom"), None)
        finally:
            sys.excepthook = previous
        text = self.log_text()
        self.assertIn("ERROR trigger=uncaught exception", text)
        self.assertIn("error_type=ValueError", text)
        self.assertIn("boom", text)

    def test_credentials_never_logged(self):
        logger.error("login failed", detail="my password is hunter2")
        logger.info("note", token="abc123")
        text = self.log_text()
        self.assertNotIn("hunter2", text)
        self.assertNotIn("abc123", text)
        self.assertIn("[REDACTED credential field]", text)


class TestMainWiring(unittest.TestCase):
    def test_version_and_dialogs_exist(self):
        import main
        self.assertEqual(main.VERSION, "0.3.0")
        self.assertTrue(hasattr(main, "AccountsDialog"))
        self.assertTrue(hasattr(main, "ChangePasswordDialog"))
        self.assertTrue(hasattr(main.SmailApp, "open_accounts_dialog"))
        self.assertTrue(hasattr(main.SmailApp, "open_preferences"))
        self.assertTrue(hasattr(main.SmailApp, "open_log_folder"))
        self.assertTrue(hasattr(main.SmailApp, "_on_account_removed"))

    def test_preferences_wired_to_macos_menu(self):
        """Preferences must never sit greyed out again."""
        source = (Path(__file__).resolve().parent.parent
                  / "main.py").read_text(encoding="utf-8")
        self.assertIn("tk::mac::ShowPreferences", source)
        self.assertIn("Preferences…", source)
        self.assertIn("Accounts…", source)

    def test_main_never_reads_password_from_account_dict(self):
        """Passwords go through accounts.get_password(), not the dict."""
        source = (Path(__file__).resolve().parent.parent
                  / "main.py").read_text(encoding="utf-8")
        self.assertNotIn('["password"]', source)
        self.assertIn("accounts.get_password(", source)

    def test_find_folder_strips_stray_spaces(self):
        self.assertEqual(
            mailcore.find_folder(["INBOX", "Trash"], " Trash"), "Trash")


if __name__ == "__main__":
    unittest.main()
