"""Smail error logger — HoverDock format, per Noah's standing rule.

Format: timestamp with milliseconds, version/build tag, level,
trigger=<what happened>, state=<key=value fields>.
Log file: ~/Documents/Smail/logs/smail.log (created if missing).
Logs ALL errors including startup and shutdown. An uncaught
exception anywhere in the app is caught by the excepthook installed
from main() and logged as an ERROR before the app dies.

Never log credentials, passwords, tokens, or message bodies.
The logger never raises: if the log file cannot be written, the
write is dropped silently so logging can never crash the app.
"""
import os
import sys
from datetime import datetime
from pathlib import Path

VERSION = "0.3.0"
BUILD = "smail-0.3.0"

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


def _redact_state(key, value):
    """Redact a state value when the key or the value names a credential.

    A bare token value ("abc123") carries no credential word itself,
    so the value check alone would let it through. The key check
    closes that gap: a field called "token" or "password" is
    redacted whatever it holds.
    """
    if any(bad in str(key).lower()
           for bad in ("password", "passwd", "token", "secret")):
        return "[REDACTED credential field]"
    return _redact(value)


def log(level, trigger, **state):
    """Write one log line. Level: INFO, WARN, ERROR."""
    try:
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
        state_str = " ".join(
            f"{k}={_redact_state(k, v)}" for k, v in state.items()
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


def startup():
    """Log an app start. Called first in main(), before the UI opens."""
    info("startup", version=VERSION, build=BUILD)


def shutdown(ok=True, error_type=None):
    """Log an app shutdown. Called from main() when the UI closes.

    ok=True is a clean exit. ok=False means the main loop raised;
    error_type names the exception. Either way the shutdown itself
    is logged, so a missing shutdown line in the log means the
    process was killed, not closed.
    """
    if ok:
        info("shutdown", version=VERSION)
    else:
        error("shutdown failed", version=VERSION, error_type=error_type or "?")


def install_excepthook():
    """Log uncaught exceptions, then hand them to the default hook.

    Installed once from main(). Without this, an exception during
    startup (before the window exists) would die silently with
    nothing in the log.
    """
    previous = sys.excepthook

    def _hook(exc_type, exc_value, exc_tb):
        try:
            error("uncaught exception",
                  error_type=exc_type.__name__ if exc_type else "?",
                  detail=str(exc_value)[:200])
        except Exception:
            pass
        previous(exc_type, exc_value, exc_tb)

    sys.excepthook = _hook
    return _hook
