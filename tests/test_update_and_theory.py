import hashlib
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from threading import Event
from unittest.mock import patch

from app.core.settings import sanitize_settings
from app.core import settings as settings_module
from app.core.updater import (
    UpdateCancelled,
    _release_info,
    download_release_asset,
    fetch_latest_release,
    IncompatibleReleaseError,
    is_newer_version,
    schedule_exe_replacement,
)
from app.theory.scales import (
    CIRCLE_KEYS,
    ROOT_NOTES,
    SCALES,
    circle_selection,
    pitch_class,
    scale_note_names,
)


class UpdateAndTheoryTests(unittest.TestCase):
    def test_overlay_preferences_are_validated_and_persisted(self):
        legacy_settings = sanitize_settings({})
        self.assertFalse(legacy_settings["chord_overlay_position_locked"])
        self.assertEqual(legacy_settings["chord_overlay_color_theme"], "custom")
        settings = sanitize_settings(
            {
                "chord_overlay_enabled": True,
                "chord_overlay_size": "large",
                "chord_overlay_font_size": 90,
                "chord_overlay_background": "not-a-color",
                "chord_overlay_text": "#123ABC",
                "chord_overlay_style": "transparent",
                "chord_overlay_color_theme": "rose",
                "chord_overlay_opacity": 5,
                "chord_overlay_always_on_top": False,
                "chord_overlay_position_locked": True,
                "chord_overlay_x": 40000,
                "chord_overlay_y": -50,
                "update_skipped_version": "  2.1.0  ",
            }
        )

        self.assertTrue(settings["chord_overlay_enabled"])
        self.assertEqual(settings["chord_overlay_size"], "large")
        self.assertEqual(settings["chord_overlay_font_size"], 36)
        self.assertEqual(settings["chord_overlay_background"], "#171A1F")
        self.assertEqual(settings["chord_overlay_text"], "#123ABC")
        self.assertEqual(settings["chord_overlay_style"], "transparent")
        self.assertEqual(settings["chord_overlay_color_theme"], "rose")
        self.assertEqual(settings["chord_overlay_opacity"], 20)
        self.assertFalse(settings["chord_overlay_always_on_top"])
        self.assertTrue(settings["chord_overlay_position_locked"])
        self.assertNotIn("chord_overlay_show_separator", settings)
        self.assertEqual(settings["chord_overlay_x"], 32767)
        self.assertEqual(settings["chord_overlay_y"], -50)
        self.assertEqual(settings["update_skipped_version"], "2.1.0")
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "settings.json"
            with (
                patch.object(settings_module, "SETTINGS_FILE", path),
                patch.object(settings_module, "migrate_legacy_json", return_value=path),
            ):
                settings_module.save_settings(settings)
                restored = settings_module.load_settings()
        self.assertEqual(restored["chord_overlay_size"], "large")
        self.assertEqual(restored["chord_overlay_x"], 32767)
        self.assertEqual(restored["chord_overlay_y"], -50)
        self.assertTrue(restored["chord_overlay_position_locked"])
        self.assertEqual(restored["chord_overlay_color_theme"], "rose")
        self.assertEqual(restored["update_skipped_version"], "2.1.0")

    def test_semver_comparison_includes_prerelease_order(self):
        self.assertTrue(is_newer_version("v2.1.0", "2.0.9"))
        self.assertTrue(is_newer_version("2.0.0", "2.0.0-rc.1"))
        self.assertFalse(is_newer_version("2.0.0-beta.2", "2.0.0-beta.10"))
        self.assertFalse(is_newer_version("not-semver", "2.0.0"))

    def test_release_requires_matching_asset_and_sha256_digest(self):
        digest = "a" * 64
        release = {
            "tag_name": "v2.1.0",
            "html_url": "https://example.test/release",
            "assets": [
                {
                    "name": "Pinkiano-Portable.exe",
                    "browser_download_url": "https://example.test/portable.exe",
                    "digest": f"sha256:{digest}",
                },
                {
                    "name": "Pinkiano.exe",
                    "browser_download_url": "https://example.test/pinkiano.exe",
                },
            ],
        }

        info = _release_info(release, "pinkiano-portable.exe")
        self.assertIsNotNone(info)
        self.assertEqual(info.asset_sha256, digest)
        self.assertEqual(_release_info(release, "pinkiano.exe"), None)

    def test_download_verifies_digest_and_removes_cancelled_partial_file(self):
        payload = b"validated updater package"
        digest = hashlib.sha256(payload).hexdigest()
        with self.assertRaisesRegex(ValueError, "HTTPS"):
            download_release_asset(
                "http://example.test/update.exe",
                Path("unused.exe"),
                expected_sha256=digest,
            )

        class FakeResponse(io.BytesIO):
            headers = {"Content-Length": str(len(payload))}

            def __enter__(self):
                return self

            def __exit__(self, *_args):
                self.close()

        with tempfile.TemporaryDirectory() as temp_dir:
            dest = Path(temp_dir) / "update.exe"
            with patch(
                "app.core.updater.urllib.request.urlopen",
                return_value=FakeResponse(payload),
            ):
                self.assertEqual(
                    download_release_asset(
                        "https://example.test/update.exe",
                        dest,
                        expected_sha256=digest,
                    ),
                    dest,
                )
            self.assertEqual(dest.read_bytes(), payload)

            partial = Path(temp_dir) / "cancelled.exe"
            cancel = Event()
            cancel.set()
            with patch(
                "app.core.updater.urllib.request.urlopen",
                return_value=FakeResponse(payload),
            ):
                with self.assertRaises(UpdateCancelled):
                    download_release_asset(
                        "https://example.test/update.exe",
                        partial,
                        cancel_event=cancel,
                        expected_sha256=digest,
                    )
            self.assertFalse(partial.exists())
            self.assertFalse(partial.with_name(partial.name + ".part").exists())

            invalid = Path(temp_dir) / "invalid.exe"
            with patch(
                "app.core.updater.urllib.request.urlopen",
                return_value=FakeResponse(payload),
            ):
                with self.assertRaisesRegex(ValueError, "SHA-256 verification"):
                    download_release_asset(
                        "https://example.test/update.exe",
                        invalid,
                        expected_sha256="0" * 64,
                    )
            self.assertFalse(invalid.exists())

    def test_release_check_skips_incompatible_assets_and_requires_windows_x64(self):
        digest = hashlib.sha256(b"package").hexdigest()
        releases = [
            {
                "tag_name": "v2.2.0",
                "assets": [
                    {
                        "name": "Pinkiano.exe",
                        "browser_download_url": "https://example.test/no-digest.exe",
                    }
                ],
            },
            {
                "tag_name": "v2.1.0",
                "body": "verified release",
                "assets": [
                    {
                        "name": "Pinkiano.exe",
                        "browser_download_url": "https://example.test/verified.exe",
                        "digest": f"sha256:{digest}",
                    }
                ],
            },
        ]

        class FakeResponse(io.BytesIO):
            def __enter__(self):
                return self

            def __exit__(self, *_args):
                self.close()

        with (
            patch("app.core.updater.platform.system", return_value="Windows"),
            patch("app.core.updater.platform.machine", return_value="AMD64"),
            patch(
                "app.core.updater.urllib.request.urlopen",
                return_value=FakeResponse(json.dumps(releases).encode()),
            ),
        ):
            info = fetch_latest_release()
        self.assertEqual(info.version, "2.1.0")
        self.assertEqual(info.notes, "verified release")

        with patch("app.core.updater.platform.system", return_value="Linux"):
            with self.assertRaises(IncompatibleReleaseError):
                fetch_latest_release()

    def test_replacement_helper_contains_backup_and_rollback_steps(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            current = Path(temp_dir) / "Pinkiano-Portable.exe"
            staged = Path(temp_dir) / "download.exe"
            current.write_bytes(b"old")
            package = b"new"
            staged.write_bytes(package)
            with (
                patch.object(sys, "platform", "win32"),
                patch.object(sys, "frozen", True, create=True),
                patch.object(sys, "executable", str(current)),
                patch("app.core.updater.tempfile.gettempdir", return_value=temp_dir),
                patch("app.core.updater.subprocess.Popen") as popen,
            ):
                self.assertTrue(
                    schedule_exe_replacement(
                        staged, "2.1.0", hashlib.sha256(package).hexdigest()
                    )
                )
            helper = Path(temp_dir) / f"pinkiano_update_{os.getpid()}.bat"
            script = helper.read_text(encoding="utf-8")
            self.assertIn("Pinkiano-Portable.exe.previous", script)
            self.assertIn(":rollback", script)
            self.assertIn("Pinkiano-Portable.exe.update-status", script)
            popen.assert_called_once()

    def test_all_scale_spellings_match_their_chromatic_intervals(self):
        self.assertEqual(len({pitch_class(root) for root in ROOT_NOTES}), 12)
        for root in ROOT_NOTES:
            root_pc = pitch_class(root)
            for scale in SCALES:
                with self.subTest(root=root, scale=scale.name):
                    names = scale_note_names(root, scale)
                    self.assertEqual(len(names), len(scale.intervals))
                    self.assertEqual(
                        [pitch_class(name) for name in names],
                        [(root_pc + interval) % 12 for interval in scale.intervals],
                    )

    def test_enharmonic_major_spelling_and_circle_relationships(self):
        major = next(scale for scale in SCALES if scale.name == "Major (Ionian)")
        self.assertEqual(
            scale_note_names("C#", major),
            ("C#", "D#", "E#", "F#", "G#", "A#", "B#"),
        )
        self.assertEqual(
            scale_note_names("Db", major),
            ("Db", "Eb", "F", "Gb", "Ab", "Bb", "C"),
        )
        self.assertEqual(len({pitch_class(key.major) for key in CIRCLE_KEYS}), 12)
        for key in CIRCLE_KEYS:
            self.assertEqual(
                (pitch_class(key.relative_minor) - pitch_class(key.major)) % 12,
                9,
            )
        self.assertEqual(
            [(key.sharps, key.flats) for key in CIRCLE_KEYS],
            [
                (0, 0), (1, 0), (2, 0), (3, 0), (4, 0), (5, 0),
                (0, 6), (0, 5), (0, 4), (0, 3), (0, 2), (0, 1),
            ],
        )
        self.assertEqual(circle_selection("C", False), (0, False))
        self.assertEqual(circle_selection("A", True), (0, True))


if __name__ == "__main__":
    unittest.main()
