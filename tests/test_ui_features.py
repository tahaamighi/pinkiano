import os
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QSpinBox,
    QSystemTrayIcon,
    QWidget,
)
from unittest.mock import patch

from app.core.i18n import THEMES
from app.core.settings import sanitize_settings
from app.theory.scales import circle_selection
from app.theory.reference import CircleOfFifthsWidget
from app.theory.ui import MusicTheoryView
from app.ui.chord_overlay import ChordOverlay
from app.ui.dialogs import SettingsDialog
from app.ui.main_window import MainWindow
from app.ui.piano import PianoWidget


class UiFeatureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_chord_overlay_updates_in_place_for_multiple_notes(self):
        settings = sanitize_settings({"chord_overlay_enabled": True})
        host_window = QWidget()
        host_window.show()
        overlay = ChordOverlay(settings)
        overlay.set_notes({60, 64, 67})

        self.assertEqual(overlay.chord_label.text(), "C")
        self.assertEqual(overlay.notes_label.text(), "C4 · E4 · G4")
        self.assertFalse(overlay.isVisible())
        overlay.set_tray_mode(True)
        self.assertTrue(overlay.isVisible())
        host_window.hide()
        self.assertTrue(overlay.isVisible())
        geometry_before = overlay.size()

        overlay.set_notes({60, 61, 64, 67})
        self.assertFalse(overlay.isVisible())
        self.assertEqual(overlay.chord_label.text(), "")
        self.assertEqual(overlay.notes_label.text(), "")
        self.assertEqual(overlay.size(), geometry_before)
        overlay.close()
        host_window.close()

    def test_chord_overlay_hides_without_notes_and_respects_position_lock(self):
        settings = sanitize_settings(
            {
                "chord_overlay_enabled": True,
                "chord_overlay_position_locked": True,
            }
        )
        overlay = ChordOverlay(settings)
        self.assertFalse(overlay.isVisible())
        self.assertEqual(overlay.chord_label.text(), "")
        self.assertFalse(hasattr(overlay, "position_lock_button"))
        overlay.set_notes({60})
        self.assertFalse(overlay.isVisible())
        self.assertEqual(overlay.chord_label.text(), "")
        overlay.set_notes({60, 64, 67})
        overlay.set_tray_mode(True)
        self.assertTrue(overlay.isVisible())

        def mouse_event(event_type, button, buttons, position):
            return QMouseEvent(
                event_type,
                QPointF(40, 50),
                position,
                button,
                buttons,
                Qt.NoModifier,
            )

        overlay.mousePressEvent(
            mouse_event(
                QEvent.MouseButtonPress,
                Qt.LeftButton,
                Qt.LeftButton,
                QPointF(120, 120),
            )
        )
        self.assertIsNone(overlay._drag_offset)

        settings["chord_overlay_position_locked"] = False
        overlay.update_settings()
        self.assertFalse(settings["chord_overlay_position_locked"])
        position_updates = []
        overlay.position_changed.connect(
            lambda x, y: position_updates.append((x, y))
        )
        start = overlay.pos()
        press = QPointF(start.x() + 40, start.y() + 50)
        overlay.mousePressEvent(
            mouse_event(
                QEvent.MouseButtonPress, Qt.LeftButton, Qt.LeftButton, press
            )
        )
        overlay.mouseMoveEvent(
            mouse_event(
                QEvent.MouseMove,
                Qt.NoButton,
                Qt.LeftButton,
                press + QPointF(-20, -10),
            )
        )
        overlay.mouseReleaseEvent(
            mouse_event(
                QEvent.MouseButtonRelease,
                Qt.LeftButton,
                Qt.NoButton,
                press + QPointF(-20, -10),
            )
        )
        self.assertEqual(overlay.pos(), start + QPoint(-20, -10))
        self.assertEqual(position_updates[-1], (overlay.x(), overlay.y()))

        settings["chord_overlay_position_locked"] = True
        overlay.update_settings()
        locked_position = overlay.pos()
        overlay.mousePressEvent(
            mouse_event(
                QEvent.MouseButtonPress,
                Qt.LeftButton,
                Qt.LeftButton,
                QPointF(locked_position.x() + 40, locked_position.y() + 50),
            )
        )
        self.assertIsNone(overlay._drag_offset)
        self.assertEqual(overlay.pos(), locked_position)

        overlay.set_notes(())
        self.assertFalse(overlay.isVisible())
        self.assertEqual(overlay.chord_label.text(), "")
        self.assertEqual(overlay.notes_label.text(), "")
        overlay.close()

    def test_floating_display_settings_are_in_their_own_tab(self):
        class FakeSound:
            presets = []
            current_soundfont = Path("soundfonts/DEFAULT.sf3")

            def audio_drivers(self):
                return []

            def audio_devices(self, _driver):
                return []

            def restart_audio(self):
                pass

        settings = sanitize_settings({"chord_overlay_enabled": True})
        parent = QWidget()
        overlay = ChordOverlay(settings)
        overlay.set_notes({60, 64, 67})
        overlay.set_tray_mode(True)
        parent._chord_overlay = overlay
        sound = FakeSound()
        sound.settings = settings

        def apply(key, value):
            settings[key] = value
            overlay.update_settings()

        no_op = lambda *_args: None
        with patch("app.core.paths.scan_soundfont_presets", return_value=[]):
            dialog = SettingsDialog(
                parent,
                sound,
                apply,
                no_op,
                no_op,
                no_op,
                no_op,
                no_op,
                no_op,
                no_op,
            )

        tab_names = [
            dialog._tabs.tabText(index) for index in range(dialog._tabs.count())
        ]
        overlay_index = tab_names.index("Floating Chord Display")
        ui_settings = {
            widget.text()
            for widget in dialog._tab_inners[0].findChildren(QCheckBox)
        }
        overlay_settings = {
            widget.text()
            for widget in dialog._tab_inners[overlay_index].findChildren(QCheckBox)
        }
        self.assertNotIn("Enable chord overlay", ui_settings)
        self.assertTrue(
            {
                "Enable chord overlay",
                "Lock position",
            }.issubset(overlay_settings)
        )
        self.assertNotIn("Show Separator Line", overlay_settings)

        color_theme = dialog.findChild(QComboBox, "chordOverlayColorTheme")
        color_theme.setCurrentIndex(color_theme.findData("rose"))
        self.assertEqual(settings["chord_overlay_color_theme"], "rose")
        self.assertEqual(settings["chord_overlay_background"], "#38182B")
        self.assertEqual(settings["chord_overlay_text"], "#FFE6F2")

        x_position = dialog.findChild(QSpinBox, "chordOverlayPositionX")
        target_x = overlay.x() - 15
        x_position.setValue(target_x)
        self.assertEqual(settings["chord_overlay_x"], target_x)
        self.assertEqual(overlay.x(), target_x)
        dialog.close()
        overlay.close()
        parent.close()

    def test_existing_piano_note_events_drive_overlay_chord_detection(self):
        class FakeSound:
            settings = sanitize_settings({})

            def __init__(self):
                self.note_events = []
                self.on_midi = None
                self.on_sustain = None

            def note_on(self, note, source="pc"):
                self.note_events.append(("on", note, source))

            def note_off(self, note, source="pc"):
                self.note_events.append(("off", note, source))

            def sustain(self, _down):
                pass

        sound = FakeSound()
        piano = PianoWidget(sound)
        overlay = ChordOverlay(
            sanitize_settings({"chord_overlay_enabled": True})
        )
        overlay.set_tray_mode(True)
        piano.notes_changed.connect(overlay.set_notes)

        piano._press(60)
        piano._press(64)
        piano._press(67)
        self.assertEqual(overlay.chord_label.text(), "C")
        self.assertEqual(overlay.notes_label.text(), "C4 · E4 · G4")

        piano._release(60)
        self.assertFalse(overlay.isVisible())
        self.assertEqual(overlay.chord_label.text(), "")
        self.assertIn(("off", 60, "pc"), sound.note_events)
        piano.close()
        overlay.close()

    def test_tray_hide_keeps_parentless_chord_overlay_visible(self):
        overlay = ChordOverlay(sanitize_settings({"chord_overlay_enabled": True}))
        overlay.set_notes({60, 64, 67})

        class FakeTray:
            shown = False

            def show(self):
                self.shown = True

        class FakeWindow:
            settings = {"minimize_to_tray": True}
            _tray_icon = FakeTray()
            hidden = False
            _in_tray = False
            _chord_overlay = overlay

            def hide(self):
                self.hidden = True

            def showNormal(self):
                self.hidden = False

            def raise_(self):
                pass

            def activateWindow(self):
                pass

        window = FakeWindow()
        with (
            patch("app.ui.main_window.sys.platform", "win32"),
            patch.object(QSystemTrayIcon, "isSystemTrayAvailable", return_value=True),
        ):
            self.assertTrue(MainWindow._hide_to_tray(window))

        self.assertTrue(window.hidden)
        self.assertTrue(window._tray_icon.shown)
        self.assertTrue(window._in_tray)
        self.assertTrue(overlay.isVisible())
        MainWindow._restore_from_tray(window)
        self.assertFalse(window._in_tray)
        self.assertFalse(overlay.isVisible())
        overlay.close()

    def test_theory_tabs_synchronize_circle_and_scale_root(self):
        settings = sanitize_settings({})
        view = MusicTheoryView(
            settings=settings,
            themes=THEMES,
            on_back=lambda: None,
            on_highlight_notes=lambda *_args: None,
            on_play_example=lambda *_args: None,
            on_play_single_note=lambda *_args: None,
            on_stop_playback=lambda: None,
        )

        view.circle_of_fifths.root_selected.emit("A", True)
        self.assertEqual(view.scale_library.root, "A")
        self.assertTrue(view.circle_of_fifths.is_minor)
        self.assertEqual(circle_selection("A", True), (0, True))

        view.scale_library.set_root("Db")
        self.assertEqual(view.circle_of_fifths.root, "Db")
        self.assertFalse(view.circle_of_fifths.is_minor)
        self.assertEqual(circle_selection("Db"), (7, False))
        view.close()

    def test_circle_click_selects_major_or_relative_minor(self):
        circle = CircleOfFifthsWidget(sanitize_settings({}), THEMES)
        circle.resize(420, 420)
        circle.show()
        selected = []
        circle.root_selected.connect(
            lambda root, minor: selected.append((root, minor))
        )
        outer, _, _ = circle._node_positions()[1]
        QTest.mouseClick(
            circle,
            Qt.LeftButton,
            pos=QPoint(round(outer.x()), round(outer.y())),
        )
        self.assertEqual(selected[-1], ("G", False))

        _, inner, _ = circle._node_positions()[0]
        QTest.mouseClick(
            circle,
            Qt.LeftButton,
            pos=QPoint(round(inner.x()), round(inner.y())),
        )
        self.assertEqual(selected[-1], ("A", True))
        circle.close()


if __name__ == "__main__":
    unittest.main()
