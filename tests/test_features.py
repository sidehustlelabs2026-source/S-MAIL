"""Headless tests for Smail 0.3.0 features — no Tkinter, no real login.

Covers: search/sort over loaded messages, flag/move/archive/unread
counts with a mocked IMAP connection, send with Cc/Bcc/attachments,
draft saving, rules, signatures, and local contacts.
"""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import contacts
import mailcore
import rules
import signatures


def _msg(uid, subject, sender, body="", seen=False, flagged=False,
         date="Mon, 7 Dec 2026 04:00:00 -0500"):
    return {"uid": uid, "subject": subject, "from": sender, "to": "",
            "cc": "", "date": date, "date_ts": mailcore._date_timestamp(date),
            "message_id": "", "body": body, "seen": seen, "flagged": flagged}


class TestSearchSort(unittest.TestCase):
    def setUp(self):
        self.msgs = [
            _msg("1", "Koala facts", "a@example.com", "fingerprints",
                 date="Mon, 7 Dec 2026 04:00:00 -0500"),
            _msg("2", "Invoice", "billing@example.com", "please pay",
                 date="Tue, 8 Dec 2026 04:00:00 -0500"),
            _msg("3", "koala again", "b@example.com", "eucalyptus",
                 date="Sun, 6 Dec 2026 04:00:00 -0500"),
        ]

    def test_search_subject(self):
        self.assertEqual(len(mailcore.search_messages(self.msgs, "koala")), 2)

    def test_search_sender(self):
        found = mailcore.search_messages(self.msgs, "billing@")
        self.assertEqual([m["uid"] for m in found], ["2"])

    def test_search_body(self):
        found = mailcore.search_messages(self.msgs, "eucalyptus")
        self.assertEqual([m["uid"] for m in found], ["3"])

    def test_search_empty_returns_all(self):
        self.assertEqual(len(mailcore.search_messages(self.msgs, "")), 3)

    def test_sort_date_newest_first(self):
        ordered = mailcore.sort_messages(self.msgs, key="date", reverse=True)
        self.assertEqual([m["uid"] for m in ordered], ["2", "1", "3"])

    def test_sort_date_oldest_first(self):
        ordered = mailcore.sort_messages(self.msgs, key="date", reverse=False)
        self.assertEqual([m["uid"] for m in ordered], ["3", "1", "2"])

    def test_sort_sender(self):
        ordered = mailcore.sort_messages(self.msgs, key="sender", reverse=False)
        self.assertEqual([m["uid"] for m in ordered], ["1", "3", "2"])

    def test_sort_subject(self):
        ordered = mailcore.sort_messages(self.msgs, key="subject", reverse=False)
        self.assertEqual([m["uid"] for m in ordered], ["2", "3", "1"])


class TestFlagsAndFoldersMocked(unittest.TestCase):
    def setUp(self):
        self.conn = MagicMock()
        self.conn.select.return_value = ("OK", [b"1"])
        self.conn.list.return_value = (
            "OK", [b'(\\HasNoChildren) "/" "INBOX"',
                   b'(\\HasNoChildren) "/" "Archive"',
                   b'(\\HasNoChildren) "/" "Trash"'.replace(b'" Trash"', b'"Trash"')])

    def test_set_flag_seen(self):
        self.assertTrue(mailcore.mark_read(self.conn, "INBOX", "1"))
        self.conn.store.assert_called_with("1", "+FLAGS", "\\Seen")

    def test_mark_unread(self):
        self.assertTrue(mailcore.mark_unread(self.conn, "INBOX", "1"))
        self.conn.store.assert_called_with("1", "-FLAGS", "\\Seen")

    def test_set_flagged(self):
        self.assertTrue(mailcore.set_flagged(self.conn, "INBOX", "1", True))
        self.conn.store.assert_called_with("1", "+FLAGS", "\\Flagged")

    def test_unknown_flag_rejected(self):
        self.assertFalse(mailcore.set_flag(
            self.conn, "INBOX", "1", "\\Bogus", add=True))
        self.conn.store.assert_not_called()

    def test_move_message(self):
        self.conn.copy.return_value = ("OK", [b""])
        self.assertTrue(mailcore.move_message(
            self.conn, "INBOX", "1", "Archive"))
        self.conn.copy.assert_called_with("1", "Archive")
        self.conn.store.assert_called_with("1", "+FLAGS", "\\Deleted")

    def test_move_copy_failure(self):
        self.conn.copy.return_value = ("NO", [b"failed"])
        self.assertFalse(mailcore.move_message(
            self.conn, "INBOX", "1", "Archive"))

    def test_create_folder(self):
        self.conn.create.return_value = ("OK", [b""])
        self.assertTrue(mailcore.create_folder(self.conn, "Receipts"))

    def test_create_folder_rejects_blank(self):
        self.assertFalse(mailcore.create_folder(self.conn, "   "))
        self.conn.create.assert_not_called()

    def test_find_folder_matches_gmail_style(self):
        folders = ["INBOX", "[Gmail]/Sent", "[Gmail]/Trash"]
        self.assertEqual(mailcore.find_folder(folders, "Sent"), "[Gmail]/Sent")
        self.assertEqual(mailcore.find_folder(folders, "Archive"), "Archive")

    def test_unread_counts(self):
        self.conn.search.return_value = ("OK", [b"1 2 3"])
        counts = mailcore.get_unread_counts(self.conn, ["INBOX", "Archive"])
        self.assertEqual(counts, {"INBOX": 3, "Archive": 3})

    def test_fetch_headers_flags(self):
        self.conn.search.return_value = ("OK", [b"1"])
        raw = (b"From: a@example.com\r\nSubject: Hi\r\n"
               b"Date: Mon, 7 Dec 2026\r\n\r\n")
        self.conn.fetch.return_value = (
            "OK", [(b'1 (FLAGS (\\Seen \\Flagged))', raw)])
        msgs = mailcore.fetch_headers(self.conn, "INBOX")
        self.assertEqual(len(msgs), 1)
        self.assertTrue(msgs[0]["seen"])
        self.assertTrue(msgs[0]["flagged"])
        self.assertEqual(msgs[0]["subject"], "Hi")

    def test_parse_message_cc_to_message_id(self):
        raw = (b"From: a@example.com\r\nTo: b@example.com\r\n"
               b"Cc: c@example.com\r\nSubject: Hi\r\n"
               b"Message-ID: <abc@x>\r\n"
               b"Content-Type: text/plain\r\n\r\nBody.\r\n")
        msg = mailcore.parse_message(raw)
        self.assertEqual(msg["to"], "b@example.com")
        self.assertEqual(msg["cc"], "c@example.com")
        self.assertEqual(msg["message_id"], "<abc@x>")


class TestSendDraftsMocked(unittest.TestCase):
    def test_send_with_cc_bcc(self):
        with patch("mailcore.smtplib.SMTP") as mock_smtp:
            server = mock_smtp.return_value
            ok = mailcore.send_mail(
                "gmail", "a@gmail.com", "xxxx", ["b@gmail.com"],
                "Hi", "Body", cc=["c@gmail.com"], bcc=["d@gmail.com"])
            self.assertTrue(ok)
            sent_msg = server.send_message.call_args[0][0]
            self.assertEqual(sent_msg["Cc"], "c@gmail.com")
            self.assertNotIn("Bcc", sent_msg)
            recipients = server.send_message.call_args[0][2]
            self.assertIn("d@gmail.com", recipients)

    def test_send_with_attachment(self):
        with tempfile.NamedTemporaryFile(
                "w", suffix=".txt", delete=False) as f:
            f.write("hello")
            path = f.name
        try:
            with patch("mailcore.smtplib.SMTP") as mock_smtp:
                server = mock_smtp.return_value
                ok = mailcore.send_mail(
                    "gmail", "a@gmail.com", "xxxx", ["b@gmail.com"],
                    "Hi", "Body", attachments=[path])
                self.assertTrue(ok)
                sent_msg = server.send_message.call_args[0][0]
                self.assertIn(os.path.basename(path), sent_msg.as_string())
        finally:
            os.unlink(path)

    def test_send_missing_attachment_refused(self):
        with patch("mailcore.smtplib.SMTP") as mock_smtp:
            server = mock_smtp.return_value
            ok = mailcore.send_mail(
                "gmail", "a@gmail.com", "xxxx", ["b@gmail.com"],
                "Hi", "Body", attachments=["/no/such/file.txt"])
            self.assertFalse(ok)
            server.login.assert_not_called()

    def test_save_draft(self):
        conn = MagicMock()
        conn.list.return_value = ("OK", [b'(\\HasNoChildren) "/" "INBOX"'])
        conn.append.return_value = ("OK", [b""])
        ok = mailcore.save_draft(conn, "a@gmail.com", ["b@gmail.com"],
                                 "Draft subject", "Draft body")
        self.assertTrue(ok)
        self.assertEqual(conn.append.call_args[0][0], "Drafts")


class TestRulesSignaturesContacts(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self._orig = {}
        for module, attr in ((rules, "RULES_FILE"),
                             (signatures, "SIGNATURES_FILE"),
                             (contacts, "CONTACTS_FILE")):
            self._orig[(module, attr)] = getattr(module, attr)
            setattr(module, attr, Path(self.tmp.name) / attr.lower())

    def tearDown(self):
        for (module, attr), value in self._orig.items():
            setattr(module, attr, value)
        self.tmp.cleanup()

    def test_rule_matches_sender_and_moves(self):
        rule = rules.add_rule("Newsletters", sender_contains="news@",
                              move_to="Archive")
        self.assertIsNotNone(rule)
        msgs = [_msg("1", "Hello", "news@example.com"),
                _msg("2", "Hello", "friend@example.com")]
        moves = rules.apply_rules(msgs, rules.load_rules())
        self.assertEqual(moves, {"1": "Archive"})

    def test_rule_needs_condition_and_destination(self):
        self.assertIsNone(rules.add_rule("Bad", move_to="Archive"))
        self.assertIsNone(rules.add_rule("Bad", sender_contains="x@"))

    def test_disabled_rule_does_not_match(self):
        rule = rules.add_rule("Off", sender_contains="news@",
                              move_to="Archive")
        rules.set_rule_enabled(rule["id"], False)
        msgs = [_msg("1", "Hello", "news@example.com")]
        self.assertEqual(rules.apply_rules(msgs, rules.load_rules()), {})

    def test_first_matching_rule_wins(self):
        rules.add_rule("First", sender_contains="news@", move_to="Archive")
        rules.add_rule("Second", sender_contains="news@", move_to="Junk")
        moves = rules.apply_rules(
            [_msg("1", "Hi", "news@example.com")], rules.load_rules())
        self.assertEqual(moves, {"1": "Archive"})

    def test_signature_append_once(self):
        self.assertTrue(signatures.set_signature(
            "a@gmail.com", "Noah\nAsmbli"))
        body = signatures.append_signature(
            "Hello", signatures.get_signature("a@gmail.com"))
        self.assertIn("-- \nNoah", body)
        self.assertEqual(signatures.append_signature(body, "Noah\nAsmbli"), body)

    def test_signature_empty_is_noop(self):
        self.assertEqual(signatures.append_signature("Hello", ""), "Hello")

    def test_contacts_add_search_dedupe(self):
        self.assertTrue(contacts.add_contact("Ada", "ada@example.com"))
        self.assertTrue(contacts.add_contact("Ada Lovelace", "ada@example.com"))
        found = contacts.search_contacts("ada")
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]["name"], "Ada Lovelace")
        self.assertEqual(contacts.search_contacts("zzz"), [])

    def test_contacts_reject_bad_email(self):
        self.assertFalse(contacts.add_contact("Nope", "not-an-email"))


if __name__ == "__main__":
    unittest.main()
