"""Smail local contacts — a simple address book, local only.

Stored in ~/.smail/contacts.json as a list of {"name", "email"}.
No credentials here. Headlessly testable. Contacts are local to
Smail — they are NOT synced to Gmail / iCloud contacts (that sync
is out of scope for v0.1; see README).
"""
import json
import os
from pathlib import Path

from logger import error

CONTACTS_FILE = Path.home() / ".smail" / "contacts.json"
MAX_CONTACTS = 500


def load_contacts():
    """Return the list of contact dicts ([] when none / unreadable)."""
    if not CONTACTS_FILE.exists():
        return []
    try:
        with open(CONTACTS_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, list) else []
    except Exception as exc:  # noqa: BLE001
        error("load_contacts failed", error_type=type(exc).__name__)
        return []


def save_contacts(contact_list):
    """Write contacts (bounded). Returns True on success."""
    contact_list = list(contact_list or [])[:MAX_CONTACTS]
    try:
        CONTACTS_FILE.parent.mkdir(parents=True, exist_ok=True)
        with open(CONTACTS_FILE, "w", encoding="utf-8") as f:
            json.dump(contact_list, f, indent=2)
        try:
            os.chmod(CONTACTS_FILE, 0o600)
        except Exception:
            pass
        return True
    except Exception as exc:  # noqa: BLE001
        error("save_contacts failed", error_type=type(exc).__name__)
        return False


def add_contact(name, email_address):
    """Add (or update) one contact. Returns True on success, False if invalid."""
    email_address = (email_address or "").strip().lower()
    if "@" not in email_address:
        return False
    name = (name or "").strip() or email_address
    contact_list = [c for c in load_contacts()
                    if c.get("email", "").lower() != email_address]
    contact_list.append({"name": name, "email": email_address})
    contact_list.sort(key=lambda c: c.get("name", "").lower())
    return save_contacts(contact_list)


def remove_contact(email_address):
    """Remove a contact by email. Returns True on success."""
    email_address = (email_address or "").strip().lower()
    contact_list = [c for c in load_contacts()
                    if c.get("email", "").lower() != email_address]
    return save_contacts(contact_list)


def search_contacts(query):
    """Case-insensitive search over name and email. Pure over stored data."""
    query = (query or "").strip().lower()
    if not query:
        return load_contacts()
    return [c for c in load_contacts()
            if query in str(c.get("name", "")).lower()
            or query in str(c.get("email", "")).lower()]
