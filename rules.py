"""Smail rules / filters — local only, stdlib only.

Rules live in ~/.smail/rules.json (no credentials in it). A rule moves
mail that matches it to a folder, first matching rule wins. Rules run
on refresh, in INBOX only, for unread mail — and only when the rule is
enabled. Matching is pure (no network) and headlessly testable.

Rule shape:
    {"id": "a1b2c3d4", "name": "Newsletters", "enabled": true,
     "sender_contains": "newsletter@", "subject_contains": "",
     "move_to": "Archive"}
At least one of sender_contains / subject_contains must be set, and
move_to is required.
"""
import json
import os
import uuid
from pathlib import Path

from logger import error, info

RULES_FILE = Path.home() / ".smail" / "rules.json"
MAX_RULES = 20


def load_rules():
    """Return the list of rule dicts ([] when none / unreadable)."""
    if not RULES_FILE.exists():
        return []
    try:
        with open(RULES_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, list) else []
    except Exception as exc:  # noqa: BLE001
        error("load_rules failed", error_type=type(exc).__name__)
        return []


def save_rules(rules):
    """Write rules (bounded to MAX_RULES). Returns True on success."""
    rules = list(rules or [])[:MAX_RULES]
    try:
        RULES_FILE.parent.mkdir(parents=True, exist_ok=True)
        with open(RULES_FILE, "w", encoding="utf-8") as f:
            json.dump(rules, f, indent=2)
        try:
            os.chmod(RULES_FILE, 0o600)
        except Exception:
            pass
        return True
    except Exception as exc:  # noqa: BLE001
        error("save_rules failed", error_type=type(exc).__name__)
        return False


def add_rule(name, sender_contains="", subject_contains="", move_to=""):
    """Validate and add one rule. Returns the rule dict, or None if invalid."""
    name = (name or "").strip() or "Untitled rule"
    sender_contains = (sender_contains or "").strip().lower()
    subject_contains = (subject_contains or "").strip().lower()
    move_to = (move_to or "").strip()
    if not sender_contains and not subject_contains:
        error("rule rejected: no condition")
        return None
    if not move_to:
        error("rule rejected: no destination folder")
        return None
    rules = load_rules()
    rule = {
        "id": uuid.uuid4().hex[:8],
        "name": name,
        "enabled": True,
        "sender_contains": sender_contains,
        "subject_contains": subject_contains,
        "move_to": move_to,
    }
    rules.append(rule)
    if not save_rules(rules):
        return None
    info("rule added", name=name, move_to=move_to)
    return rule


def remove_rule(rule_id):
    """Remove a rule by id. Returns True when something was removed."""
    rules = [r for r in load_rules() if r.get("id") != rule_id]
    return save_rules(rules)


def set_rule_enabled(rule_id, enabled):
    """Enable or disable one rule. Returns True on success."""
    rules = load_rules()
    changed = False
    for rule in rules:
        if rule.get("id") == rule_id:
            rule["enabled"] = bool(enabled)
            changed = True
    if not changed:
        return False
    return save_rules(rules)


def rule_matches(rule, message):
    """True when an enabled rule matches one message. Pure function."""
    if not rule.get("enabled", True):
        return False
    sender = (rule.get("sender_contains") or "").lower()
    subject = (rule.get("subject_contains") or "").lower()
    if sender and sender not in str(message.get("from", "")).lower():
        return False
    if subject and subject not in str(message.get("subject", "")).lower():
        return False
    return bool(sender or subject)


def apply_rules(messages, rules):
    """Return {uid: destination folder} for matching messages.

    First matching rule wins per message. Pure function — the caller
    performs the actual IMAP moves.
    """
    out = {}
    for message in messages or []:
        uid = message.get("uid")
        if not uid:
            continue
        for rule in rules or []:
            if rule_matches(rule, message):
                out[uid] = rule.get("move_to")
                break
    return out
