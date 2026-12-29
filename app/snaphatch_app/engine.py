"""Start scans and see whether the scanner is there."""
import os
import shutil
import subprocess
from pathlib import Path

USB = Path("/sys/bus/usb/devices")


class Engine:
    def command(self) -> str | None:
        """The snaphatch command: on PATH, or beside this app: in a checkout,
        or in its own folder where `just install` puts it."""
        if found := shutil.which("snaphatch"):
            return found
        beside = Path(__file__).resolve().parents[2] / "snaphatch"
        return next((str(p) for p in (beside, beside / "snaphatch") if p.is_file() and os.access(p, os.X_OK)), None)

    def scan(self, profile_id: str = "", name: str = "") -> bool:
        """Start a scan on its own; it goes on if the app quits. Its progress
        and result show up in the history."""
        command = self.command()
        if not command:
            return False
        args = [command, "scan"]
        if profile_id:
            args += ["--profile", profile_id]
        if name:
            args += ["--", name] if name.startswith("-") else [name]
        subprocess.Popen(args, env={**os.environ, "SNAPHATCH_SOURCE": "app"}, start_new_session=True,
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return True

    def scanner_connected(self) -> bool:
        """Looks at USB only: asking the scanner would disturb the button service."""
        for device in USB.glob("*"):
            try:
                if (device / "idVendor").read_text().strip() == "04c5" \
                        and "ScanSnap" in (device / "product").read_text():
                    return True
            except OSError:
                continue
        return False

    def restart_button_service(self) -> None:
        if self.scanner_connected():
            subprocess.Popen(["systemctl", "--user", "restart", "--no-block", "snaphatch.service"],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
