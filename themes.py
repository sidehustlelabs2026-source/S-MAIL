"""Smail themes — JSON theme files, stdlib only.

Built-in themes live in the project's ``themes/`` folder and ship with
the repo. User-added themes live in ``~/.smail/themes/`` — that folder
is outside the repo, so a user theme can never be committed, and it is
also covered by ``.gitignore`` (see the ``.smail/`` entry).

Each theme JSON defines these named colours (all ``#RRGGBB``):

    background, panel, list_background, reading_background,
    text, muted_text, accent,
    selected_background, selected_text,
    border, button_background, button_text

It may also name a photo background:

    "background_image": "my-photo.png",
    "background_image_position": "top"

``background_image`` is a file name resolved in this order: the folder
the theme file came from, then ``~/.smail/themes/``, then the built-in
``themes/`` folder; an absolute path is used as given. PNG and GIF load
directly with stock Tkinter (``tk.PhotoImage``). JPG/JPEG cannot be
decoded by stock Tkinter at all, so on macOS Smail converts the JPG to
a PNG with the system ``sips`` tool (present since long before High
Sierra) into ``~/.smail/themes/.cache/``; off macOS a JPG falls back
to the plain colour background with a warning logged. A missing,
oversize (>10 MB), or unreadable image always falls back to the plain
colour — never a crash, never a blank window.

A theme file may omit a field — the missing field falls back to the
Light default and a warning is logged. A file with malformed JSON, a
non-object top level, or an invalid colour value is rejected whole:
it is logged as an error and skipped, never allowed to crash the app.

The chosen theme name is persisted in ``~/.smail/settings.json``.
No theme file ever contains credentials; themes are colours and an
optional image file name only.
"""
import json
import platform
import re
import struct
import subprocess
from pathlib import Path

from logger import error, info, warn

BUILTIN_DIR = Path(__file__).resolve().parent / "themes"
USER_DIR = Path.home() / ".smail" / "themes"
SETTINGS_FILE = Path.home() / ".smail" / "settings.json"

DEFAULT_THEME_NAME = "Light"

FIELDS = (
    "background",
    "panel",
    "list_background",
    "reading_background",
    "text",
    "muted_text",
    "accent",
    "selected_background",
    "selected_text",
    "border",
    "button_background",
    "button_text",
)

# Light is the default and the fallback for any missing field.
DEFAULTS = {
    "name": "Light",
    "background": "#ffffff",
    "panel": "#f3f2f1",
    "list_background": "#ffffff",
    "reading_background": "#ffffff",
    "text": "#323130",
    "muted_text": "#605e5c",
    "accent": "#0078d4",
    "selected_background": "#c7e0f4",
    "selected_text": "#323130",
    "border": "#edebe9",
    "button_background": "#005a9e",
    "button_text": "#ffffff",
    "background_image": "",
    "background_image_position": "top",
}

# Photo backgrounds: stock Tkinter reads PNG/GIF; JPG needs sips on macOS.
MAX_IMAGE_BYTES = 10_000_000
IMAGE_EXTENSIONS = {".png", ".gif", ".jpg", ".jpeg"}
DIRECT_IMAGE_EXTENSIONS = {".png", ".gif"}

_HEX_RE = re.compile(r"^#[0-9a-fA-F]{6}$")
_HEX3_RE = re.compile(r"^#[0-9a-fA-F]{3}$")


def _is_hex_color(value):
    """True only for a #RRGGBB (or #RGB) string."""
    return isinstance(value, str) and bool(
        _HEX_RE.match(value) or _HEX3_RE.match(value))


def _normalize_hex(value):
    """Expand #RGB to #RRGGBB and lower-case it."""
    value = value.lower()
    if _HEX3_RE.match(value):
        return "#" + "".join(ch * 2 for ch in value[1:])
    return value


def _luminance(hex_color):
    """Relative luminance of a #RRGGBB colour, per WCAG."""
    r = int(hex_color[1:3], 16) / 255.0
    g = int(hex_color[3:5], 16) / 255.0
    b = int(hex_color[5:7], 16) / 255.0

    def channel(c):
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4

    return 0.2126 * channel(r) + 0.7152 * channel(g) + 0.0722 * channel(b)


def contrast_ratio(foreground, background):
    """WCAG contrast ratio between two #RRGGBB colours (>= 1.0)."""
    lum_fg = _luminance(_normalize_hex(foreground))
    lum_bg = _luminance(_normalize_hex(background))
    lighter = max(lum_fg, lum_bg)
    darker = min(lum_fg, lum_bg)
    return (lighter + 0.05) / (darker + 0.05)


def _validate_theme(data, source):
    """Validate one parsed theme dict. Returns a theme dict or None.

    Rejects (logs an error, returns None): non-dict data, a missing or
    non-string name, any present colour field that is not a hex colour.
    Missing colour fields fall back to the Light defaults (logged).
    """
    if not isinstance(data, dict):
        error("theme rejected: not an object", source=str(source))
        return None
    name = data.get("name")
    if not isinstance(name, str) or not name.strip():
        error("theme rejected: missing name", source=str(source))
        return None
    theme = dict(DEFAULTS)
    theme["name"] = name.strip()
    for field in FIELDS:
        if field not in data:
            warn("theme field missing, using Light default",
                 theme=theme["name"], field=field, source=str(source))
            continue
        value = data[field]
        if not _is_hex_color(value):
            error("theme rejected: invalid colour",
                  theme=theme["name"], field=field,
                  value=str(value)[:40], source=str(source))
            return None
        theme[field] = _normalize_hex(value)
    # Optional photo background. Only a plain file name (or an absolute
    # path) is accepted — ".." path traversal is rejected outright.
    image = data.get("background_image", "")
    if image is None:
        image = ""
    if not isinstance(image, str):
        error("theme rejected: background_image must be a file name",
              theme=theme["name"], source=str(source))
        return None
    if ".." in image.replace("\\", "/").split("/"):
        error("theme rejected: background_image must not contain ..",
              theme=theme["name"], source=str(source))
        return None
    theme["background_image"] = image.strip()
    position = data.get("background_image_position", "top")
    if not isinstance(position, str) or position.strip().lower() != "top":
        if isinstance(position, str) and position.strip():
            warn("background_image_position not supported, using top",
                 theme=theme["name"], position=position.strip()[:20])
        position = "top"
    theme["background_image_position"] = position.strip().lower()
    theme["_source_dir"] = str(Path(source).parent)
    return theme


def _read_theme_file(path):
    """Read and validate one theme JSON file. Returns a theme dict or None."""
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception as exc:  # noqa: BLE001 — bad JSON must not crash the app
        error("theme rejected: could not read or parse JSON",
              source=str(path), error_type=type(exc).__name__)
        return None
    return _validate_theme(data, path)


def ensure_user_themes_dir():
    """Create ~/.smail/themes/ if it is missing. Returns the path."""
    try:
        USER_DIR.mkdir(parents=True, exist_ok=True)
    except Exception as exc:  # noqa: BLE001
        error("could not create user themes folder",
              error_type=type(exc).__name__)
    return USER_DIR


def list_themes():
    """Return {name: Path} for every loadable theme.

    Built-in themes first; a user theme with the same name overrides
    the built-in one. Invalid files are skipped (and logged by the
    reader). A missing folder is handled, not an error.
    """
    found = {}
    for folder in (BUILTIN_DIR, USER_DIR):
        if not folder.is_dir():
            continue
        for path in sorted(folder.glob("*.json")):
            theme = _read_theme_file(path)
            if theme is not None:
                found[theme["name"]] = path
    if not found:
        warn("no theme files found, using built-in Light defaults")
    return found


def load_theme(name=None):
    """Load a theme by name. Falls back to Light if unknown or unset.

    ``name`` may be None (use the saved setting, else Light).
    Always returns a complete theme dict — never raises for a bad file.
    """
    if name is None:
        name = load_settings().get("theme") or DEFAULT_THEME_NAME
    available = list_themes()
    path = available.get(name)
    if path is None:
        if name != DEFAULT_THEME_NAME:
            warn("theme not found, falling back to Light", theme=name)
        return dict(DEFAULTS)
    theme = _read_theme_file(path)
    if theme is None:
        warn("theme file failed to load, falling back to Light", theme=name)
        return dict(DEFAULTS)
    return theme


def check_contrast(theme):
    """Return {pair: ratio} for the text pairs in a theme.

    Used by tests and by the loader's own sanity check; pairs are
    text/background, muted_text/background, selected_text/
    selected_background, button_text/button_background.
    """
    return {
        "text/background": contrast_ratio(theme["text"], theme["background"]),
        "muted_text/background": contrast_ratio(
            theme["muted_text"], theme["background"]),
        "selected_text/selected_background": contrast_ratio(
            theme["selected_text"], theme["selected_background"]),
        "button_text/button_background": contrast_ratio(
            theme["button_text"], theme["button_background"]),
    }


def validate_image_file(path):
    """Check an image file without Tkinter and without any dependency.

    Returns (ok, kind, width, height). kind is "png", "gif" or "jpeg".
    ok is False for a missing file, a file over 10 MB, an unknown
    extension, or magic bytes that do not match the extension.
    Dimensions are parsed from the PNG IHDR / GIF header; for JPEG
    they are None (parsing JPEG markers is not needed to load it).
    """
    path = Path(path)
    try:
        if not path.is_file():
            return (False, "", None, None)
        if path.stat().st_size > MAX_IMAGE_BYTES:
            return (False, "", None, None)
        ext = path.suffix.lower()
        if ext not in IMAGE_EXTENSIONS:
            return (False, "", None, None)
        with open(path, "rb") as f:
            head = f.read(33)
    except Exception as exc:  # noqa: BLE001
        error("validate_image_file failed", source=str(path),
              error_type=type(exc).__name__)
        return (False, "", None, None)
    if ext == ".png":
        if not head.startswith(b"\x89PNG\r\n\x1a\n") or len(head) < 24:
            return (False, "", None, None)
        width, height = struct.unpack(">II", head[16:24])
        return (True, "png", width, height)
    if ext == ".gif":
        if head[:6] not in (b"GIF87a", b"GIF89a") or len(head) < 10:
            return (False, "", None, None)
        width, height = struct.unpack("<HH", head[6:10])
        return (True, "gif", width, height)
    # .jpg / .jpeg — JPEG files start with the SOI marker.
    if head[:3] == b"\xff\xd8\xff":
        return (True, "jpeg", None, None)
    return (False, "", None, None)


def resolve_background_image(theme):
    """Resolve a theme's background_image to a Path, or None.

    Search order: the folder the theme file came from, then
    ~/.smail/themes/, then the built-in themes/ folder. An absolute
    path is used as given. Returns None when the theme names no image.
    """
    name = (theme or {}).get("background_image", "")
    if not name:
        return None
    candidate = Path(name)
    if candidate.is_absolute():
        return candidate if candidate.is_file() else None
    search_dirs = []
    source_dir = (theme or {}).get("_source_dir")
    if source_dir:
        search_dirs.append(Path(source_dir))
    search_dirs.append(USER_DIR)
    search_dirs.append(BUILTIN_DIR)
    for folder in search_dirs:
        found = folder / name
        if found.is_file():
            return found
    return None


def _convert_jpg_with_sips(src):
    """Convert a JPG to PNG with macOS `sips`. Returns the PNG path or None.

    macOS only (sips is a system tool, present on High Sierra). The
    converted file goes to ~/.smail/themes/.cache/ and is reused while
    it is newer than the source. Off macOS this always returns None.
    """
    if platform.system() != "Darwin":
        return None
    try:
        cache_dir = USER_DIR / ".cache"
        cache_dir.mkdir(parents=True, exist_ok=True)
        dest = cache_dir / (Path(src).stem + ".png")
        if dest.is_file() and dest.stat().st_mtime >= Path(src).stat().st_mtime:
            return dest
        result = subprocess.run(
            ["sips", "-s", "format", "png", str(src), "--out", str(dest)],
            capture_output=True, text=True, timeout=15)
        if result.returncode == 0 and dest.is_file():
            info("jpg background converted with sips", source=str(src))
            return dest
        warn("sips conversion failed, using plain colour background",
             source=str(src))
        return None
    except Exception as exc:  # noqa: BLE001
        warn("sips conversion failed, using plain colour background",
             source=str(src), error_type=type(exc).__name__)
        return None


def prepare_background_image(theme):
    """Return a loadable image Path for a theme, or None (colour fallback).

    PNG/GIF: returned as-is after validation. JPG/JPEG: converted with
    sips on macOS, otherwise None. Missing, oversize, or unreadable
    images log a warning and return None — the plain colour background
    is used instead.
    """
    path = resolve_background_image(theme)
    if path is None:
        if (theme or {}).get("background_image"):
            warn("background image not found, using plain colour",
                 image=str((theme or {}).get("background_image"))[:80])
        return None
    ok, kind, _w, _h = validate_image_file(path)
    if not ok:
        warn("background image invalid, using plain colour background",
             image=str(path))
        return None
    if kind in ("png", "gif"):
        return path
    # JPEG: stock Tkinter cannot decode it; convert on macOS only.
    converted = _convert_jpg_with_sips(path)
    if converted is None:
        warn("jpg background not usable here, using plain colour",
             image=str(path))
    return converted


def load_settings():
    """Return the settings dict from ~/.smail/settings.json ({} if none)."""
    if not SETTINGS_FILE.exists():
        return {}
    try:
        with open(SETTINGS_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except Exception as exc:  # noqa: BLE001
        error("load_settings failed", error_type=type(exc).__name__)
        return {}


def save_settings(settings):
    """Write settings to ~/.smail/settings.json (mode 0600). True on success."""
    try:
        SETTINGS_FILE.parent.mkdir(parents=True, exist_ok=True)
        with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
            json.dump(settings, f, indent=2)
        try:
            import os
            os.chmod(SETTINGS_FILE, 0o600)
        except Exception:
            pass
        return True
    except Exception as exc:  # noqa: BLE001
        error("save_settings failed", error_type=type(exc).__name__)
        return False


def set_current_theme(name):
    """Persist the chosen theme name. Returns the loaded theme dict."""
    settings = load_settings()
    settings["theme"] = name
    if not save_settings(settings):
        warn("theme choice could not be saved", theme=name)
    else:
        info("theme selected", theme=name)
    return load_theme(name)
