from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QListWidget,
                               QListWidgetItem, QPushButton, QSplitter, QTreeWidget, QTreeWidgetItem, QVBoxLayout,
                               QWidget)

from . import desktop
from .widgets import outcome, when

SOURCES = {"button": "Scanner button", "app": "This app", "command": "Command line", "import": "Imported"}


class HistoryPage(QWidget):
    def __init__(self, model):
        super().__init__()
        self.model = model
        self.search = QLineEdit(placeholderText="Search", clearButtonEnabled=True)
        self.search.textChanged.connect(self._filter)
        self.only_failed = QCheckBox("Only failed")
        self.only_failed.toggled.connect(self._filter)
        self.table = QTreeWidget(rootIsDecorated=False, uniformRowHeights=True, alternatingRowColors=True)
        self.table.setHeaderLabels(["When", "Profile", "Result"])
        self.table.header().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.table.header().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.table.currentItemChanged.connect(lambda *_: self._show_details())
        self.table.itemActivated.connect(lambda *_: self.open_button.click())

        self.details = QLabel(wordWrap=True, textInteractionFlags=Qt.TextInteractionFlag.TextSelectableByMouse)
        self.files = QListWidget(selectionMode=QAbstractItemView.SelectionMode.ExtendedSelection)
        self.files.itemSelectionChanged.connect(self._enable)
        self.files.itemActivated.connect(lambda _: self.open_button.click())
        self.open_button = self._button("Open", self._open)
        self.folder_button = self._button("Show in folder", lambda: desktop.show_in_folder(self._attempt.existing))
        self.paperless_button = self._button(
            "Open Paperless", lambda: desktop.open_path(self.model.settings.get("PAPERLESS_URL")))
        self.again_button = self._button("Scan again", self._again)
        self.again_button.setToolTip("Scan what is in the feeder now with the same profile")
        self.log_button = self._button("View log", lambda: desktop.open_path(self._attempt.log))
        self.remove_button = self._button("Remove from history", self._remove)
        self.remove_button.setToolTip("The scanned files stay where they are")

        top = QHBoxLayout()
        top.addWidget(self.search)
        top.addWidget(self.only_failed)
        buttons = QHBoxLayout()
        for button in (self.open_button, self.folder_button, self.paperless_button, self.again_button,
                       self.log_button):
            buttons.addWidget(button)
        buttons.addStretch()
        buttons.addWidget(self.remove_button)
        lower = QWidget()
        below = QVBoxLayout(lower)
        below.setContentsMargins(0, 0, 0, 0)
        below.addWidget(self.details)
        below.addWidget(self.files)
        below.addLayout(buttons)
        splitter = QSplitter(Qt.Orientation.Vertical, childrenCollapsible=False)
        splitter.addWidget(self.table)
        splitter.addWidget(lower)
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 1)
        layout = QVBoxLayout(self)
        layout.addLayout(top)
        layout.addWidget(splitter)

        self._attempt = None
        for signal in (model.configChanged, model.historyChanged, model.scannerChanged):
            signal.connect(self.refresh)
        self.refresh()

    def _button(self, text, action):
        button = QPushButton(text)
        button.clicked.connect(lambda: action())
        return button

    def select(self, attempt_id):
        for i in range(self.table.topLevelItemCount()):
            item = self.table.topLevelItem(i)
            if item.data(0, Qt.ItemDataRole.UserRole) == attempt_id:
                self.table.setCurrentItem(item)

    def refresh(self):
        current = self._attempt.id if self._attempt else None
        scrolled = self.table.verticalScrollBar().value()
        self.table.blockSignals(True)
        self.table.clear()
        items = []
        for attempt in self.model.history:
            failed = attempt.status in ("failed", "interrupted")
            profile = attempt.profile_name or ("Imported" if attempt.source == "import" else "No profile")
            result = ("Failed: " if failed else "") + outcome(attempt)
            item = QTreeWidgetItem([when(attempt.start), profile, result])
            item.setData(0, Qt.ItemDataRole.UserRole, attempt.id)
            item.setToolTip(2, result)
            items.append(item)
        self.table.addTopLevelItems(items)
        self.table.blockSignals(False)
        self._filter()
        self.select(current)
        if self.table.currentItem() is None and items:
            self.table.setCurrentItem(items[0])
        self.table.doItemsLayout()
        self.table.verticalScrollBar().setValue(scrolled)
        self._show_details()

    def _filter(self):
        words = self.search.text().casefold().split()
        for i, attempt in enumerate(self.model.history):
            item = self.table.topLevelItem(i)
            text = " ".join([item.text(0), item.text(1), item.text(2), attempt.name,
                             *(f.name for f in attempt.files)]).casefold()
            failed = attempt.status in ("failed", "interrupted")
            item.setHidden(not all(w in text for w in words) or (self.only_failed.isChecked() and not failed))

    def _show_details(self):
        item = self.table.currentItem()
        wanted = item.data(0, Qt.ItemDataRole.UserRole) if item else None
        previous = self._attempt.id if self._attempt else None
        self._attempt = attempt = next((a for a in self.model.history if a.id == wanted), None)
        rows = [i.row() for i in self.files.selectedIndexes()] if wanted == previous else [0]
        self.files.clear()
        lines = []
        if attempt:
            lines.append(outcome(attempt) if attempt.status != "done" else
                         f"{attempt.sides} side(s) scanned, {attempt.blanks} blank removed" if attempt.sides else "")
            lines += [attempt.note, SOURCES.get(attempt.source, "")]
            for file in attempt.files:
                there = file.exists()
                entry = QListWidgetItem(file.name if there else f"{file.name} (missing: moved or deleted)")
                entry.setToolTip(str(file))
                entry.setData(Qt.ItemDataRole.UserRole, file if there else None)
                self.files.addItem(entry)
            for row in rows:
                if row < self.files.count():
                    self.files.item(row).setSelected(True)
        else:
            lines.append("No scans yet." if not self.model.history else "")
        self.details.setText("\n".join(line for line in lines if line))
        self.files.setVisible(self.files.count() > 0)
        self._enable()

    def _chosen_files(self):
        files = [i.data(Qt.ItemDataRole.UserRole) for i in self.files.selectedItems()]
        return [f for f in files if f]

    def _enable(self):
        attempt = self._attempt
        self.open_button.setEnabled(bool(self._chosen_files()))
        self.folder_button.setEnabled(bool(attempt and attempt.existing))
        self.paperless_button.setVisible(bool(attempt and attempt.delivery.startswith("paperless")
                                              and self.model.settings.get("PAPERLESS_URL")))
        known = {p.id for p in self.model.profiles} | {""}
        self.again_button.setEnabled(bool(attempt and attempt.source != "import" and attempt.profile in known
                                          and self.model.connected and not self.model.running))
        self.log_button.setEnabled(bool(attempt and attempt.log.exists()))
        self.remove_button.setEnabled(bool(attempt and attempt.status != "running"))

    def _open(self):
        for file in self._chosen_files():
            desktop.open_path(file)

    def _again(self):
        self.model.engine.scan(self._attempt.profile)

    def _remove(self):
        self.model.history_store.remove(self._attempt)
        self.model.reload_history()
