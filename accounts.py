"""Smail account storage — v0.3.0 rewrite.

THE one place Smail keeps account settings, and the only place it
ever writes them:

    ~/.smail/accounts.json          (mode 0600, folder mode 0700)

That file holds provider + email only. It never holds a password on
macOS. Passwords (Gmail app passwords / iCloud app-specific
passwords) live in the macOS Keychain, service "S-mail", account =
the email address, reached through the system `security` CLI:

    security add-generic-password -a <email> -s S-mail -w <pw> -U
    security find-generic-password -a <email> -s S-mail -w
    security delete-generic-password -a <email> -s S-mail

Off macOS (this Linux VM, and the headless tests) there is no
Keychain, so the password is kept in the same accounts.json file
under "password" instead. That fallback is the only exception, it is
logged as a warning when it happens, and the file stays mode 0600.

Why this layout: in v0.2.0 the account lived in the same
accounts.json file, but nothing in the app could remove it. There
was no Accounts dialog, no Remove button, and Preferences was
greyed out, so Noah deleted the app, the Library folders, the
Containers entries and keychain items, and the account still came
back. None of those places held it. ~/.smail/accounts.json did.
v0.3.0 fixes that at the root: accounts.py owns every store the
account touches, and remove_account() deletes the account from all
of them (config file, Keychain, signature) in one call. The Accounts
dialog in main.py calls it, so removing an account now works from
inside the app, and a relaunch shows an empty accounts list.

Legacy v0.2.0 files: an accounts.json entry that still carries a
"password" field is migrated on load when the Keychain is
available. The password moves to the Keychain, the field is
stripped from the file, and the migration is logged. Off macOS the
field is left in place (fallback mode) and works as before.

Passwords are never logged. Every log line here carries the email
only, never the password.
"""
import json
import os
import platform
import shutil
import subprocess
from pathlib import Path

from logger import error, info, warn

ACCOUNTS_DIR = Path.home() / ".smail"
ACCOUNTS_FILE = ACCOUNTS_DIR / "accounts.json"

KEYCHAIN_SERVICE = "S-mail"
PROVIDERS = ("gmail", "icloud")


def _ensure_dir():
    """Create ~/.smail/ (mode 0700). Never raises."""
    try:
        ACCOUNTS_DIR.mkdir(parents=True, exist_ok=True)
        os.chmod(ACCOUNTS_DIR, 0o700)
    except Exception:
        pass


def _keychain_available():
    """True on macOS when the `security` CLI exists. False elsewhere."""
    return platform.system() == "Darwin" and shutil.which("security") is not None


def _norm_email(email):
    return (email or "").strip().lower()


# -- Keychain (macOS) ----------------------------------------------------
#
# Each helper returns True/False (or the password / None for get).
# A missing entry is not an error for delete; a failed lookup logs
# an error with no credential in it.

def _keychain_set(email, password):
    """Store (or update, with -U) one password in the Keychain."""
    try:
        result = subprocess.run(
            ["security", "add-generic-password",
             "-a", email, "-s", KEYCHAIN_SERVICE, "-w", password, "-U"],
            capture_output=True, text=True, timeout=15)
        if result.returncode == 0:
            return True
        error("keychain store failed", account=email,
              detail=result.stderr.strip()[:80])
        return False
    except Exception as exc:  # noqa: BLE001
        error("keychain store failed", account=email,
              error_type=type(exc).__name__)
        return False


def _keychain_get(email):
    """Read one password from the Keychain. None when missing/failing."""
    try:
        result = subprocess.run(
            ["security", "find-generic-password",
             "-a", email, "-s", KEYCHAIN_SERVICE, "-w"],
            capture_output=True, text=True, timeout=15)
        if result.returncode == 0:
            return result.stdout.strip() or None
        return None
    except Exception as exc:  # noqa: BLE001
        error("keychain read failed", account=email,
              error_type=type(exc).__name__)
        return None


def _keychain_delete(email):
    """Delete one Keychain entry. True when gone (or never there)."""
    try:
        result = subprocess.run(
            ["security", "delete-generic-password",
             "-a", email, "-s", KEYCHAIN_SERVICE],
            capture_output=True, text=True, timeout=15)
        return result.returncode == 0
    except Exception as exc:  # noqa: BLE001
        error("keychain delete failed", account=email,
              error_type=type(exc).__name__)
        return False


# -- Config file -----------------------------------------------------------
#
# accounts.json is a list of {"provider": "gmail"|"icloud",
# "email": "..."} dicts. On macOS there is no "password" key. Off
# macOS (fallback) the dict also carries "password".

def _read_file():
    """Read accounts.json. Returns a list (possibly empty)."""
    if not ACCOUNTS_FILE.exists():
        return []
    try:
        with open(ACCOUNTS_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, list) else []
    except Exception as exc:  # noqa: BLE001
        error("load_accounts failed", error_type=type(exc).__name__)
        return []


def _write_file(account_list):
    """Write accounts.json atomically (temp file + replace), mode 0600."""
    _ensure_dir()
    tmp = ACCOUNTS_FILE.with_suffix(".json.tmp")
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(account_list, f, indent=2)
        os.chmod(tmp, 0o600)
        os.replace(tmp, ACCOUNTS_FILE)
        return True
    except Exception as exc:  # noqa: BLE001
        error("save_accounts failed", error_type=type(exc).__name__)
        try:
            tmp.unlink()
        except Exception:
            pass
        return False


def _migrate_legacy_passwords(account_list):
    """Move v0.2.0 plaintext passwords out of the file, onto macOS.

    Only runs when the Keychain is available. Each entry with a
    "password" field gets that password stored in the Keychain and
    the field stripped. The file is rewritten only when something
    actually moved. Returns True when the list changed.
    """
    if not _keychain_available():
        return False
    changed = False
    for entry in account_list:
        password = entry.pop("password", None)
        if password:
            if _keychain_set(entry.get("email", ""), password):
                info("account password migrated to keychain",
                     account=entry.get("email", ""))
                changed = True
            else:
                # Keep the password in the file rather than lose it.
                entry["password"] = password
                error("account password migration failed, kept in file",
                      account=entry.get("email", ""))
    return changed


# -- Public API ------------------------------------------------------------

def load_accounts():
    """Return the list of account dicts: {"provider", "email"}.

    Each dict also carries "has_password" (True when a password is
    stored for it, Keychain or fallback). Passwords themselves are
    never in the returned dicts on macOS; use get_password().
    Legacy v0.2.0 files are migrated first (see above).
    """
    _ensure_dir()
    account_list = _read_file()
    if _migrate_legacy_passwords(account_list):
        _write_file(account_list)
    out = []
    for entry in account_list:
        email = _norm_email(entry.get("email", ""))
        provider = entry.get("provider", "")
        if not email or provider not in PROVIDERS:
            continue
        has = _keychain_get(email) is not None if _keychain_available() \
            else bool(entry.get("password"))
        out.append({"provider": provider, "email": email,
                    "has_password": bool(has)})
    return out


def save_accounts(account_list):
    """Write account metadata. Returns True on success.

    Callers pass metadata dicts (provider + email). Anything else
    in the dicts is dropped, so a password can never sneak back
    into the file on macOS through this function.
    """
    clean = [{"provider": a.get("provider"), "email": _norm_email(a.get("email", ""))}
             for a in (account_list or [])
             if _norm_email(a.get("email", "")) and a.get("provider") in PROVIDERS]
    ok = _write_file(clean)
    if ok:
        info("accounts saved", count=len(clean))
    return ok


def add_account(provider, email_address, password):
    """Add (or replace) one account. Provider is 'gmail' or 'icloud'.

    The metadata goes to accounts.json; the password goes to the
    Keychain on macOS, or to the same file (fallback) elsewhere.
    Returns True on success.
    """
    provider = (provider or "").strip().lower()
    email = _norm_email(email_address)
    if provider not in PROVIDERS or "@" not in email or not password:
        error("add_account rejected: bad provider, email or password",
              account=email)
        return False
    account_list = _read_file()
    account_list = [a for a in account_list
                    if _norm_email(a.get("email", "")) != email]
    entry = {"provider": provider, "email": email}
    if _keychain_available():
        account_list.append(entry)
        if not _write_file(account_list):
            return False
        if not _keychain_set(email, password):
            # Keychain failed: roll the metadata back out again so
            # the account is not left half-added with no password.
            _write_file([a for a in _read_file()
                         if _norm_email(a.get("email", "")) != email])
            return False
    else:
        warn("keychain unavailable, storing app password in accounts.json",
             account=email)
        entry["password"] = password
        account_list.append(entry)
        if not _write_file(account_list):
            return False
    info("account added", provider=provider, account=email)
    return True


def remove_account(email_address):
    """Remove one account from EVERY store, so it stays gone.

    Deletes the entry from accounts.json, deletes the Keychain
    entry, and deletes the account's signature. A relaunch after
    this shows an empty accounts list. Returns True when the
    account was removed (False when it was not there at all).
    Keychain failures are logged, not fatal: the file entry is
    still removed, so the account cannot come back on relaunch.
    """
    email = _norm_email(email_address)
    if not email:
        return False
    account_list = _read_file()
    kept = [a for a in account_list
            if _norm_email(a.get("email", "")) != email]
    existed = len(kept) != len(account_list)
    if existed:
        if not _write_file(kept):
            return False
    if _keychain_available():
        if not _keychain_delete(email):
            warn("keychain entry already gone or could not be deleted",
                 account=email)
    # Signatures are per-account data: remove them too.
    try:
        import signatures
        signatures.remove_signature(email)
    except Exception as exc:  # noqa: BLE001
        error("signature cleanup on account removal failed",
              account=email, error_type=type(exc).__name__)
    if existed:
        info("account removed", account=email)
    return existed


def set_password(email_address, new_password):
    """Replace the stored app password, without deleting the account.

    The account itself is untouched. Returns True on success, False
    when there is no such account or the new password cannot be
    stored.
    """
    email = _norm_email(email_address)
    if not email or not new_password:
        return False
    account_list = _read_file()
    entry = next((a for a in account_list
                  if _norm_email(a.get("email", "")) == email), None)
    if entry is None:
        error("set_password rejected: no such account", account=email)
        return False
    if _keychain_available():
        if not _keychain_set(email, new_password):
            return False
    else:
        entry["password"] = new_password
        if not _write_file(account_list):
            return False
    info("account password replaced", account=email)
    return True


def get_password(email_address):
    """Return the stored app password for an account, or None.

    Reads the Keychain on macOS, the accounts.json fallback
    elsewhere. Callers use this at connect/send time; the password
    is never kept in the account dicts.
    """
    email = _norm_email(email_address)
    if not email:
        return None
    if _keychain_available():
        return _keychain_get(email)
    for entry in _read_file():
        if _norm_email(entry.get("email", "")) == email:
            return entry.get("password") or None
    return None


def account_exists(email_address):
    """True when an account with this email is stored."""
    email = _norm_email(email_address)
    return any(_norm_email(a.get("email", "")) == email
               for a in _read_file())
