from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QActionGroup
from PySide6.QtWidgets import QMenu, QSystemTrayIcon

from . import desktop
from .icon import icon
from .profiles import BUTTON_ACTIONS, BY_KEY, IMAGES

TOOLTIPS = {"ready": "Ready to scan", "scanning": "Scanning…", "failed": "The last scan failed",
            "disconnected": "Scanner not connected"}
SPLITS = {"batch": "Batch", "sheet": "Sheet", "side": "Side"}


def label(text):
    """Menus take & as the mark of a shortcut."""
    return text.replace("&", "&&")


class Tray(QObject):
    opened = Signal(str)  # a page, or empty for the window as it was
    quit = Signal()

    def __init__(self, model):
        super().__init__()
        self.model = model
        # Failures from before the app started are no news
        self._seen = {a.id for a in model.history if a.status in ("failed", "interrupted")}
        self._icons = {state: icon(state) for state in TOOLTIPS}
        self.state = ""
        self._menu_shows = None
        self.menu = QMenu()
        self.icon = QSystemTrayIcon(self)
        self.icon.setContextMenu(self.menu)
        self.icon.activated.connect(self._activated)
        for signal in (model.configChanged, model.historyChanged, model.scannerChanged):
            signal.connect(self.refresh)
        self.refresh()

    def _activated(self, reason):
        if reason in (QSystemTrayIcon.ActivationReason.Trigger, QSystemTrayIcon.ActivationReason.DoubleClick):
            self.clicked()

    def clicked(self):
        # A failure is what someone clicking a red icon wants to see
        self.opened.emit("history" if self.state == "failed" else "")

    def acknowledge(self):
        """The failures so far have been seen."""
        self._seen |= {a.id for a in self.model.history if a.status in ("failed", "interrupted")}
        self.refresh()

    def _find_state(self):
        newest = next(iter(self.model.history), None)
        if self.model.running:
            return "scanning"
        if newest and newest.status in ("failed", "interrupted") and newest.id not in self._seen:
            return "failed"
        return "ready" if self.model.connected else "disconnected"

    def refresh(self):
        state = self._find_state()
        if state != self.state:
            self.state = state
            self.icon.setIcon(self._icons[state])
        self.icon.setToolTip(f"snaphatch: {TOOLTIPS[state]}")
        # Replacing the menu closes it under the pointer: only when it changed
        shows = self._menu_state()
        if shows != self._menu_shows:
            self._menu_shows = shows
            self._build_menu()

    def _menu_state(self):
        model, last = self.model, self.model.last_scan
        return (model.settings.lines, [(p.id, p.conf.lines) for p in model.profiles],
                model.connected and not model.running, last and (last.id, last.existing))

    def _build_menu(self):
        model, menu = self.model, self.menu
        profile = model.button_profile()
        can_scan = model.connected and not model.running
        for action in menu.actions():
            if action.menu():
                action.menu().deleteLater()
        menu.clear()

        name = f": {profile.name}" if profile else ""
        now = menu.addAction(label(f"Scan now{name}"), lambda: model.engine.scan(profile.id if profile else ""))
        now.setEnabled(can_scan)
        scan_with = menu.addMenu("Scan with")
        scan_with.setEnabled(can_scan and bool(model.profiles))
        for p in model.profiles:
            scan_with.addAction(label(p.name), lambda i=p.id: model.engine.scan(i))
        menu.addSeparator()

        self._choices("Scan button", [*((p.id, p.name) for p in model.profiles), *BUTTON_ACTIONS],
                      model.settings.get("BUTTON_SINGLE"),
                      lambda value: model.set_setting("BUTTON_SINGLE", value))
        # These change the profile itself, as editing it in the window would
        file_type = profile.effective("FORMAT", model.settings) if profile else "pdf"
        split = "IMAGE_SPLIT" if file_type in IMAGES else "SPLIT"
        for title, key, items in (
                ("File type", "FORMAT", BY_KEY["FORMAT"].values),
                ("One document per", split, [(v, SPLITS[v]) for v, _ in BY_KEY[split].values]),
                ("Color", "COLOR", BY_KEY["COLOR"].values)):
            self._choices(title, items, profile.effective(key, model.settings) if profile else "",
                          lambda value, k=key: model.set_option(profile.id, k, value)).setEnabled(bool(profile))
        ocr = menu.addAction("OCR")
        ocr.setCheckable(True)
        ocr.setChecked(bool(profile) and (file_type == "text" or profile.effective("OCR", model.settings) == "true"))
        ocr.setEnabled(bool(profile) and not profile.disabled_reason("OCR", model.settings))
        ocr.triggered.connect(lambda on: model.set_option(profile.id, "OCR", "true" if on else "false"))
        menu.addSeparator()

        last = model.last_scan
        menu.addAction("Open last scan", lambda: desktop.open_path(last.existing[0])).setEnabled(bool(last))
        menu.addAction("Show last scan in folder", lambda: desktop.show_in_folder(last.existing)).setEnabled(bool(last))
        menu.addSeparator()
        menu.addAction("Open snaphatch", lambda: self.opened.emit(""))
        menu.addAction("History", lambda: self.opened.emit("history"))
        menu.addAction("Settings", lambda: self.opened.emit("settings"))
        menu.addAction("Quit", self.quit.emit)

    def _choices(self, title, items, current, chosen):
        sub = self.menu.addMenu(title)
        sub.setEnabled(bool(items))
        group = QActionGroup(sub)
        for value, text in items:
            action = sub.addAction(label(text))
            action.setCheckable(True)
            action.setChecked(value == current)
            action.triggered.connect(lambda _, v=value: chosen(v))
            group.addAction(action)
        return sub
