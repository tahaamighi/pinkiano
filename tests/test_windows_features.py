import ctypes
import sys
import tempfile
import types
import unittest
import uuid
from pathlib import Path
from unittest.mock import Mock
from unittest.mock import patch

from app.audio.engine import Sound
from app.core import settings as settings_module
from app.core import windows_startup
from app.core import single_instance as single_instance_module
from app.core.single_instance import SingleInstanceGuard
from app.core.settings import sanitize_settings
from app.main import main
from app.ui.main_window import MainWindow


class WindowsFeatureTests(unittest.TestCase):
    def test_single_instance_mutex_rejects_a_second_launch(self):
        mutex_handles = iter((101, 202))
        create_mutex = Mock(side_effect=lambda *_args: next(mutex_handles))
        kernel32 = types.SimpleNamespace(
            CreateMutexW=create_mutex,
            ReleaseMutex=Mock(return_value=True),
            CloseHandle=Mock(return_value=True),
        )
        with (
            patch("app.core.single_instance.sys.platform", "win32"),
            patch("app.core.single_instance.ctypes.WinDLL", return_value=kernel32, create=True),
            patch("app.core.single_instance.ctypes.set_last_error"),
            patch(
                "app.core.single_instance.ctypes.get_last_error",
                side_effect=(0, 183),
            ),
        ):
            first = SingleInstanceGuard()
            second = SingleInstanceGuard()
            self.assertTrue(first.acquire())
            self.assertFalse(second.acquire())
            first.release()

        kernel32.ReleaseMutex.assert_called_once_with(101)
        self.assertEqual(
            [call.args[0] for call in kernel32.CloseHandle.call_args_list], [202, 101]
        )

    def test_duplicate_startup_does_not_initialize_the_application(self):
        guard = types.SimpleNamespace(acquire=Mock(return_value=False), release=Mock())
        with (
            patch("app.main.SingleInstanceGuard", return_value=guard),
            patch("app.main._run_application") as run_application,
        ):
            self.assertEqual(main(), 0)
        run_application.assert_not_called()
        guard.release.assert_not_called()

    @unittest.skipUnless(sys.platform == "win32", "requires the Windows mutex API")
    def test_windows_mutex_releases_and_allows_a_later_instance(self):
        mutex_name = f"Global\\Pinkiano.Test.{uuid.uuid4().hex}"
        with patch.object(single_instance_module, "_WINDOWS_MUTEX_NAME", mutex_name):
            first = SingleInstanceGuard()
            second = SingleInstanceGuard()
            self.assertTrue(first.acquire())
            self.assertFalse(second.acquire())
            first.release()
            self.assertTrue(second.acquire())
            second.release()

    def test_non_windows_instance_lock_releases_for_next_launch(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            data_dir = Path(temp_dir)
            with (
                patch("app.core.single_instance.sys.platform", "linux"),
                patch("app.core.single_instance.DATA_DIR", data_dir),
                patch(
                    "app.core.single_instance.ensure_data_dir",
                    side_effect=lambda: data_dir.mkdir(parents=True, exist_ok=True),
                ),
            ):
                first = SingleInstanceGuard()
                second = SingleInstanceGuard()
                self.assertTrue(first.acquire())
                self.assertFalse(second.acquire())
                first.release()
                self.assertTrue(second.acquire())
                second.release()

    def test_windows_preferences_round_trip(self):
        source = sanitize_settings(
            {
                "start_with_windows": True,
                "minimize_to_tray": True,
                "audio_driver": "wasapi",
                "audio_device": "Speakers",
                "volume": 37,
                "reverb_on": True,
            }
        )
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "settings.json"
            with (
                patch.object(settings_module, "SETTINGS_FILE", path),
                patch.object(settings_module, "migrate_legacy_json", return_value=path),
            ):
                settings_module.save_settings(source)
                restored = settings_module.load_settings()

        self.assertTrue(restored["start_with_windows"])
        self.assertTrue(restored["minimize_to_tray"])
        self.assertEqual(restored["audio_driver"], "wasapi")
        self.assertEqual(restored["audio_device"], "Speakers")
        self.assertEqual(restored["volume"], 37)
        self.assertTrue(restored["reverb_on"])

    def test_audio_preference_is_only_active_for_exact_live_output(self):
        sound = Sound.__new__(Sound)
        sound.settings = {"audio_driver": "wasapi", "audio_device": "Speakers"}
        sound.active_audio_driver = "wasapi"
        sound.active_audio_device = "Speakers"
        self.assertTrue(sound.audio_preference_active())

        sound.active_audio_device = "System Default"
        self.assertFalse(sound.audio_preference_active())
        sound.synth = types.SimpleNamespace(audio_driver=object())
        self.assertTrue(sound.audio_output_running())
        sound.synth.audio_driver = None
        self.assertFalse(sound.audio_output_running())

    def test_display_wake_only_schedules_audio_recovery_when_display_turns_on(self):
        class Guid(ctypes.Structure):
            _fields_ = [
                ("data1", ctypes.c_uint32),
                ("data2", ctypes.c_uint16),
                ("data3", ctypes.c_uint16),
                ("data4", ctypes.c_ubyte * 8),
            ]

        class PowerSetting(ctypes.Structure):
            _fields_ = [
                ("guid", Guid),
                ("data_length", ctypes.c_uint32),
                ("data", ctypes.c_uint32),
            ]

        class Receiver:
            _display_power_state = None

            def __init__(self):
                self.delays = []

            def _schedule_audio_recovery(self, delay):
                self.delays.append(delay)

        setting = PowerSetting()
        setting.guid.data1 = 0x6FE69556
        setting.guid.data2 = 0x704A
        setting.guid.data3 = 0x47A0
        setting.guid.data4[:] = (0x8F, 0x24, 0xC2, 0x8D, 0x93, 0x6F, 0xDA, 0x47)
        setting.data_length = ctypes.sizeof(ctypes.c_uint32)
        receiver = Receiver()

        setting.data = 0
        MainWindow._handle_display_power_change(receiver, ctypes.addressof(setting))
        setting.data = 1
        MainWindow._handle_display_power_change(receiver, ctypes.addressof(setting))

        self.assertEqual(receiver.delays, [1000])

    def test_startup_registration_sets_and_removes_current_user_entry(self):
        state = {}

        class FakeKey:
            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return False

        def set_value(_key, name, _reserved, value_type, value):
            state[name] = (value_type, value)

        def delete_value(_key, name):
            if name not in state:
                raise FileNotFoundError(name)
            del state[name]

        fake_registry = types.SimpleNamespace(
            HKEY_CURRENT_USER=1,
            KEY_SET_VALUE=2,
            REG_SZ=3,
            CreateKeyEx=lambda *_args: FakeKey(),
            OpenKey=lambda *_args: FakeKey(),
            SetValueEx=set_value,
            DeleteValue=delete_value,
        )
        with patch.object(sys, "platform", "win32"), patch.dict(
            sys.modules, {"winreg": fake_registry}
        ):
            windows_startup.configure_windows_startup(True)
            self.assertIn(windows_startup.VALUE_NAME, state)
            self.assertIn("pinkiano.py", state[windows_startup.VALUE_NAME][1])
            windows_startup.configure_windows_startup(False)
            self.assertNotIn(windows_startup.VALUE_NAME, state)


if __name__ == "__main__":
    unittest.main()
