import os
import sys
from pathlib import Path

import pytest

os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
REPO = Path(__file__).resolve().parents[2]


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    """An empty home; nothing reaches the real one, the desktop or the scanner."""
    fakes = tmp_path / "bin"
    fakes.mkdir()
    for name in ("busctl", "xdg-open", "snaphatch", "systemctl"):
        fake = fakes / name
        fake.write_text(f'#!/bin/sh\nprintf "%s\\n" {name} "$@" >> "{tmp_path}/calls"\n')
        fake.chmod(0o755)
    (fakes / "xdg-user-dir").write_text(f'#!/bin/sh\necho "{tmp_path}/Docs"\n')
    (fakes / "xdg-user-dir").chmod(0o755)
    monkeypatch.setenv("PATH", f"{fakes}:{os.environ['PATH']}")
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.delenv("SNAPHATCH_CONFIG", raising=False)
    return tmp_path


@pytest.fixture
def calls(home):
    """What the fake commands were called with, once they have run."""
    import time

    def read(count=1):
        for _ in range(50):
            lines = (home / "calls").read_text().splitlines() if (home / "calls").exists() else []
            if len(lines) >= count:
                return lines
            time.sleep(0.05)
        return lines
    return read
