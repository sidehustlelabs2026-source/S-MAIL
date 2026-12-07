"""Headless tests for Smail themes — no Tkinter, no real login.

Theme loading, validation, contrast, settings persistence, and photo
background fields (PNG/GIF/JPG resolution and validation) are all
testable without a window. PhotoImage creation itself lives in main.py
and is NOT covered here — it needs a Tk display.
"""
import base64
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import themes

# A 1x1 transparent PNG, base64-encoded.
PNG_1X1 = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8"
    "/x8AAwMCAO+ip1sAAAAASUVORK5CYII=")
# A 1x1 GIF89a.
GIF_1X1 = base64.b64decode("R0lGODlhAQABAIAAAP///wAAACH5BAEAAAAALAAAAAABAAEAAAICRAEAOw==")


def _write_theme(folder, filename, data):
    path = Path(folder) / filename
    with open(path, "w", encoding="utf-8") as f:
        if isinstance(data, str):
            f.write(data)
        else:
            json.dump(data, f)
    return path


class TestBuiltinThemes(unittest.TestCase):
    def test_builtin_themes_load(self):
        names = themes.list_themes()
        for expected in ("Light", "Dark", "Blue"):
            self.assertIn(expected, names, f"missing built-in theme {expected}")

    def test_builtin_themes_have_all_fields(self):
        for name in ("Light", "Dark", "Blue"):
            theme = themes.load_theme(name)
            self.assertEqual(theme["name"], name)
            for field in themes.FIELDS:
                self.assertIn(field, theme)
                self.assertTrue(themes._is_hex_color(theme[field]), field)

    def test_builtin_contrast(self):
        # WCAG AA: every text pair must be at least 4.5:1.
        for name in ("Light", "Dark", "Blue"):
            theme = themes.load_theme(name)
            ratios = themes.check_contrast(theme)
            for pair, ratio in ratios.items():
                self.assertGreaterEqual(
                    ratio, 4.5, f"{name} {pair} is {ratio:.2f}:1")

    def test_unknown_theme_falls_back_to_light(self):
        theme = themes.load_theme("No Such Theme")
        self.assertEqual(theme["name"], "Light")


class TestThemeValidation(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.user_dir = Path(self.tmp.name) / "user"
        self.builtin_dir = Path(self.tmp.name) / "builtin"
        self.user_dir.mkdir()
        self.builtin_dir.mkdir()
        self._orig_user = themes.USER_DIR
        self._orig_builtin = themes.BUILTIN_DIR
        self._orig_settings = themes.SETTINGS_FILE
        themes.USER_DIR = self.user_dir
        themes.BUILTIN_DIR = self.builtin_dir
        themes.SETTINGS_FILE = Path(self.tmp.name) / "settings.json"

    def tearDown(self):
        themes.USER_DIR = self._orig_user
        themes.BUILTIN_DIR = self._orig_builtin
        themes.SETTINGS_FILE = self._orig_settings
        self.tmp.cleanup()

    def test_invalid_json_rejected(self):
        _write_theme(self.user_dir, "bad.json", "{not json")
        self.assertEqual(themes.list_themes(), {})

    def test_invalid_colour_rejected(self):
        _write_theme(self.user_dir, "bad.json",
                     {"name": "Bad", "text": "not-a-colour"})
        self.assertEqual(themes.list_themes(), {})

    def test_missing_folder_handled(self):
        themes.USER_DIR = Path(self.tmp.name) / "does-not-exist"
        themes.BUILTIN_DIR = Path(self.tmp.name) / "also-missing"
        self.assertEqual(themes.list_themes(), {})
        self.assertEqual(themes.load_theme("Light")["name"], "Light")

    def test_missing_field_falls_back_to_default(self):
        _write_theme(self.user_dir, "partial.json",
                     {"name": "Partial", "text": "#111111"})
        theme = themes.load_theme("Partial")
        self.assertEqual(theme["text"], "#111111")
        self.assertEqual(theme["background"], themes.DEFAULTS["background"])

    def test_user_theme_overrides_builtin(self):
        _write_theme(self.builtin_dir, "custom.json",
                     {"name": "Custom", "text": "#111111"})
        _write_theme(self.user_dir, "custom.json",
                     {"name": "Custom", "text": "#222222"})
        theme = themes.load_theme("Custom")
        self.assertEqual(theme["text"], "#222222")

    def test_settings_roundtrip(self):
        self.assertTrue(themes.save_settings({"theme": "Dark"}))
        self.assertEqual(themes.load_settings().get("theme"), "Dark")
        _write_theme(self.builtin_dir, "dark.json",
                     {"name": "Dark", "text": "#eeeeee"})
        theme = themes.set_current_theme("Dark")
        self.assertEqual(theme["name"], "Dark")
        self.assertEqual(themes.load_settings().get("theme"), "Dark")


class TestPhotoBackgrounds(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.user_dir = Path(self.tmp.name) / "user"
        self.builtin_dir = Path(self.tmp.name) / "builtin"
        self.user_dir.mkdir()
        self.builtin_dir.mkdir()
        self._orig_user = themes.USER_DIR
        self._orig_builtin = themes.BUILTIN_DIR
        self._orig_settings = themes.SETTINGS_FILE
        themes.USER_DIR = self.user_dir
        themes.BUILTIN_DIR = self.builtin_dir
        themes.SETTINGS_FILE = Path(self.tmp.name) / "settings.json"

    def tearDown(self):
        themes.USER_DIR = self._orig_user
        themes.BUILTIN_DIR = self._orig_builtin
        themes.SETTINGS_FILE = self._orig_settings
        self.tmp.cleanup()

    def _theme_with_image(self, image_name):
        _write_theme(self.user_dir, "photo.json",
                     {"name": "Photo", "background_image": image_name})
        return themes.load_theme("Photo")

    def test_png_resolves_and_validates(self):
        (self.user_dir / "bg.png").write_bytes(PNG_1X1)
        theme = self._theme_with_image("bg.png")
        self.assertEqual(theme["background_image"], "bg.png")
        path = themes.resolve_background_image(theme)
        self.assertIsNotNone(path)
        ok, kind, width, height = themes.validate_image_file(path)
        self.assertTrue(ok)
        self.assertEqual(kind, "png")
        self.assertEqual((width, height), (1, 1))
        self.assertEqual(themes.prepare_background_image(theme), path)

    def test_gif_resolves_and_validates(self):
        (self.user_dir / "bg.gif").write_bytes(GIF_1X1)
        theme = self._theme_with_image("bg.gif")
        path = themes.prepare_background_image(theme)
        self.assertIsNotNone(path)
        ok, kind, _, _ = themes.validate_image_file(path)
        self.assertTrue(ok)
        self.assertEqual(kind, "gif")

    def test_missing_image_falls_back_to_colour(self):
        theme = self._theme_with_image("gone.png")
        self.assertIsNone(themes.resolve_background_image(theme))
        self.assertIsNone(themes.prepare_background_image(theme))
        self.assertEqual(theme["background"], themes.DEFAULTS["background"])

    def test_corrupt_image_rejected(self):
        (self.user_dir / "bg.png").write_bytes(b"this is not a png")
        theme = self._theme_with_image("bg.png")
        self.assertIsNone(themes.prepare_background_image(theme))

    def test_jpg_falls_back_off_macos(self):
        # A minimal JPEG (SOI marker only) — stock Tkinter cannot decode
        # it, and sips exists on macOS only, so off macOS this must fall
        # back to the plain colour instead of crashing.
        (self.user_dir / "bg.jpg").write_bytes(b"\xff\xd8\xff\xe0" + b"\x00" * 20)
        theme = self._theme_with_image("bg.jpg")
        ok, kind, _, _ = themes.validate_image_file(
            themes.resolve_background_image(theme))
        self.assertTrue(ok)
        self.assertEqual(kind, "jpeg")
        import platform
        if platform.system() != "Darwin":
            self.assertIsNone(themes.prepare_background_image(theme))

    def test_path_traversal_rejected(self):
        _write_theme(self.user_dir, "evil.json",
                     {"name": "Evil", "background_image": "../secret.png"})
        self.assertEqual(themes.list_themes(), {})

    def test_builtin_theme_without_image(self):
        theme = themes.load_theme("Light")
        self.assertEqual(theme["background_image"], "")
        self.assertIsNone(themes.prepare_background_image(theme))


if __name__ == "__main__":
    unittest.main()
