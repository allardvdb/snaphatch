"""The real program, started as a user would."""
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

PROGRAM = Path(__file__).resolve().parents[1] / "snaphatch-app"


@pytest.fixture
def start(home, monkeypatch):
    # Its own name for the socket, so a running app on this computer is left alone
    monkeypatch.setenv("SNAPHATCH_APP_SOCKET", f"test-{os.getpid()}-{home.name}")
    started = []

    def run(*args):
        process = subprocess.Popen([sys.executable, str(PROGRAM), *args], stderr=subprocess.PIPE, text=True)
        started.append(process)
        return process
    yield run
    for process in started:
        if process.poll() is None:
            process.kill()
        process.wait()


def test_second_start_hands_over_and_sigterm_quits(start, home):
    first = start("--background")
    for _ in range(100):
        if (home / "state/snaphatch/history/.imported").exists():
            break
        time.sleep(0.05)
    time.sleep(0.5)
    second = start("--page", "history")
    assert second.wait(10) == 0
    assert first.poll() is None
    first.terminate()
    assert first.wait(5) == 0
    assert "Traceback" not in first.stderr.read()


def test_starts_again_after_a_crash(start, home):
    first = start("--background")
    time.sleep(1.5)
    first.kill()
    first.wait()
    again = start("--background")
    time.sleep(1.5)
    assert again.poll() is None
    assert start().wait(10) == 0
