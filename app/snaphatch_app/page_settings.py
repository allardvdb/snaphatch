from PySide6.QtWidgets import (QCheckBox, QDoubleSpinBox, QFormLayout, QLineEdit, QScrollArea, QVBoxLayout, QWidget)

from . import desktop
from .profiles import BUTTON_ACTIONS
from .widgets import Combo, heading, set_text, small


class ThresholdBox(QDoubleSpinBox):
    def wheelEvent(self, event):
        event.ignore()


class SettingsPage(QWidget):
    def __init__(self, model):
        super().__init__()
        self.model = model
        self._refreshing = False
        self.fields = {}
        self.buttons = {}
        inner = QWidget()
        form = QFormLayout(inner)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)

        form.addRow(heading("Scanner button"))
        for key, label in (("BUTTON_SINGLE", "One press"), ("BUTTON_DOUBLE", "Two quick presses"),
                           ("BUTTON_TRIPLE", "Three quick presses")):
            combo = self.buttons[key] = Combo()
            combo.activated.connect(lambda _, k=key, c=combo: self.model.set_setting(k, c.currentData()))
            form.addRow(label, combo)
        form.addRow("", small("With two or three presses in use, one press waits half a second before scanning. "
                              "The scanner doesn't report how long its button is held, so there is no long press."))

        form.addRow(heading("Scanning"))
        self._field(form, "SCANNER_DEVICE", "Scanner", "Found automatically")
        self.found = small()
        form.addRow("", self.found)
        self.blank = ThresholdBox(minimum=0.0, maximum=5.0, decimals=2, singleStep=0.01, suffix=" % ink",
                                  keyboardTracking=False)
        self.blank.valueChanged.connect(self._save_blank)
        form.addRow("Blank side below", self.blank)
        form.addRow("", small("Higher removes more. A signature alone is about 0.07 %. "
                              "Removed sides are kept for 30 days."))

        form.addRow(heading("Paperless"))
        self._field(form, "PAPERLESS_URL", "Address", "https://…")
        self._field(form, "PAPERLESS_TOKEN", "Token").setEchoMode(QLineEdit.EchoMode.PasswordEchoOnEdit)
        self._field(form, "PAPERLESS_CA", "Certificate file", "Only for a private certificate authority")
        self._field(form, "PAPERLESS_CONSUME_DIR", "Consume folder", "Only when not using the address")

        form.addRow(heading("This app"))
        self.notifications = Combo()
        self.notifications.activated.connect(
            lambda _: self.model.set_setting("NOTIFICATIONS", self.notifications.currentData()))
        form.addRow("Notifications", self.notifications)
        self.start_at_login = QCheckBox("Start at login")
        self.start_at_login.clicked.connect(desktop.set_autostart)
        form.addRow("", self.start_at_login)
        self.tray_note = small()
        form.addRow("", self.tray_note)

        area = QScrollArea(widgetResizable=True, frameShape=QScrollArea.Shape.NoFrame)
        area.setWidget(inner)
        QVBoxLayout(self).addWidget(area)
        model.configChanged.connect(self.refresh)
        self.refresh()

    def _field(self, form, key, label, placeholder=""):
        edit = self.fields[key] = QLineEdit(placeholderText=placeholder)
        edit.editingFinished.connect(lambda: self._save_field(key, edit.text().strip()))
        form.addRow(label, edit)
        return edit

    def _save_field(self, key, value):
        if value == self.model.settings.get(key):
            return
        self.model.set_setting(key, value)
        if key == "SCANNER_DEVICE":
            self.model.engine.restart_button_service()

    def _save_blank(self, value):
        if not self._refreshing:
            self.model.set_setting("BLANK_THRESHOLD", f"{value:g}")

    def set_tray_available(self, available):
        self.tray_note.setText("" if available else
                               "This desktop shows no tray icons, so there is none. On GNOME, the AppIndicator "
                               "extension adds them. The scanner button works without it.")
        self.tray_note.setVisible(not available)

    def refresh(self):
        self._refreshing = True
        settings = self.model.settings
        profiles = [(p.id, p.name) for p in self.model.profiles]
        for key, combo in self.buttons.items():
            value = settings.get(key)
            first = "No profile (standard PDF)" if key == "BUTTON_SINGLE" else "Same as one press"
            items = [("", first), *profiles, *BUTTON_ACTIONS]
            if value not in dict(items):
                items.append((value, f"Deleted profile ({value})"))
            combo.fill(items, value)
        for key, edit in self.fields.items():
            set_text(edit, settings.get(key))
        self.found.setText(f"Last seen: {self.model.capabilities.device}")
        self.found.setVisible(bool(self.model.capabilities.device))
        try:
            self.blank.setValue(float(settings.get("BLANK_THRESHOLD") or 0.02))
        except ValueError:
            self.blank.setValue(0.02)
        self.notifications.fill([("all", "Progress and results"), ("errors", "Only when a scan fails"),
                                 ("none", "None")], settings.get("NOTIFICATIONS") or "all")
        self.start_at_login.setChecked(desktop.autostart())
        self._refreshing = False
