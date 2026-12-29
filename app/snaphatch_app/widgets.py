"""Small helpers shared by the pages."""
from datetime import date, datetime, timedelta

from PySide6.QtCore import QLocale
from PySide6.QtGui import QPalette
from PySide6.QtWidgets import QComboBox, QLabel, QLineEdit


class Combo(QComboBox):
    """Doesn't change when the page is scrolled with the pointer over it."""

    def wheelEvent(self, event):
        if self.view().isVisible():
            super().wheelEvent(event)
        else:
            event.ignore()

    def fill(self, items, current):
        """(value, label) pairs; `current` is selected, or nothing if it isn't there."""
        if [(self.itemData(i), self.itemText(i)) for i in range(self.count())] != list(items):
            self.clear()
            for value, label in items:
                self.addItem(label, value)
        self.setCurrentIndex(self.findData(current))


def being_typed(editor):
    """Whether someone is in the middle of typing in it."""
    edit = editor if isinstance(editor, QLineEdit) else editor.findChild(QLineEdit)
    return edit.isModified() and (edit.hasFocus() or editor.hasFocus())


def stop_typing(editor):
    """Let what was typed be replaced."""
    edit = editor if isinstance(editor, QLineEdit) else editor.findChild(QLineEdit)
    edit.setModified(False)


def set_text(edit, text):
    """Update a line edit, unless something is being typed there."""
    if not being_typed(edit) and edit.text() != text:
        edit.setText(text)


def small(text=""):
    label = QLabel(text, wordWrap=True)
    font = label.font()
    font.setPointSizeF(font.pointSizeF() * 0.9)
    label.setFont(font)
    palette = label.palette()
    color = palette.color(QPalette.ColorRole.WindowText)
    color.setAlphaF(0.7)
    palette.setColor(QPalette.ColorRole.WindowText, color)
    label.setPalette(palette)
    return label


def heading(text):
    label = QLabel(text)
    font = label.font()
    font.setBold(True)
    label.setFont(font)
    return label


def when(seconds):
    """Today 10:32, Yesterday 9:15, or a full date."""
    if not seconds:
        return ""
    moment = datetime.fromtimestamp(seconds)
    time = QLocale().toString(moment.time(), QLocale.FormatType.ShortFormat)
    if moment.date() == date.today():
        return f"Today {time}"
    if moment.date() == date.today() - timedelta(days=1):
        return f"Yesterday {time}"
    return f"{QLocale().toString(moment.date(), QLocale.FormatType.ShortFormat)} {time}"


def outcome(attempt):
    """One line on how a scan ended."""
    if attempt.status == "running":
        return attempt.stage or "Scanning…"
    if attempt.status in ("failed", "interrupted"):
        return (attempt.error or "Failed").removeprefix("Error: ")
    if attempt.delivery.startswith("paperless"):
        return f"{attempt.name}, sent to Paperless"
    if len(attempt.files) > 1:
        return f"{attempt.files[0].name} and {len(attempt.files) - 1} more"
    return attempt.files[0].name if attempt.files else attempt.name
