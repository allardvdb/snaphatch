"""The state every page and the tray show, kept up to date from the files."""
from PySide6.QtCore import QFileSystemWatcher, QObject, QTimer, Signal

from . import paths
from .caps import Capabilities
from .engine import Engine
from .history import Attempt, HistoryStore
from .profiles import BUTTON_ACTIONS, Profile, ProfileStore


class Model(QObject):
    configChanged = Signal()
    historyChanged = Signal()
    scannerChanged = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.store = ProfileStore()
        self.engine = Engine()
        self.history_store = HistoryStore()
        self.store.ensure_starters()
        self.history_store.import_existing()
        self.connected = self.engine.scanner_connected()
        self._read_config()
        self._config_seen = self._config_state()
        self.history = self.history_store.list()
        self._history_seen = self._history_state()

        self._watcher = QFileSystemWatcher(self)
        # Several changes in a row, such as a file being replaced, are one
        self._settle = QTimer(self, singleShot=True, interval=60)
        self._settle.timeout.connect(self.reload)
        self._watcher.directoryChanged.connect(lambda _: self._settle.start())
        self._watcher.fileChanged.connect(lambda _: self._settle.start())
        # A scan that dies changes no file
        self._running_timer = QTimer(self, interval=1500)
        self._running_timer.timeout.connect(self.reload_history)
        self._usb_timer = QTimer(self, interval=4000)
        self._usb_timer.timeout.connect(self.check_scanner)
        self._usb_timer.start()
        self._watch()

    # --- reading

    def _read_config(self):
        self.settings = paths.settings()
        self.profiles = self.store.list()
        self.capabilities = Capabilities.load()

    # What the pages show. They are only told when it changed: redrawing would
    # get in the way of whoever is scrolling or typing.
    def _config_state(self):
        return self.settings.lines, [(p.id, p.conf.lines) for p in self.profiles], self.capabilities

    def _history_state(self):
        return [(a, a.existing) for a in self.history]

    def reload(self):
        self.reload_config()
        self.reload_history()

    def reload_config(self):
        self._read_config()
        self._watch()
        state = self._config_state()
        if state != self._config_seen:
            self._config_seen = state
            self.configChanged.emit()

    def reload_history(self):
        self.history = self.history_store.list()
        self._watch()
        state = self._history_state()
        if state != self._history_seen:
            self._history_seen = state
            self.historyChanged.emit()

    def check_scanner(self):
        connected = self.engine.scanner_connected()
        if connected != self.connected:
            self.connected = connected
            self.scannerChanged.emit()

    def _watch(self):
        for folder in (paths.config_dir(), paths.profiles_dir(), paths.history_dir()):
            folder.mkdir(parents=True, exist_ok=True)
        wanted = {paths.config_dir(), paths.profiles_dir(), paths.state_dir(), paths.history_dir(),
                  *(p.conf.path for p in self.profiles), *(a.folder for a in self.history if a.status == "running")}
        if paths.settings_file().exists():
            wanted.add(paths.settings_file())
        wanted = {str(p) for p in wanted}
        # A replaced file drops out by itself, so compare with what is watched now
        watched = {*self._watcher.files(), *self._watcher.directories()}
        if watched - wanted:
            self._watcher.removePaths(list(watched - wanted))
        if wanted - watched:
            self._watcher.addPaths(sorted(wanted - watched))
        if self.running:
            self._running_timer.start()
        else:
            self._running_timer.stop()

    # --- asking

    @property
    def running(self) -> Attempt | None:
        return next((a for a in self.history if a.status == "running"), None)

    @property
    def last_scan(self) -> Attempt | None:
        """The newest scan with files that are still there."""
        return next((a for a in self.history if a.status == "done" and a.existing), None)

    def button_profile(self) -> Profile | None:
        """The profile of a single press; the first one when that doesn't scan."""
        wanted = self.settings.get("BUTTON_SINGLE")
        if wanted in dict(BUTTON_ACTIONS):
            return next(iter(self.profiles), None)
        return next((p for p in self.profiles if p.id == wanted), None)

    # --- changing: always on a fresh copy, so changes made elsewhere are kept

    def set_setting(self, key: str, value: str):
        settings = paths.settings()
        if value:
            settings.set(key, value)
        else:
            settings.unset(key)
        settings.save()
        self.reload_config()

    def set_option(self, profile_id: str, key: str, value: str):
        profile = self.store.get(profile_id)
        if profile:
            profile.set(key, value)
            profile.save()
        self.reload_config()
