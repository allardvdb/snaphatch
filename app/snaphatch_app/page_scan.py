from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QFormLayout, QHBoxLayout, QLabel, QLineEdit, QProgressBar, QPushButton, QVBoxLayout, QWidget

from . import desktop
from .widgets import Combo, heading, outcome, small, when


class ScanPage(QWidget):
    def __init__(self, model):
        super().__init__()
        self.model = model
        self._chosen = None  # until picked, the profile of the button
        self._starting = QTimer(self, singleShot=True, interval=4000)
        self._starting.timeout.connect(self.refresh)

        self.status = QLabel()
        self.profile = Combo()
        self.profile.activated.connect(self._pick)
        self.name = QLineEdit(placeholderText="Named by the profile", clearButtonEnabled=True)
        self.name.returnPressed.connect(self.start)
        self.button = QPushButton("Scan")
        self.button.setDefault(True)
        self.button.clicked.connect(self.start)
        self.bar = QProgressBar(maximum=0, textVisible=False)
        self.progress = QLabel(wordWrap=True)
        self.result = QLabel(wordWrap=True)
        self.note = small()
        self.open_button = QPushButton("Open")
        self.open_button.clicked.connect(lambda: desktop.open_path(self._last.existing[0]))
        self.folder_button = QPushButton("Show in folder")
        self.folder_button.clicked.connect(lambda: desktop.show_in_folder(self._last.existing))

        form = QFormLayout()
        form.addRow("Scanner", self.status)
        form.addRow("Profile", self.profile)
        form.addRow("Name", self.name)
        start = QHBoxLayout()
        start.addWidget(self.button)
        start.addStretch()
        buttons = QHBoxLayout()
        buttons.addWidget(self.open_button)
        buttons.addWidget(self.folder_button)
        buttons.addStretch()
        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addLayout(start)
        layout.addWidget(self.bar)
        layout.addWidget(self.progress)
        layout.addSpacing(16)
        self.last_heading = heading("Last scan")
        layout.addWidget(self.last_heading)
        layout.addWidget(self.result)
        layout.addWidget(self.note)
        layout.addLayout(buttons)
        layout.addStretch()

        for signal in (model.configChanged, model.historyChanged, model.scannerChanged):
            signal.connect(self.refresh)
        self.refresh()

    def _pick(self):
        self._chosen = self.profile.currentData()

    def start(self):
        if not self.button.isEnabled():
            return
        if self.model.engine.scan(self.profile.currentData() or "", self.name.text().strip()):
            self.name.clear()
            self._starting.start()
            self.refresh()
        else:
            self.progress.setText("The snaphatch command isn't installed.")
            self.progress.show()

    def refresh(self):
        model = self.model
        profiles = [(p.id, p.name) for p in model.profiles]
        button = model.button_profile()
        current = self._chosen if self._chosen in dict(profiles) else button.id if button else None
        if not button or not profiles:
            profiles.insert(0, ("", "No profile (standard PDF)"))
            current = current or ""
        self.profile.fill(profiles, current)

        running = model.running
        if running:
            self._starting.stop()
        busy = bool(running) or self._starting.isActive()
        name = model.capabilities.model or "ScanSnap"
        self.status.setText(f"{name}, ready" if model.connected and not busy
                            else f"{name}, scanning" if busy else "Not connected")
        self.button.setEnabled(model.connected and not busy)
        self.bar.setVisible(busy)
        self.progress.setVisible(busy)
        self.progress.setText(outcome(running) if running else "Starting…")

        self._last = last = next((a for a in model.history if a.status != "running"), None)
        for widget in (self.last_heading, self.result, self.note, self.open_button, self.folder_button):
            widget.setVisible(last is not None)
        if last:
            failed = "Failed: " if last.status in ("failed", "interrupted") else ""
            self.result.setText(f"{when(last.start)}\n{failed}{outcome(last)}")
            self.note.setText(last.note)
            self.note.setVisible(bool(last.note))
            self.open_button.setEnabled(bool(last.existing))
            self.folder_button.setEnabled(bool(last.existing))
