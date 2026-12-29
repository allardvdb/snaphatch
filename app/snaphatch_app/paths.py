"""Where snaphatch keeps things; the same rules as in its shell scripts."""
import os
import subprocess
from pathlib import Path

from .conf import ConfFile


def config_dir() -> Path:
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "snaphatch"


def state_dir() -> Path:
    return Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / "snaphatch"


def settings_file() -> Path:
    return Path(os.environ.get("SNAPHATCH_CONFIG") or config_dir() / "snaphatch.conf")


def settings() -> ConfFile:
    return ConfFile(settings_file())


def profiles_dir() -> Path:
    return config_dir() / "profiles"


def history_dir() -> Path:
    return state_dir() / "history"


def documents_dir() -> Path:
    try:
        out = subprocess.run(["xdg-user-dir", "DOCUMENTS"], capture_output=True, text=True, timeout=5)
        folder = out.stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        folder = ""
    if not folder or Path(folder) == Path.home():
        return Path.home() / "Documents"
    return Path(folder)


def output_dir() -> Path:
    return documents_dir() / "snaphatch"
