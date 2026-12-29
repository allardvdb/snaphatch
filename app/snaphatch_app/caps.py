"""What the scanner can do, as last seen by the scripts (snaphatch-caps.sh)."""
from dataclasses import dataclass

from . import paths
from .conf import ConfFile

COMMON = (75, 100, 150, 200, 240, 300, 400, 600, 1200)


@dataclass
class Capabilities:
    device: str = ""
    values: tuple[int, ...] = ()  # every supported dpi; empty when unknown

    @classmethod
    def load(cls) -> "Capabilities":
        conf = ConfFile(paths.state_dir() / "capabilities")
        kind, *numbers = conf.get("RESOLUTION").split() or [""]
        values: tuple[int, ...] = ()
        try:
            if kind == "range":
                low, high, step = map(int, numbers)
                values = tuple(range(low, high + 1, max(step, 1)))
            elif kind == "list":
                values = tuple(sorted(map(int, numbers)))
        except ValueError:
            pass
        return cls(conf.get("DEVICE"), values)

    @property
    def model(self) -> str:
        """fujitsu:ScanSnap S1500:262571 -> ScanSnap S1500"""
        parts = self.device.split(":")
        return parts[1] if len(parts) > 1 else self.device

    @property
    def maximum(self) -> int | None:
        return self.values[-1] if self.values else None

    def supports(self, dpi: int) -> bool:
        return not self.values or dpi in self.values

    def choices(self) -> list[int]:
        """Values worth offering; anything supported can be typed."""
        if not self.values:
            return [150, 200, 300, 400, 600]
        if len(self.values) <= 12:
            return list(self.values)
        return sorted({v for v in COMMON if v in self.values} | {self.values[-1]})
