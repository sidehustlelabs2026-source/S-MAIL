"""Smail account storage — local only, never in the repo.

File: ~/.smail/accounts.json, mode 0600.
If macOS Keychain is available, passwords can be stored there instead
via the `security` CLI; the JSON file then holds only the account
metadata (provider, email, server settings). The JSON path is the
default because it works the same on High Sierra and on this VM.
"""
import json
import os
from pathlib import Path

from logger import error, info

ACCOUNTS_DIR = Path.home() / ".smail"
ACCOUNTS_FILE = ACCOUNTS_DIR / "accounts.json"


def _ensure_dir():
    ACCOUNTS_DIR.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(ACCOUNTS_DIR, 0o700)
    except Exception:
        pass


def load_accounts():
    """Return a list of account dicts. Passwords are never logged."""
    _ensure_dir()
    if not ACCOUNTS_FILE.exists():
        return []
    try:
        with open(ACCOUNTS_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, list):
            return data
        return []
    except Exception as exc:  # noqa: BLE001
        error("load_accounts failed", error_type=type(exc).__name__)
        return []


def save_accounts(accounts):
    """Write accounts, forcing file mode 0600. Returns True on success."""
    _ensure_dir()
    try:
        with open(ACCOUNTS_FILE, "w", encoding="utf-8") as f:
            json.dump(accounts, f, indent=2)
        os.chmod(ACCOUNTS_FILE, 0o600)
        info("accounts saved", count=len(accounts))
        return True
    except Exception as exc:  # noqa: BLE001
        error("save_accounts failed", error_type=type(exc).__name__)
        return False


def add_account(provider, email_address, password):
    """Add (or replace) one account. Provider is 'gmail' or 'icloud'."""
    accounts = [a for a in load_accounts()
                if a.get("email") != email_address]
    accounts.append({
        "provider": provider,
        "email": email_address,
        "password": password,
    })
    return save_accounts(accounts)


def remove_account(email_address):
    accounts = [a for a in load_accounts()
                if a.get("email") != email_address]
    return save_accounts(accounts)
