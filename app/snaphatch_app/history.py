"""Past scans: one folder per attempt, written by snaphatch-scan."""
import os
import shutil
from dataclasses import dataclass, field
from pathlib import Path

from . import paths
from .conf import ConfFile

SCAN_TYPES = {".pdf", ".jpg", ".jpeg", ".png", ".tiff", ".tif", ".txt"}


def _number(text: str) -> int:
    try:
        return int(text)
    except ValueError:
        return 0


def _is_scan_process(pid: str) -> bool:
    """Whether PID is a running snaphatch-scan, not another program that got
    its number later."""
    try:
        return b"snaphatch-scan" in Path("/proc", str(_number(pid)), "cmdline").read_bytes()
    except OSError:
        return False


@dataclass
class Attempt:
    folder: Path
    status: str = ""  # running, done, failed or interrupted
    start: int = 0
    source: str = ""
    profile: str = ""
    profile_name: str = ""
    name: str = ""
    stage: str = ""
    sides: int = 0
    blanks: int = 0
    delivery: str = ""
    error: str = ""
    note: str = ""
    pid: str = ""
    files: list[Path] = field(default_factory=list)

    @property
    def id(self) -> str:
        return self.folder.name

    @property
    def log(self) -> Path:
        return self.folder / "log"

    @property
    def existing(self) -> list[Path]:
        return [f for f in self.files if f.exists()]

    @property
    def missing(self) -> list[Path]:
        return [f for f in self.files if not f.exists()]


def read_attempt(folder: Path) -> Attempt:
    conf = ConfFile(folder / "record")
    attempt = Attempt(
        folder, status=conf.get("STATUS"), start=_number(conf.get("START")), source=conf.get("SOURCE"),
        profile=conf.get("PROFILE"), profile_name=conf.get("PROFILE_NAME"), name=conf.get("NAME"),
        stage=conf.get("STAGE"), sides=_number(conf.get("SIDES")), blanks=_number(conf.get("BLANKS")),
        delivery=conf.get("DELIVERY"), error=conf.get("ERROR"), note=conf.get("NOTE"), pid=conf.get("PID"),
        files=[Path(f) for f in conf.get_all("FILE")])
    if attempt.status == "running" and not _is_scan_process(attempt.pid):
        attempt.status = "interrupted"
        attempt.error = attempt.error or "The scan was interrupted."
    return attempt


class HistoryStore:
    def __init__(self):
        self._cache: dict[str, tuple[int, Attempt]] = {}

    def list(self) -> list[Attempt]:
        """Newest first. Finished records don't change, so each is read once."""
        found = {}
        try:
            entries = list(os.scandir(paths.history_dir()))
        except OSError:
            entries = []
        for entry in entries:
            try:
                stamp = os.stat(os.path.join(entry.path, "record")).st_mtime_ns
            except OSError:
                continue
            known = self._cache.get(entry.name)
            if not known or known[0] != stamp or known[1].status == "running":
                known = (stamp, read_attempt(Path(entry.path)))
            found[entry.name] = known
        self._cache = found
        return sorted((a for _, a in found.values()), key=lambda a: (a.start, a.id), reverse=True)

    def remove(self, attempt: Attempt) -> None:
        """Forget it; the scanned files stay."""
        shutil.rmtree(attempt.folder, ignore_errors=True)

    def import_existing(self) -> int:
        """List scans made before there was a history, once."""
        marker = paths.history_dir() / ".imported"
        if marker.exists():
            return 0
        known = {f for a in self.list() for f in a.files}
        count = 0
        for folder in (paths.documents_dir() / "scanner-inbox", paths.output_dir()):
            for path in sorted(folder.glob("*")):
                if path in known or path.suffix.lower() not in SCAN_TYPES or not path.is_file():
                    continue
                count += 1
                record = ConfFile(paths.history_dir() / f"import-{count:05}" / "record")
                for key, value in (("SOURCE", "import"), ("STATUS", "done"), ("NAME", path.stem),
                                   ("DELIVERY", "folder"), ("START", str(int(path.stat().st_mtime))),
                                   ("FILE", str(path))):
                    record.set(key, value)
                record.save()
        marker.parent.mkdir(parents=True, exist_ok=True)
        marker.touch()
        return count
