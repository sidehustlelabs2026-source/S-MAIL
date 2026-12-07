"""Smail error logger — HoverDock format, per Noah's standing rule.

Format: timestamp with milliseconds, version/build tag, level,
trigger=<what happened>, state=<key=value fields>.
Log file: ~/Documents/Smail/logs/smail.log (created if missing).
Logs ALL errors including startup and shutdown.
Never log credentials, passwords, tokens, or message bodies.
"""
import os
from datetime import datetime
from pathlib import Path

VERSION = "0.2.0"
BUILD = "smail-0.2.0"

LOG_DIR = Path.home() / "Documents" / "Smail" / "logs"
LOG_FILE = LOG_DIR / "smail.log"


def _redact(text):
    """Strip anything that looks like a credential before it reaches the log."""
    if text is None:
        return ""
    s = str(text)
    for bad in ("password", "passwd", "token", "app password", "app-specific"):
        if bad in s.lower():
            return "[REDACTED credential field]"
    return s


def log(level, trigger, **state):
    """Write one log line. Level: INFO, WARN, ERROR."""
    try:
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
        state_str = " ".join(
            f"{k}={_redact(v)}" for k, v in state.items()
        )
        line = f"{ts} [{BUILD}] {level} trigger={_redact(trigger)} {state_str}\n"
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(line)
    except Exception:
        # Logger must never crash the app.
        pass


def info(trigger, **state):
    log("INFO", trigger, **state)


def warn(trigger, **state):
    log("WARN", trigger, **state)


def error(trigger, **state):
    log("ERROR", trigger, **state)
