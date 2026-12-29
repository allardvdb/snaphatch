from PySide6.QtCore import QSize, Signal
from PySide6.QtWidgets import QHBoxLayout, QListWidget, QMainWindow, QStackedWidget, QWidget

from .page_history import HistoryPage
from .page_profiles import ProfilesPage
from .page_scan import ScanPage
from .page_settings import SettingsPage

PAGES = ("scan", "history", "profiles", "settings")


class Window(QMainWindow):
    closed = Signal()
    pageShown = Signal(str)

    def __init__(self, model):
        super().__init__()
        self.setWindowTitle("snaphatch")
        self.scan = ScanPage(model)
        self.history = HistoryPage(model)
        self.profiles = ProfilesPage(model)
        self.settings = SettingsPage(model)
        self.side = QListWidget()
        self.side.setFixedWidth(130)
        self.stack = QStackedWidget()
        for name in PAGES:
            self.side.addItem(name.capitalize())
            self.side.item(self.side.count() - 1).setSizeHint(QSize(0, 36))
            self.stack.addWidget(getattr(self, name))
        self.side.currentRowChanged.connect(self._switched)
        content = QWidget()
        layout = QHBoxLayout(content)
        layout.addWidget(self.side)
        layout.addWidget(self.stack, 1)
        self.setCentralWidget(content)
        self.resize(880, 600)
        self.side.setCurrentRow(0)

    def _switched(self, row):
        self.stack.setCurrentIndex(row)
        self.pageShown.emit(PAGES[row])

    @property
    def page(self):
        return PAGES[self.stack.currentIndex()]

    def show_page(self, name):
        self.side.setCurrentRow(PAGES.index(name))
        self.pageShown.emit(name)

    def bring_up(self):
        self.setWindowState(self.windowState() & ~self.windowState().WindowMinimized)
        self.show()
        self.raise_()
        self.activateWindow()

    def closeEvent(self, event):
        event.accept()
        self.closed.emit()
