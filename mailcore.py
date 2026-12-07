"""Smail mail core — stdlib-only IMAP / SMTP. Version 0.3.0.

No GUI imports here, so this module can be imported and tested headless.
No network calls except to the two mail servers in PRESETS.
No credentials are ever logged; passwords are passed in and never stored
in this module — storage lives in accounts.py.

Outlook-style features implemented here (all headlessly testable):
read/unread + flag/star via IMAP flags, move to folder, archive,
delete (to Trash via move; permanent delete via expunge), drafts
(IMAP APPEND to Drafts), create folder, unread counts per folder,
server-side search (IMAP TEXT), local search/sort over loaded messages,
send with Cc/Bcc/attachments, and standard folders.
"""
import imaplib
import mimetypes
import smtplib
import ssl
from email import policy
from email.message import EmailMessage
from email.parser import BytesParser
from email.utils import parsedate_to_datetime

from logger import error, info

VERSION = "0.3.0"

# Server presets — verified Dec 7, 2026 from Google / Apple docs.
PRESETS = {
    "gmail": {
        "label": "Gmail",
        "imap_host": "imap.gmail.com",
        "imap_port": 993,
        "smtp_host": "smtp.gmail.com",
        "smtp_port": 587,
        "smtp_tls": "starttls",
        "auth_note": "Use a 16-character Gmail app password (2-Step Verification on). "
                     "Your normal Google password will NOT work. "
                     "Create one at myaccount.google.com/apppasswords",
    },
    "icloud": {
        "label": "iCloud Mail",
        "imap_host": "imap.mail.me.com",
        "imap_port": 993,
        "smtp_host": "smtp.mail.me.com",
        "smtp_port": 587,
        "smtp_tls": "starttls",
        "auth_note": "Use an iCloud app-specific password (two-factor on). "
                     "Your normal Apple Account password will NOT work. "
                     "Create one at account.apple.com > Sign-In and Security "
                     "> App-Specific Passwords",
    },
}

# Bounded fetch: never fetch an unbounded list. Termination bound is explicit.
MAX_MESSAGES = 100
MAX_FETCH_BYTES = 2_000_000
MAX_FOLDERS = 50
MAX_ATTACHMENTS = 10
MAX_ATTACHMENT_BYTES = 20_000_000  # total, per message (Gmail allows 25 MB)

# Standard folders, in display order. Server names differ per provider
# (e.g. Gmail uses "[Gmail]/Sent"), so the UI matches case-insensitively
# and falls back to the server's own folder list.
STANDARD_FOLDERS = ["INBOX", "Sent", "Drafts", "Trash", "Archive", "Junk"]

VALID_FLAGS = {"\\Seen", "\\Flagged", "\\Deleted", "\\Draft", "\\Answered"}


def _parse_flags(data):
    """Extract Seen/Flagged from an IMAP FETCH response line. Tolerant."""
    text = ""
    if isinstance(data, bytes):
        text = data.decode("utf-8", "ignore")
    elif isinstance(data, str):
        text = data
    return {
        "seen": "\\Seen" in text,
        "flagged": "\\Flagged" in text,
    }


def _date_timestamp(date_str):
    """Parse an RFC 2822 date to a Unix timestamp; 0.0 when unparseable."""
    try:
        dt = parsedate_to_datetime(date_str or "")
        if dt is None:
            return 0.0
        return dt.timestamp()
    except Exception:
        return 0.0


def parse_message(raw_bytes, flags_data=None):
    """Parse raw RFC822 bytes into a small dict. No recursion, no network."""
    try:
        msg = BytesParser(policy=policy.default).parsebytes(raw_bytes)
    except Exception as exc:  # noqa: BLE001 - logged, not raised
        error("parse_message failed", error_type=type(exc).__name__)
        return {"subject": "(unreadable message)", "from": "", "to": "",
                "cc": "", "date": "", "date_ts": 0.0, "message_id": "",
                "body": "", "uid": "", "seen": False, "flagged": False}
    body = ""
    try:
        if msg.is_multipart():
            for part in msg.walk():
                if part.get_content_type() == "text/plain" and not part.get_filename():
                    try:
                        body = part.get_content()
                    except Exception:
                        body = ""
                    break
        else:
            if msg.get_content_type() == "text/plain":
                try:
                    body = msg.get_content()
                except Exception:
                    body = ""
    except Exception as exc:  # noqa: BLE001
        error("parse_message body extraction failed", error_type=type(exc).__name__)
    date_str = str(msg.get("Date", ""))
    flags = _parse_flags(flags_data) if flags_data is not None else {
        "seen": False, "flagged": False}
    return {
        "subject": str(msg.get("Subject", "(no subject)")),
        "from": str(msg.get("From", "")),
        "to": str(msg.get("To", "")),
        "cc": str(msg.get("Cc", "")),
        "date": date_str,
        "date_ts": _date_timestamp(date_str),
        "message_id": str(msg.get("Message-ID", "")),
        "body": body or "",
        "uid": "",
        "seen": flags["seen"],
        "flagged": flags["flagged"],
    }


def list_folders(imap_conn):
    """Return folder names from an open IMAP connection. Bounded loop."""
    try:
        status, data = imap_conn.list()
    except Exception as exc:  # noqa: BLE001
        error("imap list failed", error_type=type(exc).__name__)
        return []
    if status != "OK":
        error("imap list not OK", status=status)
        return []
    folders = []
    for item in data[:MAX_FOLDERS]:  # bound: at most 50 folders shown
        try:
            decoded = item.decode("utf-8", "ignore")
            # Format: (flags) "delimiter" "NAME"
            name = decoded.rsplit('"', 2)[-2] if decoded.count('"') >= 2 else decoded
            folders.append(name)
        except Exception:
            continue
    return folders or ["INBOX"]


def find_folder(folders, wanted):
    """Find a folder name case-insensitively; return the server's spelling.

    Falls back to `wanted` itself when no match exists (the caller may
    then create it). Also matches a trailing segment, so "Sent" finds
    "[Gmail]/Sent". The wanted name is stripped first, so a stray
    space in a folder name can never create a folder with a leading
    space in it.
    """
    wanted = (wanted or "").strip()
    wanted_lower = wanted.lower()
    for folder in folders or []:
        if folder.lower() == wanted_lower:
            return folder
        if folder.lower().endswith("/" + wanted_lower):
            return folder
    return wanted


def create_folder(imap_conn, name):
    """Create a folder on the server. Returns True on success."""
    name = (name or "").strip()
    if not name or len(name) > 100:
        return False
    try:
        status, _ = imap_conn.create(name)
        if status == "OK":
            info("folder created", folder=name)
            return True
        error("create folder failed", folder=name, status=str(status))
        return False
    except Exception as exc:  # noqa: BLE001
        error("create folder failed", folder=name, error_type=type(exc).__name__)
        return False


def ensure_standard_folders(imap_conn):
    """Create any missing standard folders. Returns the folder list."""
    folders = list_folders(imap_conn)
    for wanted in STANDARD_FOLDERS:
        if wanted == "INBOX":
            continue
        if find_folder(folders, wanted) == wanted and wanted not in folders:
            create_folder(imap_conn, wanted)
    return list_folders(imap_conn)


def fetch_headers(imap_conn, folder="INBOX", limit=MAX_MESSAGES):
    """Fetch up to `limit` message headers from a folder. Returns list of dicts.

    Each dict carries subject/from/to/cc/date/date_ts/message_id/body
    (body is empty here — headers only), uid, seen, flagged.
    """
    limit = max(1, min(int(limit), MAX_MESSAGES))
    try:
        status, _ = imap_conn.select(folder, readonly=True)
        if status != "OK":
            error("imap select failed", folder=folder, status=status)
            return []
        status, data = imap_conn.search(None, "ALL")
        if status != "OK" or not data or not data[0]:
            return []
        uids = data[0].split()
        # Newest first, bounded.
        uids = uids[-limit:][::-1]
        messages = []
        for uid in uids:
            try:
                status, msg_data = imap_conn.fetch(
                    uid, "(FLAGS BODY.PEEK[HEADER.FIELDS "
                          "(FROM TO CC SUBJECT DATE MESSAGE-ID)])")
                if status != "OK" or not msg_data:
                    continue
                raw = None
                flags_data = b""
                for item in msg_data:
                    if isinstance(item, tuple) and len(item) >= 2:
                        flags_data = item[0]
                        raw = item[1]
                    elif isinstance(item, bytes) and len(item) > 20:
                        raw = item
                if not isinstance(raw, bytes) or len(raw) > MAX_FETCH_BYTES:
                    continue
                parsed = parse_message(raw, flags_data=flags_data)
                parsed["uid"] = uid.decode("utf-8", "ignore")
                messages.append(parsed)
            except Exception as exc:  # noqa: BLE001
                error("fetch header failed", error_type=type(exc).__name__)
                continue
        info("fetch_headers complete", folder=folder, count=len(messages))
        return messages
    except Exception as exc:  # noqa: BLE001
        error("fetch_headers failed", folder=folder, error_type=type(exc).__name__)
        return []


def fetch_body(imap_conn, folder, uid):
    """Fetch the full body of one message by UID. Bounded to MAX_FETCH_BYTES."""
    try:
        status, _ = imap_conn.select(folder, readonly=True)
        if status != "OK":
            return ""
        status, msg_data = imap_conn.fetch(uid, "(RFC822)")
        if status != "OK" or not msg_data or not msg_data[0]:
            return ""
        raw = msg_data[0][1]
        if isinstance(raw, bytes) and len(raw) > MAX_FETCH_BYTES:
            error("fetch_body too large, skipped", uid=str(uid)[:20])
            return "(Message too large to display.)"
        return parse_message(raw).get("body", "")
    except Exception as exc:  # noqa: BLE001
        error("fetch_body failed", error_type=type(exc).__name__)
        return ""


def server_search(imap_conn, folder, query):
    """Server-side search (IMAP TEXT: subject, body, headers). Returns UIDs.

    Bounded to MAX_MESSAGES UIDs. An empty query returns [].
    """
    query = (query or "").strip()
    if not query:
        return []
    try:
        status, _ = imap_conn.select(folder, readonly=True)
        if status != "OK":
            return []
        status, data = imap_conn.search(None, "TEXT", query)
        if status != "OK" or not data or not data[0]:
            return []
        return [u.decode("utf-8", "ignore")
                for u in data[0].split()[-MAX_MESSAGES:]]
    except Exception as exc:  # noqa: BLE001
        error("server search failed", folder=folder, error_type=type(exc).__name__)
        return []


def search_messages(messages, query):
    """Local search over loaded messages: subject, sender, Cc, body.

    Case-insensitive. An empty query returns the messages unchanged.
    Pure function — no network, headlessly testable.
    """
    query = (query or "").strip().lower()
    if not query:
        return list(messages)
    out = []
    for m in messages:
        haystack = " ".join([
            str(m.get("subject", "")), str(m.get("from", "")),
            str(m.get("to", "")), str(m.get("cc", "")),
            str(m.get("body", "")),
        ]).lower()
        if query in haystack:
            out.append(m)
    return out


def sort_messages(messages, key="date", reverse=True):
    """Sort loaded messages. key: date | sender | subject. Pure function."""
    if key == "sender":
        return sorted(messages,
                      key=lambda m: str(m.get("from", "")).lower(),
                      reverse=reverse)
    if key == "subject":
        return sorted(messages,
                      key=lambda m: str(m.get("subject", "")).lower(),
                      reverse=reverse)
    # date (default): newest first when reverse=True.
    return sorted(messages,
                  key=lambda m: float(m.get("date_ts") or 0.0),
                  reverse=reverse)


def set_flag(imap_conn, folder, uid, flag, add=True):
    """Set or clear an IMAP flag (\\Seen, \\Flagged, \\Deleted, ...).

    Returns True on success. Unknown flags are rejected, never sent.
    """
    if flag not in VALID_FLAGS:
        error("set_flag rejected unknown flag", flag=str(flag)[:20])
        return False
    try:
        status, _ = imap_conn.select(folder)
        if status != "OK":
            return False
        action = "+FLAGS" if add else "-FLAGS"
        imap_conn.store(uid, action, flag)
        return True
    except Exception as exc:  # noqa: BLE001
        error("set_flag failed", folder=folder, flag=flag,
              error_type=type(exc).__name__)
        return False


def mark_read(imap_conn, folder, uid):
    return set_flag(imap_conn, folder, uid, "\\Seen", add=True)


def mark_unread(imap_conn, folder, uid):
    return set_flag(imap_conn, folder, uid, "\\Seen", add=False)


def set_flagged(imap_conn, folder, uid, flagged=True):
    return set_flag(imap_conn, folder, uid, "\\Flagged", add=flagged)


def move_message(imap_conn, folder, uid, dest_folder):
    """Move a message to another folder (COPY + delete + expunge).

    Returns True on success. The destination is created first when it
    does not exist.
    """
    try:
        status, _ = imap_conn.select(folder)
        if status != "OK":
            return False
        folders = list_folders(imap_conn)
        if dest_folder not in folders:
            create_folder(imap_conn, dest_folder)
        status, _ = imap_conn.copy(uid, dest_folder)
        if status != "OK":
            error("move copy failed", folder=folder, dest=dest_folder)
            return False
        imap_conn.store(uid, "+FLAGS", "\\Deleted")
        imap_conn.expunge()
        info("message moved", folder=folder, dest=dest_folder)
        return True
    except Exception as exc:  # noqa: BLE001
        error("move failed", folder=folder, dest=dest_folder,
              error_type=type(exc).__name__)
        return False


def archive_message(imap_conn, folder, uid):
    """Move a message to the Archive folder (created if missing)."""
    folders = list_folders(imap_conn)
    dest = find_folder(folders, "Archive")
    return move_message(imap_conn, folder, uid, dest)


def get_unread_counts(imap_conn, folders):
    """Return {folder: unread count} for the given folders (bounded).

    One UNSEEN search per folder; a folder that errors counts as 0.
    """
    counts = {}
    for folder in (folders or [])[:MAX_FOLDERS]:
        try:
            status, _ = imap_conn.select(folder, readonly=True)
            if status != "OK":
                counts[folder] = 0
                continue
            status, data = imap_conn.search(None, "UNSEEN")
            if status == "OK" and data and data[0]:
                counts[folder] = len(data[0].split())
            else:
                counts[folder] = 0
        except Exception as exc:  # noqa: BLE001
            error("unread count failed", folder=folder,
                  error_type=type(exc).__name__)
            counts[folder] = 0
    return counts


def connect_imap(preset_key, email_address, password):
    """Open an IMAP SSL connection and log in. Caller closes it."""
    preset = PRESETS[preset_key]
    context = ssl.create_default_context()
    conn = imaplib.IMAP4_SSL(preset["imap_host"], preset["imap_port"],
                              ssl_context=context)
    conn.login(email_address, password)
    info("imap login ok", host=preset["imap_host"], account=email_address)
    return conn


def _build_message(email_address, to_addrs, cc_addrs, bcc_addrs,
                   subject, body, reply_to=None, attachments=None):
    """Build an EmailMessage. Returns (message, recipients) or (None, []).

    Attachments are bounded: at most 10 files, 20 MB total. Oversize
    attachments are rejected before anything is sent.
    """
    msg = EmailMessage()
    msg["From"] = email_address
    msg["To"] = ", ".join(to_addrs)
    if cc_addrs:
        msg["Cc"] = ", ".join(cc_addrs)
    msg["Subject"] = subject
    if reply_to:
        msg["In-Reply-To"] = reply_to
    msg.set_content(body or "")
    total = 0
    for path in (attachments or [])[:MAX_ATTACHMENTS]:
        try:
            import os
            size = os.path.getsize(path)
            total += size
            if total > MAX_ATTACHMENT_BYTES:
                error("attachments too large, send refused",
                      total_bytes=total)
                return (None, [])
            ctype, _ = mimetypes.guess_type(path)
            if ctype is None:
                ctype = "application/octet-stream"
            maintype, subtype = ctype.split("/", 1)
            with open(path, "rb") as f:
                data = f.read()
            msg.add_attachment(data, maintype=maintype, subtype=subtype,
                               filename=os.path.basename(path))
        except Exception as exc:  # noqa: BLE001
            error("attachment failed", error_type=type(exc).__name__)
            return (None, [])
    recipients = list(to_addrs) + list(cc_addrs or []) + list(bcc_addrs or [])
    return (msg, recipients)


def send_mail(preset_key, email_address, password, to_addrs, subject, body,
              reply_to=None, cc=None, bcc=None, attachments=None):
    """Send one message via SMTP. Cc/Bcc/attachments are optional.

    Returns True on success. Bcc recipients are in the SMTP envelope
    only — they never appear in the message headers.
    """
    preset = PRESETS[preset_key]
    to_addrs = [a.strip() for a in (to_addrs or []) if a.strip()]
    cc_addrs = [a.strip() for a in (cc or []) if a.strip()]
    bcc_addrs = [a.strip() for a in (bcc or []) if a.strip()]
    if not to_addrs:
        error("send_mail refused: no recipients")
        return False
    msg, recipients = _build_message(
        email_address, to_addrs, cc_addrs, bcc_addrs,
        subject, body, reply_to=reply_to, attachments=attachments)
    if msg is None:
        return False
    context = ssl.create_default_context()
    try:
        if preset["smtp_port"] == 465:
            server = smtplib.SMTP_SSL(preset["smtp_host"], 465, context=context)
        else:
            server = smtplib.SMTP(preset["smtp_host"], preset["smtp_port"])
            server.starttls(context=context)
        try:
            server.login(email_address, password)
            server.send_message(msg, email_address, recipients)
        finally:
            server.quit()
        info("smtp send ok", host=preset["smtp_host"], to_count=len(recipients))
        return True
    except Exception as exc:  # noqa: BLE001
        error("smtp send failed", host=preset["smtp_host"],
              error_type=type(exc).__name__)
        return False


def save_draft(imap_conn, email_address, to_addrs, subject, body,
               cc=None, bcc=None):
    """Save a draft to the Drafts folder (IMAP APPEND, \\Draft flag).

    Returns True on success. The Drafts folder is created if missing.
    """
    try:
        msg, _recipients = _build_message(
            email_address, [a for a in (to_addrs or []) if a.strip()],
            [a for a in (cc or []) if a.strip()],
            [a for a in (bcc or []) if a.strip()],
            subject, body)
        if msg is None:
            return False
        folders = list_folders(imap_conn)
        dest = find_folder(folders, "Drafts")
        if dest not in folders:
            create_folder(imap_conn, dest)
        status, _ = imap_conn.append(dest, "\\Draft", None, msg.as_bytes())
        if status == "OK":
            info("draft saved", folder=dest)
            return True
        error("save draft failed", folder=dest, status=str(status))
        return False
    except Exception as exc:  # noqa: BLE001
        error("save draft failed", error_type=type(exc).__name__)
        return False


def delete_message(imap_conn, folder, uid):
    """Flag a message deleted, then expunge. Returns True on success.

    This is the permanent delete (used from Trash). Ordinary delete in
    the UI moves the message to Trash instead — see move_message.
    """
    try:
        status, _ = imap_conn.select(folder)
        if status != "OK":
            return False
        imap_conn.store(uid, "+FLAGS", "\\Deleted")
        imap_conn.expunge()
        info("message deleted", folder=folder)
        return True
    except Exception as exc:  # noqa: BLE001
        error("delete failed", folder=folder, error_type=type(exc).__name__)
        return False
