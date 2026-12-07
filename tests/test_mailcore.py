"""Headless tests for Smail mailcore — IMAP/SMTP mocked, no real login."""
import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import mailcore


class TestParseMessage(unittest.TestCase):
    def test_plain_text(self):
        raw = (b"From: a@example.com\r\nSubject: Hello\r\n"
               b"Date: Mon, 7 Dec 2026 04:00:00 -0500\r\n"
               b"Content-Type: text/plain\r\n\r\nBody here.\r\n")
        msg = mailcore.parse_message(raw)
        self.assertEqual(msg["subject"], "Hello")
        self.assertIn("a@example.com", msg["from"])
        self.assertIn("Body here", msg["body"])

    def test_unreadable(self):
        msg = mailcore.parse_message(b"\xff\xfe not an email")
        self.assertIn("subject", msg)


class TestPresets(unittest.TestCase):
    def test_gmail_preset(self):
        p = mailcore.PRESETS["gmail"]
        self.assertEqual(p["imap_host"], "imap.gmail.com")
        self.assertEqual(p["imap_port"], 993)
        self.assertEqual(p["smtp_host"], "smtp.gmail.com")

    def test_icloud_preset(self):
        p = mailcore.PRESETS["icloud"]
        self.assertEqual(p["imap_host"], "imap.mail.me.com")
        self.assertEqual(p["imap_port"], 993)
        self.assertEqual(p["smtp_host"], "smtp.mail.me.com")


class TestFetchHeadersMocked(unittest.TestCase):
    def test_fetch_headers(self):
        conn = MagicMock()
        conn.select.return_value = ("OK", [b"1"])
        conn.search.return_value = ("OK", [b"1 2"])
        raw = (b"From: a@example.com\r\nSubject: Hi\r\n"
               b"Date: Mon, 7 Dec 2026\r\n\r\n")
        conn.fetch.return_value = ("OK", [(b"1", raw)])
        msgs = mailcore.fetch_headers(conn, "INBOX", limit=10)
        self.assertEqual(len(msgs), 2)
        self.assertEqual(msgs[0]["subject"], "Hi")

    def test_fetch_body_too_large(self):
        conn = MagicMock()
        conn.select.return_value = ("OK", [b"1"])
        conn.fetch.return_value = ("OK", [(b"1", b"x" * (mailcore.MAX_FETCH_BYTES + 1))])
        body = mailcore.fetch_body(conn, "INBOX", "1")
        self.assertIn("too large", body)


class TestSendMocked(unittest.TestCase):
    def test_send_mail(self):
        with patch("mailcore.smtplib.SMTP") as mock_smtp:
            server = mock_smtp.return_value
            ok = mailcore.send_mail("gmail", "a@gmail.com", "xxxx",
                                    ["b@gmail.com"], "Hi", "Body")
            self.assertTrue(ok)
            server.login.assert_called_once()
            server.send_message.assert_called_once()


if __name__ == "__main__":
    unittest.main()
