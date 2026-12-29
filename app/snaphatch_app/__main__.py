import argparse
import os
import signal
import sys

from PySide6.QtCore import QObject, QTimer
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication, QSystemTrayIcon

from .icon import icon
from .model import Model
from .tray import Tray
from .window import PAGES, Window

SOCKET = os.environ.get("SNAPHATCH_APP_SOCKET") or f"snaphatch-app-{os.getuid()}"


class App(QObject):
    """The tray icon and the window. tray_available is only given by tests."""

    def __init__(self, tray_available: bool | None = None):
        super().__init__()
        self._tray_available = tray_available
        self.quitting = False
        self.model = Model(self)
        self.window = Window(self.model)
        self.tray = Tray(self.model)
        self.tray.opened.connect(self.open)
        self.tray.quit.connect(self.quit)
        self.window.closed.connect(self._window_closed)
        self.window.pageShown.connect(self._page_shown)
        self.window.settings.set_tray_available(self.has_tray())
        self.tray.icon.show()

    def has_tray(self) -> bool:
        """Asked each time: at login the tray may start after this app."""
        if self._tray_available is not None:
            return self._tray_available
        return QSystemTrayIcon.isSystemTrayAvailable()

    def open(self, page: str = ""):
        self.window.settings.set_tray_available(self.has_tray())
        self.window.bring_up()
        if page in PAGES:
            self.window.show_page(page)
        elif self.window.page == "history":
            self.tray.acknowledge()

    def _page_shown(self, page):
        if page == "history" and self.window.isVisible():
            self.tray.acknowledge()

    def _window_closed(self):
        if not self.has_tray():
            self.quit()

    def quit(self):
        self.quitting = True
        QApplication.quit()

    def close(self):
        self.tray.icon.hide()
        self.window.closed.disconnect()
        self.window.close()
        self.window.deleteLater()
        self.deleteLater()


def hand_over(message: str) -> bool:
    """Tell the app that is already running, if there is one."""
    socket = QLocalSocket()
    socket.connectToServer(SOCKET)
    if not socket.waitForConnected(500):
        return False
    socket.write(message.encode() + b"\n")
    socket.waitForBytesWritten(500)
    socket.disconnectFromServer()
    return True


def listen(app: App) -> QLocalServer:
    server = QLocalServer(app)
    server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
    if not server.listen(SOCKET):
        # Left over from one that crashed: hand_over found nobody there
        QLocalServer.removeServer(SOCKET)
        server.listen(SOCKET)

    def connected():
        socket = server.nextPendingConnection()

        def read():
            message = bytes(socket.readAll()).decode(errors="replace").strip()
            if message != "background":
                app.open(message)
        socket.readyRead.connect(read)
        socket.disconnected.connect(socket.deleteLater)
        if socket.bytesAvailable():
            read()
    server.newConnection.connect(connected)
    return server


def main() -> int:
    parser = argparse.ArgumentParser(prog="snaphatch-app", description="Tray icon and window for snaphatch")
    parser.add_argument("--background", action="store_true", help="start with only the tray icon")
    parser.add_argument("--page", choices=PAGES, default="", help="open the window on this page")
    args = parser.parse_args()

    qt = QApplication(sys.argv[:1])
    qt.setApplicationName("snaphatch-app")
    qt.setApplicationDisplayName("snaphatch")
    qt.setDesktopFileName("snaphatch-app")
    qt.setWindowIcon(icon())
    qt.setQuitOnLastWindowClosed(False)
    if hand_over("background" if args.background else args.page or "open"):
        return 0
    app = App()
    server = listen(app)  # noqa: F841 - kept alive here
    if args.background:
        # Without a tray there would be nothing to see; give it time at login
        QTimer.singleShot(20000, lambda: app.has_tray() or app.open())
    else:
        app.open(args.page)
    # Python only handles Ctrl-C and SIGTERM while it runs some code
    signal.signal(signal.SIGINT, lambda *_: app.quit())
    signal.signal(signal.SIGTERM, lambda *_: app.quit())
    wake = QTimer(interval=1000)
    wake.timeout.connect(lambda: None)
    wake.start()
    return qt.exec()


if __name__ == "__main__":
    sys.exit(main())
