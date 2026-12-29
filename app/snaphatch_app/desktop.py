"""Open files and folders, and start with the desktop."""
import os
import subprocess
import threading
from pathlib import Path
from urllib.parse import quote

ENTRY = """[Desktop Entry]
Type=Application
Name=snaphatch
Comment=Scan with a ScanSnap
Exec=snaphatch-app --background
Icon=snaphatch-app
"""


def open_path(target: Path | str) -> None:
    """A file, folder or web address, in the program the desktop has for it."""
    subprocess.Popen(["xdg-open", str(target)], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, start_new_session=True)


def show_in_folder(files: list[Path]) -> None:
    """Select the files in the file manager, or open their folder where no file
    manager offers that. In the background: a file manager may take a while."""
    uris = [f"file://{quote(str(f))}" for f in files]
    call = ["busctl", "--user", "call", "org.freedesktop.FileManager1", "/org/freedesktop/FileManager1",
            "org.freedesktop.FileManager1", "ShowItems", "ass", str(len(uris)), *uris, ""]

    def run():
        try:
            done = subprocess.run(call, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0
        except OSError:
            done = False
        if not done:
            open_path(files[0].parent)

    if files:
        threading.Thread(target=run, daemon=True).start()


def _autostart_file() -> Path:
    config = os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config"
    return Path(config) / "autostart" / "snaphatch-app.desktop"


def autostart() -> bool:
    return _autostart_file().exists()


def set_autostart(on: bool) -> None:
    entry = _autostart_file()
    if on:
        entry.parent.mkdir(parents=True, exist_ok=True)
        entry.write_text(ENTRY)
    else:
        entry.unlink(missing_ok=True)
