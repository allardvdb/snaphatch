"""Scan profiles: one KEY=value file each, read by snaphatch-scan."""
import re
import unicodedata
from dataclasses import dataclass

from . import paths
from .conf import ConfFile


# What the scanner button can do besides scanning with a profile, as
# snaphatch-poll knows it. Profile ids have no colon.
BUTTON_ACTIONS = ((":app", "Open snaphatch"), (":nothing", "Do nothing"))


@dataclass(frozen=True)
class Option:
    key: str
    label: str
    kind: str  # text, choice, switch, number, folder or resolution
    values: tuple[tuple[str, str], ...] = ()
    hint: str = ""


SWITCH = (("true", "On"), ("false", "Off"))
IMAGES = ("jpg", "png")

# In the order the editor shows them. The keys, values and defaults are those
# of snaphatch-config.sh and apply_settings in snaphatch-scan.
OPTIONS = (
    Option("NAME", "Name", "text"),
    Option("FORMAT", "File type", "choice", (
        ("pdf", "PDF"), ("jpg", "JPG image"), ("png", "PNG image"), ("tiff", "TIFF"), ("text", "Text only"))),
    Option("SPLIT", "One document per", "choice", (
        ("batch", "Batch: everything in one file"), ("sheet", "Sheet: front and back together"),
        ("side", "Side: every side on its own"))),
    Option("IMAGE_SPLIT", "One image per", "choice", (
        ("side", "Side: every side on its own"), ("sheet", "Sheet: front above back"))),
    Option("OCR", "Recognize text (OCR)", "switch", SWITCH,
           "PDFs become searchable; images get a text file beside them."),
    Option("OCR_LANGS", "Text languages", "text", (), "Tesseract codes joined by +, such as eng+nld."),
    Option("DELIVERY", "Send to", "choice", (
        ("folder", "A folder"), ("paperless-api", "Paperless"), ("paperless-folder", "Paperless folder"))),
    Option("OUTPUT_DIR", "Folder", "folder"),
    Option("FILENAME", "File name", "text", (), "{date}, {time} and {profile} are filled in."),
    Option("SIDES", "Sides", "choice", (("both", "Both sides"), ("front", "Front only"))),
    Option("RESOLUTION", "Resolution", "resolution"),
    Option("COLOR", "Color", "choice", (
        ("auto", "Automatic for each page"), ("color", "Color"), ("gray", "Grayscale"), ("bw", "Black and white"))),
    Option("JPEG_QUALITY", "Image quality", "number", (), "1 to 100; higher is sharper and larger."),
    Option("SKIP_BLANK", "Remove blank sides", "switch", SWITCH),
    Option("STRAIGHTEN", "Straighten", "switch", SWITCH),
    Option("CROP", "Crop to", "choice", (
        ("auto", "The paper"), ("card", "A card (ID, bank card)"), ("a4", "A4"), ("letter", "Letter"),
        ("none", "Don't crop"))),
    Option("ROTATE", "Turn", "choice", (
        ("auto", "Automatic, by the text"), ("0", "Don't turn"), ("90", "90° clockwise"), ("180", "180°"),
        ("270", "90° counterclockwise"))),
)
BY_KEY = {option.key: option for option in OPTIONS}
VALID_ID = re.compile(r"[a-z0-9][a-z0-9-]*")

PATTERNS = {
    "RESOLUTION": re.compile(r"[1-9][0-9]{1,4}"),
    "JPEG_QUALITY": re.compile(r"[1-9][0-9]?|100"),
    "OCR_LANGS": re.compile(r"[A-Za-z0-9_]+(\+[A-Za-z0-9_]+)*"),
    "OUTPUT_DIR": re.compile(r"/.*"),
}


def valid_value(key: str, value: str) -> bool:
    """The rules of validate_profile in snaphatch-config.sh."""
    if BY_KEY[key].values:
        return value in dict(BY_KEY[key].values)
    return key not in PATTERNS or PATTERNS[key].fullmatch(value) is not None


class Profile:
    def __init__(self, profile_id: str):
        self.id = profile_id
        self.conf = ConfFile(paths.profiles_dir() / f"{profile_id}.conf")

    @property
    def name(self) -> str:
        return self.get("NAME") or self.id

    def get(self, key: str) -> str:
        return self.conf.get(key)

    def set(self, key: str, value: str) -> None:
        self.conf.set(key, value)

    def unset(self, key: str) -> None:
        self.conf.unset(key)

    def save(self) -> None:
        self.conf.save()

    def effective(self, key: str, settings: ConfFile) -> str:
        """The value a scan would use, including the default when it isn't set."""
        if key == "OCR" and self._paperless_image(settings):
            return "false"
        value = self.get(key)
        if value:
            return value
        if key == "DELIVERY":
            if settings.get("PAPERLESS_URL") and settings.get("PAPERLESS_TOKEN"):
                return "paperless-api"
            return "paperless-folder" if settings.get("PAPERLESS_CONSUME_DIR") else "folder"
        if key == "OCR":
            to_folder = self.effective("DELIVERY", settings) == "folder"
            return "true" if to_folder and self.effective("FORMAT", settings) == "pdf" else "false"
        if key == "COLOR":
            return "auto" if settings.get("COLOR_DETECT", "true") == "true" else "gray"
        if key == "JPEG_QUALITY":
            searchable = self.effective("OCR", settings) == "true" and self.effective("FORMAT", settings) == "pdf"
            return "60" if searchable else settings.get("JPEG_QUALITY") or "85"
        if key == "OUTPUT_DIR":
            return str(paths.output_dir())
        return {
            "NAME": self.id, "FORMAT": "pdf", "SPLIT": "batch", "IMAGE_SPLIT": "side", "SIDES": "both",
            "RESOLUTION": "300", "FILENAME": "scan-{date}-{time}", "SKIP_BLANK": "true", "STRAIGHTEN": "true",
            "CROP": "auto", "ROTATE": "auto", "OCR_LANGS": settings.get("OCR_LANGS") or "nld+eng",
        }[key]

    def _paperless_image(self, settings: ConfFile) -> bool:
        return self.effective("DELIVERY", settings) != "folder" \
            and self.effective("FORMAT", settings) in (*IMAGES, "tiff")

    def disabled_reason(self, key: str, settings: ConfFile) -> str:
        """Why an option has no effect with the others as they are; empty if it has."""
        file_type = self.effective("FORMAT", settings)
        ocr = self.effective("OCR", settings) == "true"
        if key == "SPLIT" and file_type in IMAGES:
            return "Images hold one side or one sheet."
        if key == "IMAGE_SPLIT" and file_type not in IMAGES:
            return "Only for JPG and PNG."
        if key == "OCR" and file_type == "text":
            return "Text always needs it."
        if key == "OCR" and self._paperless_image(settings):
            return "Paperless recognizes the text itself."
        if key == "OCR_LANGS" and not ocr and file_type != "text":
            return "Text recognition is off."
        if key == "JPEG_QUALITY" and file_type not in ("jpg", "pdf"):
            return "Only for JPG and PDF."
        if key == "OUTPUT_DIR" and self.effective("DELIVERY", settings) != "folder":
            return "Goes to Paperless."
        return ""

    def problem(self) -> str:
        """What snaphatch-scan would refuse, or empty."""
        for option in OPTIONS:
            value = self.get(option.key)
            if value and not valid_value(option.key, value):
                return f"{option.label} ({option.key}) has an unusable value: {value}"
        return ""


class ProfileStore:
    def list(self) -> list[Profile]:
        found = [Profile(f.stem) for f in paths.profiles_dir().glob("*.conf") if VALID_ID.fullmatch(f.stem)]
        return sorted(found, key=lambda p: (p.name.casefold(), p.id))

    def get(self, profile_id: str) -> Profile | None:
        if not VALID_ID.fullmatch(profile_id or ""):
            return None
        return Profile(profile_id) if (paths.profiles_dir() / f"{profile_id}.conf").is_file() else None

    def _new_id(self, name: str) -> str:
        ascii_name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
        base = re.sub(r"[^a-z0-9]+", "-", ascii_name).strip("-") or "profile"
        new, n = base, 2
        while (paths.profiles_dir() / f"{new}.conf").exists():
            new, n = f"{base}-{n}", n + 1
        return new

    def create(self, name: str, **values: str) -> Profile:
        profile = Profile(self._new_id(name))
        profile.set("NAME", name)
        for key, value in values.items():
            profile.set(key, value)
        profile.save()
        return profile

    def duplicate(self, profile_id: str) -> Profile:
        source = Profile(profile_id)
        name = f"{source.name} (copy)"
        values = {o.key: source.get(o.key) for o in OPTIONS if o.key != "NAME" and source.get(o.key)}
        return self.create(name, **values)

    def delete(self, profile_id: str) -> None:
        (paths.profiles_dir() / f"{profile_id}.conf").unlink(missing_ok=True)

    def ensure_starters(self) -> bool:
        """On the very first start, three ordinary profiles to begin with."""
        if paths.profiles_dir().exists():
            return False
        document = self.create("Document (PDF)")
        document.conf.path.rename(paths.profiles_dir() / "document.conf")
        self.create("Images", FORMAT="jpg", IMAGE_SPLIT="side", DELIVERY="folder")
        self.create("ID card", FORMAT="jpg", IMAGE_SPLIT="side", COLOR="color", CROP="card", DELIVERY="folder")
        settings = paths.settings()
        if not settings.get("BUTTON_SINGLE"):
            settings.set("BUTTON_SINGLE", "document")
            settings.save()
        return True
