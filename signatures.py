"""Smail signatures — one signature per account, local only.

Stored in ~/.smail/signatures.json as {email: signature text}.
No credentials here — signatures are just text. Headlessly testable.
"""
import json
import os
from pathlib import Path

from logger import error

SIGNATURES_FILE = Path.home() / ".smail" / "signatures.json"
MAX_SIGNATURE_CHARS = 2000


def load_signatures():
    """Return {email: signature} ({} when none / unreadable)."""
    if not SIGNATURES_FILE.exists():
        return {}
    try:
        with open(SIGNATURES_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except Exception as exc:  # noqa: BLE001
        error("load_signatures failed", error_type=type(exc).__name__)
        return {}


def save_signatures(signatures):
    """Write signatures. Returns True on success."""
    try:
        SIGNATURES_FILE.parent.mkdir(parents=True, exist_ok=True)
        with open(SIGNATURES_FILE, "w", encoding="utf-8") as f:
            json.dump(signatures or {}, f, indent=2)
        try:
            os.chmod(SIGNATURES_FILE, 0o600)
        except Exception:
            pass
        return True
    except Exception as exc:  # noqa: BLE001
        error("save_signatures failed", error_type=type(exc).__name__)
        return False


def get_signature(email_address):
    """Return the signature for an account ("" when none)."""
    return load_signatures().get((email_address or "").strip().lower(), "")


def set_signature(email_address, text):
    """Set (or clear, with empty text) one account's signature."""
    email_address = (email_address or "").strip().lower()
    if not email_address:
        return False
    text = (text or "")[:MAX_SIGNATURE_CHARS]
    signatures = load_signatures()
    if text.strip():
        signatures[email_address] = text
    else:
        signatures.pop(email_address, None)
    return save_signatures(signatures)


def remove_signature(email_address):
    """Delete one account's signature (used when the account is removed).

    Returns True on success. Removing an account must not leave its
    signature behind, or a re-added account would inherit stale text.
    """
    email_address = (email_address or "").strip().lower()
    if not email_address:
        return False
    signatures = load_signatures()
    signatures.pop(email_address, None)
    return save_signatures(signatures)


def append_signature(body, signature):
    """Append a signature to a message body, once, Outlook-style.

    Uses the "-- " separator. If the body already ends with the
    signature, it is returned unchanged.
    """
    signature = (signature or "").strip()
    if not signature:
        return body or ""
    body = body or ""
    if body.rstrip().endswith(signature):
        return body
    return body.rstrip() + "\n\n-- \n" + signature
