
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout,
    QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QListWidget, QMessageBox
)
from PySide6.QtCore import QThread, Signal
from PySide6.QtGui import QPaintEvent

from app.core.i18n import THEMES, tr
from app.core.music import scale_notes_for_key
from app.ui.theme import contrast_text, paint_glass_background, style_sheet
from songfinderdev import SongFinder


class SearchWorker(QThread):
    results_ready = Signal(list)
    error_occurred = Signal(str)

    def __init__(self, query):
        super().__init__()
        self.query = query

    def run(self):
        try:
            sf = SongFinder()
            results = sf.search(self.query)
            self.results_ready.emit(results)

        except Exception as e:
            self.error_occurred.emit(str(e))


class DetailWorker(QThread):
    detail_ready = Signal(object)
    error_occurred = Signal(str)

    def __init__(self, isrc, parent=None):
        super().__init__(parent)
        self.isrc = isrc

    def run(self):
        try:
            sf = SongFinder()
            detail = sf.detail(self.isrc)
            self.detail_ready.emit(detail)

        except Exception as e:
            self.error_occurred.emit(str(e))


class MusicFinder(QWidget):
    scale_requested = Signal(list)
    scale_cleared = Signal()

    def __init__(self, parent=None, settings=None):
        super().__init__(parent)
        self.settings = settings or {"theme": "premium"}
        self._scale_notes: list[int] | None = None
        self.detail_worker: DetailWorker | None = None

        self.setWindowTitle("Pinkiano - Music Key Finder")
        self.setMinimumSize(550, 550)
        self.setObjectName("musicFinder")

        self.tracks = []

        layout = QVBoxLayout(self)

        title = QLabel("Music Key Finder")
        title.setStyleSheet(
            "font-size: 26px; font-weight: bold;"
        )
        title.setObjectName("musicFinderTitle")

        self.song_input = QLineEdit()
        self.song_input.setPlaceholderText("Song name")

        self.artist_input = QLineEdit()
        self.artist_input.setPlaceholderText("Artist name")

        self.search_button = QPushButton("Search Music")

        self.results = QListWidget()

        self.key_label = QLabel("Key: ---")
        self.bpm_label = QLabel("BPM: ---")
        self.status_label = QLabel("Ready")
        self.apply_scale_button = QPushButton(
            tr(self.settings, "music_finder_apply_scale")
        )
        self.apply_scale_button.setEnabled(False)
        self.clear_scale_button = QPushButton(
            tr(self.settings, "music_finder_clear_scale")
        )
        scale_buttons = QHBoxLayout()
        scale_buttons.addWidget(self.apply_scale_button)
        scale_buttons.addWidget(self.clear_scale_button)

        layout.addWidget(title)
        layout.addWidget(self.song_input)
        layout.addWidget(self.artist_input)
        layout.addWidget(self.search_button)
        layout.addWidget(self.results)
        layout.addWidget(self.key_label)
        layout.addWidget(self.bpm_label)
        layout.addLayout(scale_buttons)
        layout.addWidget(self.status_label)

        self.search_button.clicked.connect(self.search_music)
        self.results.itemClicked.connect(self.get_details)
        self.apply_scale_button.clicked.connect(self.apply_scale)
        self.clear_scale_button.clicked.connect(self.clear_scale)

        self.apply_theme()

    def apply_theme(self) -> None:
        theme = THEMES[self.settings["theme"]]
        self.setStyleSheet(
            style_sheet(theme)
            + f"""
                QLabel#musicFinderTitle {{ font-size: 20pt; font-weight: 800; }}
                QListWidget {{
                    color: #F7F5FC;
                    background: {theme[1]};
                    border: 1px solid rgba(255,255,255,58);
                    border-radius: 9px;
                    padding: 6px;
                    outline: 0;
                }}
                QListWidget::item {{ padding: 7px; border-radius: 5px; }}
                QListWidget::item:selected {{
                    color: {contrast_text(theme[3])};
                    background: {theme[3]};
                }}
            """
        )
        self.update()

    def paintEvent(self, _event: QPaintEvent) -> None:
        paint_glass_background(self, self.settings)

    def search_music(self):

        song = self.song_input.text().strip()
        artist = self.artist_input.text().strip()

        if not song:
            QMessageBox.warning(
                self, "Warning", "Enter a song name."
            )
            return

        query = f"{song} {artist}".strip()

        self.search_button.setEnabled(False)
        self.results.clear()
        self.status_label.setText("Searching...")
        self.key_label.setText("Key: ---")
        self.bpm_label.setText("BPM: ---")
        self._scale_notes = None
        self.apply_scale_button.setEnabled(False)

        self.worker = SearchWorker(query)
        self.worker.results_ready.connect(self.show_results)
        self.worker.error_occurred.connect(self.show_error)
        self.worker.finished.connect(
            lambda: self.search_button.setEnabled(True)
        )
        self.worker.start()

    def show_results(self, tracks):

        self.tracks = tracks

        for track in tracks:
            text = (
                f"{track.get('title', 'Unknown')} - "
                f"{track.get('artist', 'Unknown')}"
            )
            self.results.addItem(text)

        if tracks:
            self.status_label.setText(
                f"{len(tracks)} results found. Select a song."
            )
        else:
            self.status_label.setText("No results found.")

    def get_details(self, item):
        if self.detail_worker is not None:
            return
        index = self.results.row(item)
        if not 0 <= index < len(self.tracks):
            return
        track = self.tracks[index]
        isrc = track.get("isrc") if isinstance(track, dict) else None
        if not isinstance(isrc, str) or not isrc.strip():
            self.show_error("Selected result does not contain a valid ISRC.")
            return

        self.status_label.setText("Getting song information...")
        self.results.setEnabled(False)
        self.search_button.setEnabled(False)

        worker = DetailWorker(isrc, self)
        self.detail_worker = worker
        worker.detail_ready.connect(self.show_details)
        worker.error_occurred.connect(self.show_error)
        worker.finished.connect(lambda: self._release_detail_worker(worker))
        worker.start()

    def _release_detail_worker(self, worker: DetailWorker) -> None:
        if self.detail_worker is worker:
            self.detail_worker = None
            self.results.setEnabled(True)
            self.search_button.setEnabled(True)
        worker.deleteLater()

    def show_details(self, data):
        if not isinstance(data, dict):
            self.show_error("The API returned an invalid song analysis.")
            return
        features = data.get("features")
        key_info = features.get("key") if isinstance(features, dict) else None
        if not isinstance(key_info, dict):
            key_info = {}

        key_name = key_info.get("name", "Unknown")
        bpm = features.get("tempo", "Unknown") if isinstance(features, dict) else "Unknown"

        self.key_label.setText(f"Musical Key: {key_name}")
        self.bpm_label.setText(f"BPM: {bpm}")
        self._scale_notes = scale_notes_for_key(key_name)
        self.apply_scale_button.setEnabled(self._scale_notes is not None)
        status_key = (
            "music_finder_analysis_complete"
            if self._scale_notes is not None
            else "music_finder_scale_unsupported"
        )
        self.status_label.setText(tr(self.settings, status_key))

    def apply_scale(self) -> None:
        if self._scale_notes is None:
            return
        self.scale_requested.emit(self._scale_notes)
        self.status_label.setText(tr(self.settings, "music_finder_scale_applied"))

    def clear_scale(self) -> None:
        self.scale_cleared.emit()
        self.status_label.setText(tr(self.settings, "music_finder_scale_cleared"))

    def show_error(self, error):

        self.status_label.setText("Request failed.")
        QMessageBox.warning(
            self, "API Error", error
        )
