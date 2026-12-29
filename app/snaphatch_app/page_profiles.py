from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QFileDialog, QFormLayout, QHBoxLayout, QInputDialog, QLabel, QLineEdit,
                               QListWidget, QListWidgetItem, QMessageBox, QPushButton, QScrollArea, QSpinBox,
                               QVBoxLayout, QWidget)

from .profiles import OPTIONS, Profile, valid_value
from .widgets import Combo, being_typed, set_text, small, stop_typing

BUTTONS = {"BUTTON_SINGLE": "single press", "BUTTON_DOUBLE": "double press", "BUTTON_TRIPLE": "triple press"}


class NumberBox(QSpinBox):
    def wheelEvent(self, event):
        event.ignore()


class ProfilesPage(QWidget):
    def __init__(self, model):
        super().__init__()
        self.model = model
        self.list = QListWidget()
        self.list.setMaximumWidth(220)
        self.list.currentItemChanged.connect(lambda *_: self._show())
        self.add_button = QPushButton("New")
        self.add_button.clicked.connect(self.add)
        self.copy_button = QPushButton("Duplicate")
        self.copy_button.clicked.connect(self.duplicate)
        self.delete_button = QPushButton("Delete")
        self.delete_button.clicked.connect(self.delete)

        self.message = QLabel(wordWrap=True)
        self.message.setStyleSheet("color: palette(bright-text); background: #b3261e; padding: 6px; border-radius: 4px")
        self.editors = {}
        self.hints = {}
        self._refreshing = False
        self._shown = None
        self.form_widget = QWidget()
        self.form = form = QFormLayout(self.form_widget)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        self.rows = {}
        for option in OPTIONS:
            editor, row = self._editor(option)
            self.editors[option.key] = editor
            hint = self.hints[option.key] = small()
            cell = QVBoxLayout()
            cell.setSpacing(2)
            if isinstance(row, QLineEdit):
                cell.addWidget(row)
            elif isinstance(row, QWidget):
                cell.addWidget(row, 0, Qt.AlignmentFlag.AlignLeft)
            else:
                cell.addLayout(row)
            cell.addWidget(hint)
            form.addRow("" if option.kind == "switch" else option.label, cell)
            self.rows[option.key] = form.rowCount() - 1
        form.addRow("", small("Changes are saved as you make them."))
        area = QScrollArea(widgetResizable=True, frameShape=QScrollArea.Shape.NoFrame)
        area.setWidget(self.form_widget)

        left = QVBoxLayout()
        left.addWidget(self.list)
        buttons = QHBoxLayout()
        for button in (self.add_button, self.copy_button, self.delete_button):
            buttons.addWidget(button)
        left.addLayout(buttons)
        right = QVBoxLayout()
        right.addWidget(self.message)
        right.addWidget(area)
        layout = QHBoxLayout(self)
        layout.addLayout(left)
        layout.addLayout(right, 1)

        model.configChanged.connect(self.refresh)
        self.refresh()

    def _editor(self, option):
        key = option.key
        if option.kind == "choice":
            editor = Combo()
            editor.activated.connect(lambda _: self._save(key, editor.currentData()))
            return editor, editor
        if option.kind == "switch":
            editor = QCheckBox(option.label)
            editor.clicked.connect(lambda on: self._save(key, "true" if on else "false"))
            return editor, editor
        if option.kind == "number":
            editor = NumberBox(minimum=1, maximum=100, keyboardTracking=False)
            editor.valueChanged.connect(lambda value: self._save(key, str(value)))
            return editor, editor
        if option.kind == "resolution":
            editor = Combo(editable=True)
            editor.setInsertPolicy(Combo.InsertPolicy.NoInsert)
            editor.activated.connect(lambda _: self._save(key, editor.currentText()))
            editor.lineEdit().editingFinished.connect(
                lambda: self._save(key, editor.currentText().removesuffix("dpi").strip()))
            return editor, editor
        editor = QLineEdit()
        editor.editingFinished.connect(lambda: self._save(key, editor.text().strip()))
        if option.kind == "folder":
            row = QHBoxLayout()
            browse = QPushButton("Choose…")
            browse.clicked.connect(self._choose_folder)
            row.addWidget(editor)
            row.addWidget(browse)
            self.browse = browse
            return editor, row
        return editor, editor

    # --- which profile

    def current(self) -> Profile | None:
        item = self.list.currentItem()
        wanted = item.data(Qt.ItemDataRole.UserRole) if item else None
        return next((p for p in self.model.profiles if p.id == wanted), None)

    def select(self, profile_id):
        for i in range(self.list.count()):
            if self.list.item(i).data(Qt.ItemDataRole.UserRole) == profile_id:
                self.list.setCurrentRow(i)

    def refresh(self):
        item = self.list.currentItem()
        wanted = item.data(Qt.ItemDataRole.UserRole) if item else self.model.settings.get("BUTTON_SINGLE")
        self.list.blockSignals(True)
        self.list.clear()
        for profile in self.model.profiles:
            presses = [text for key, text in BUTTONS.items() if self.model.settings.get(key) == profile.id]
            item = QListWidgetItem(profile.name + (f"\n   {', '.join(presses)}" if presses else ""))
            item.setData(Qt.ItemDataRole.UserRole, profile.id)
            self.list.addItem(item)
        self.select(wanted)
        if self.list.currentRow() < 0 and self.list.count():
            self.list.setCurrentRow(0)
        self.list.blockSignals(False)
        self._show()

    # --- its options

    def _show(self):
        profile = self.current()
        if profile and profile.id != self._shown:
            # What was being typed belonged to the other profile
            for option in OPTIONS:
                if option.kind not in ("choice", "switch"):
                    stop_typing(self.editors[option.key])
        self._shown = profile.id if profile else None
        settings = self.model.settings
        self.form_widget.setVisible(profile is not None)
        self.copy_button.setEnabled(profile is not None)
        self.delete_button.setEnabled(profile is not None)
        self._say(profile.problem() if profile else "")
        if not profile:
            return
        self._refreshing = True
        for option in OPTIONS:
            editor = self.editors[option.key]
            value = profile.effective(option.key, settings)
            if option.kind == "choice":
                editor.fill(option.values, value)
            elif option.kind == "switch":
                editor.setChecked(value == "true")
            elif option.kind == "number":
                if not being_typed(editor):
                    editor.setValue(int(value) if valid_value(option.key, value) else 85)
            elif option.kind == "resolution":
                if not being_typed(editor):
                    editor.fill([(str(v), str(v)) for v in self.model.capabilities.choices()], value)
                    editor.setEditText(value)
            else:
                set_text(editor, value)
            reason = profile.disabled_reason(option.key, settings)
            editor.setEnabled(not reason)
            editor.setToolTip(reason)
            hint = reason or self._hint(option, value)
            self.hints[option.key].setText(hint)
            self.hints[option.key].setVisible(bool(hint))
            if option.key in ("SPLIT", "IMAGE_SPLIT"):
                # The same question with other answers: show the one that applies
                self.form.setRowVisible(self.rows[option.key], not reason)
        self.browse.setEnabled(self.editors["OUTPUT_DIR"].isEnabled())
        self._refreshing = False

    def _hint(self, option, value):
        if option.key != "RESOLUTION":
            return option.hint
        caps = self.model.capabilities
        if not caps.values:
            return "In dpi."
        if value.isdigit() and not caps.supports(int(value)):
            return f"In dpi. This scanner doesn't have {value}; the nearest it has is used."
        return f"In dpi. {caps.model} has {caps.values[0]} to {caps.maximum}."

    def _say(self, text):
        self.message.setText(text)
        self.message.setVisible(bool(text))

    def _save(self, key, value):
        profile = self.current()
        if self._refreshing or not profile or value is None:
            return
        # Leaving a field as it was doesn't fix a default in the file
        if value == profile.effective(key, self.model.settings):
            return
        if key == "NAME" and not value:
            self._show()
            self._say("A profile needs a name.")
            return
        if value and not valid_value(key, value):
            stop_typing(self.editors[key])
            self._show()
            self._say({"OCR_LANGS": "Languages are Tesseract codes joined by +, such as eng+nld.",
                       "OUTPUT_DIR": "The folder must be a full path, starting with /.",
                       "RESOLUTION": "The resolution is a number of dpi."}.get(key, "That value can't be used."))
            return
        self.model.set_option(profile.id, key, value)

    def _choose_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "Folder for scans", self.editors["OUTPUT_DIR"].text())
        if folder:
            self._save("OUTPUT_DIR", folder)

    # --- adding and removing

    def _added(self, profile):
        self.model.reload_config()
        self.select(profile.id)
        self.editors["NAME"].setFocus()
        self.editors["NAME"].selectAll()

    def add(self):
        self._added(self.model.store.create("New profile"))

    def duplicate(self):
        self._added(self.model.store.duplicate(self.current().id))

    def confirm_delete(self, profile):
        box = QMessageBox(QMessageBox.Icon.Question, "Delete profile", f"Delete the profile “{profile.name}”?",
                          QMessageBox.StandardButton.Cancel, self)
        box.setInformativeText("Scans made with it stay.")
        delete = box.addButton("Delete", QMessageBox.ButtonRole.DestructiveRole)
        box.exec()
        return box.clickedButton() is delete

    def ask_replacement(self, profile, others):
        """The id of the profile the button gets instead; None to keep this one."""
        names = [p.name for p in others]
        name, ok = QInputDialog.getItem(
            self, "Delete profile", f"The scanner button uses “{profile.name}”. Which profile should it use instead?",
            names, 0, False)
        return others[names.index(name)].id if ok else None

    def delete(self):
        profile = self.current()
        used = [key for key in BUTTONS if self.model.settings.get(key) == profile.id]
        others = [p for p in self.model.profiles if p.id != profile.id]
        replacement = ""
        if used and others:
            replacement = self.ask_replacement(profile, others)
            if replacement is None:
                return
        elif not self.confirm_delete(profile):
            return
        for key in used:
            self.model.set_setting(key, replacement)
        self.model.store.delete(profile.id)
        self.model.reload_config()
