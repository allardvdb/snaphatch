import os
import subprocess
import time
from pathlib import Path

import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox
from test_data import attempt

from snaphatch_app import paths
from snaphatch_app.__main__ import App
from snaphatch_app.profiles import OPTIONS


@pytest.fixture(scope="session")
def qt():
    app = QApplication.instance() or QApplication([])
    app.setQuitOnLastWindowClosed(False)
    return app


@pytest.fixture
def app(qt, monkeypatch):
    monkeypatch.setattr("snaphatch_app.engine.Engine.scanner_connected", lambda self: True)
    # Nothing may open a dialog that waits for a person
    monkeypatch.setattr(QMessageBox, "exec", lambda self: pytest.fail("unexpected dialog"))
    running = App(tray_available=True)
    yield running
    running.close()


def wait_until(condition, seconds=3):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QApplication.processEvents()
        if condition():
            return True
        time.sleep(0.02)
    return False


def profile_page(app, profile_id="document"):
    app.window.show_page("profiles")
    app.window.profiles.select(profile_id)
    return app.window.profiles


def pick(combo, value):
    index = combo.findData(value)
    assert index >= 0, f"{value} is not offered"
    combo.setCurrentIndex(index)
    combo.activated.emit(index)


def saved(profile_id, key):
    return app_store().get(profile_id).get(key)


def app_store():
    from snaphatch_app.profiles import ProfileStore
    return ProfileStore()


# --- profiles

def test_every_choice_is_written(app):
    page = profile_page(app)
    for option in OPTIONS:
        if option.kind == "choice":
            for value, _ in option.values:
                pick(page.editors[option.key], value)
                assert app_store().get("document").effective(option.key, paths.settings()) == value
    pick(page.editors["FORMAT"], "pdf")
    page.editors["SKIP_BLANK"].click()
    assert saved("document", "SKIP_BLANK") == "false"


def test_text_number_and_resolution(app):
    page = profile_page(app)
    for key, text in (("NAME", "Bills & co"), ("FILENAME", "{profile}-{date}"), ("OCR_LANGS", "eng")):
        page.editors[key].setText(text)
        page.editors[key].editingFinished.emit()
        assert saved("document", key) == text
    page.editors["RESOLUTION"].setCurrentText("317")
    page.editors["RESOLUTION"].lineEdit().editingFinished.emit()
    assert saved("document", "RESOLUTION") == "317"
    page.editors["JPEG_QUALITY"].setValue(77)
    assert saved("document", "JPEG_QUALITY") == "77"


def test_opening_a_profile_writes_nothing(app):
    before = {p.name: p.read_bytes() for p in paths.profiles_dir().iterdir()}
    for profile in ("document", "images", "id-card", "document"):
        profile_page(app, profile)
    assert {p.name: p.read_bytes() for p in paths.profiles_dir().iterdir()} == before


def test_a_bad_value_is_refused_and_put_back(app):
    page = profile_page(app)
    page.editors["OCR_LANGS"].setText("eng -x")
    page.editors["OCR_LANGS"].editingFinished.emit()
    assert saved("document", "OCR_LANGS") == ""
    assert page.message.text()
    page.editors["NAME"].setText("  ")
    page.editors["NAME"].editingFinished.emit()
    assert saved("document", "NAME") == "Document (PDF)"


def test_switching_to_images_offers_the_image_split(app):
    page = profile_page(app)
    assert page.editors["SPLIT"].isEnabled() and not page.editors["IMAGE_SPLIT"].isEnabled()
    pick(page.editors["FORMAT"], "jpg")
    assert not page.editors["SPLIT"].isEnabled() and page.editors["IMAGE_SPLIT"].isEnabled()
    assert page.editors["IMAGE_SPLIT"].currentData() == "side"
    assert page.editors["SPLIT"].toolTip()


def test_add_duplicate_delete(app, monkeypatch):
    page = profile_page(app)
    page.add()
    assert app_store().get("new-profile")
    assert page.current().id == "new-profile"
    page.duplicate()
    assert app_store().get("new-profile-copy")
    monkeypatch.setattr(page, "confirm_delete", lambda profile: True)
    page.delete()
    assert not app_store().get("new-profile-copy")


def test_deleting_a_button_profile_asks_for_another(app, monkeypatch):
    page = profile_page(app)
    asked = []
    monkeypatch.setattr(page, "confirm_delete", lambda profile: True)
    monkeypatch.setattr(page, "ask_replacement", lambda profile, others: asked.append(profile.id) or "images")
    page.delete()
    assert asked == ["document"]
    assert paths.settings().get("BUTTON_SINGLE") == "images"
    # Backing out keeps everything
    monkeypatch.setattr(page, "ask_replacement", lambda profile, others: None)
    page.select("images")
    page.delete()
    assert app_store().get("images")


def test_a_broken_profile_is_shown_with_its_problem(app):
    (paths.profiles_dir() / "broken.conf").write_text("FORMAT=gif\nRESOLUTION=lots\n")
    app.model.reload()
    page = profile_page(app, "broken")
    assert "FORMAT" in page.message.text()
    pick(page.editors["FORMAT"], "pdf")
    assert "RESOLUTION" in page.message.text()


def test_a_profile_deleted_elsewhere(app):
    page = profile_page(app)
    (paths.profiles_dir() / "document.conf").unlink()
    assert wait_until(lambda: page.current() and page.current().id != "document")
    assert not (paths.profiles_dir() / "document.conf").exists()


def test_no_profiles_at_all(app):
    for profile in paths.profiles_dir().iterdir():
        profile.unlink()
    app.model.reload()
    for page in ("profiles", "scan", "history", "settings"):
        app.window.show_page(page)
    assert app.window.profiles.current() is None


# --- scanning

def test_scan_with_the_chosen_profile(app, calls):
    page = app.window.scan
    app.window.show_page("scan")
    assert page.profile.currentData() == "document"
    pick(page.profile, "images")
    page.name.setText("receipt")
    QTest.mouseClick(page.button, Qt.LeftButton)
    assert calls(5) == ["snaphatch", "scan", "--profile", "images", "receipt"]
    assert page.name.text() == ""


def test_progress_and_result_appear(app, home):
    script = home / "snaphatch-scan"
    script.write_text("#!/bin/bash\nread -r -t 20 < <(sleep 20)\n")
    process = subprocess.Popen(["bash", str(script)])
    page = app.window.scan
    app.window.show_page("scan")
    try:
        time.sleep(0.2)
        folder = attempt("one", STATUS="running", PID=str(process.pid), STAGE="Feeding pages", PROFILE_NAME="Images")
        assert wait_until(lambda: "Feeding pages" in page.progress.text())
        assert not page.button.isEnabled()
        assert app.tray.state == "scanning"
        new = folder / "record.new"
        new.write_text(f"STATUS=done\nSTART=1000\nFILE={home}/x.jpg\n")
        new.replace(folder / "record")
        assert wait_until(lambda: page.button.isEnabled())
        assert "x.jpg" in page.result.text()
        assert app.tray.state == "ready"
    finally:
        process.kill()
        process.wait()


def test_a_scan_that_dies_is_noticed(app, home):
    script = home / "snaphatch-scan"
    script.write_text("#!/bin/bash\nread -r -t 20 < <(sleep 20)\n")
    process = subprocess.Popen(["bash", str(script)])
    time.sleep(0.2)
    attempt("one", STATUS="running", PID=str(process.pid))
    assert wait_until(lambda: app.tray.state == "scanning")
    process.kill()
    process.wait()
    assert wait_until(lambda: app.tray.state == "failed", 5)


def test_no_scanner(app, monkeypatch):
    monkeypatch.setattr("snaphatch_app.engine.Engine.scanner_connected", lambda self: False)
    app.model.check_scanner()
    assert app.tray.state == "disconnected"
    assert not app.window.scan.button.isEnabled()


# --- history

def test_history_rows_and_actions(app, home, calls):
    one, two = home / "a.jpg", home / "b.jpg"
    one.write_text("x")
    two.write_text("x")
    attempt("ok", [one, two, home / "gone.jpg"], START="1000", PROFILE="images", PROFILE_NAME="Images")
    attempt("bad", START="2000", STATUS="failed", ERROR="Error: jam")
    app.model.reload()
    page = app.window.history
    app.window.show_page("history")
    assert page.table.topLevelItemCount() == 2
    page.select("bad")
    assert "jam" in page.details.text()
    assert not page.open_button.isEnabled() and not page.folder_button.isEnabled()
    page.select("ok")
    assert page.files.count() == 3
    assert "missing" in page.files.item(2).text()
    page.folder_button.click()
    assert [c for c in calls(10) if c.startswith("file:")] == [f"file://{one}", f"file://{two}"]
    (home / "calls").unlink()
    page.files.setCurrentRow(1)
    page.open_button.click()
    assert calls(2) == ["xdg-open", str(two)]
    (home / "calls").unlink()
    page.again_button.click()
    assert calls(4) == ["snaphatch", "scan", "--profile", "images"]


def test_history_search_and_failures(app, home):
    attempt("ok", [home / "tax.pdf"], NAME="tax", PROFILE_NAME="Images")
    attempt("bad", STATUS="failed", ERROR="Error: jam")
    app.model.reload()
    page = app.window.history
    shown = lambda: sorted(page.table.topLevelItem(i).data(0, Qt.UserRole) for i in range(page.table.topLevelItemCount())
                           if not page.table.topLevelItem(i).isHidden())
    page.search.setText("TAX")
    assert shown() == ["ok"]
    page.search.setText("")
    page.only_failed.setChecked(True)
    assert shown() == ["bad"]


def test_remove_from_history_keeps_the_file(app, home):
    scan = home / "a.pdf"
    scan.write_text("x")
    attempt("ok", [scan])
    app.model.reload()
    page = app.window.history
    page.select("ok")
    page.remove_button.click()
    assert page.table.topLevelItemCount() == 0
    assert scan.exists()


# --- settings

def test_settings_are_written(app):
    page = app.window.settings
    app.window.show_page("settings")
    assert page.buttons["BUTTON_SINGLE"].currentData() == "document"
    pick(page.buttons["BUTTON_DOUBLE"], "images")
    assert paths.settings().get("BUTTON_DOUBLE") == "images"
    pick(page.buttons["BUTTON_DOUBLE"], "")
    assert paths.settings().get("BUTTON_DOUBLE") == ""
    pick(page.buttons["BUTTON_DOUBLE"], ":app")
    assert paths.settings().get("BUTTON_DOUBLE") == ":app"
    assert page.buttons["BUTTON_DOUBLE"].currentText() == "Open snaphatch"
    pick(page.buttons["BUTTON_TRIPLE"], ":nothing")
    assert page.buttons["BUTTON_TRIPLE"].currentText() == "Do nothing"
    page.fields["PAPERLESS_TOKEN"].setText("secret")
    page.fields["PAPERLESS_TOKEN"].editingFinished.emit()
    assert paths.settings().get("PAPERLESS_TOKEN") == "secret"
    assert os.stat(paths.settings_file()).st_mode & 0o777 == 0o600
    pick(page.notifications, "errors")
    assert paths.settings().get("NOTIFICATIONS") == "errors"
    page.start_at_login.click()
    from snaphatch_app import desktop
    assert desktop.autostart()


def test_outside_changes_show_up_and_are_kept(app):
    page = app.window.settings
    text = paths.settings_file().read_text()
    paths.settings_file().write_text(text + "# mine\nBUTTON_DOUBLE=images\n")
    assert wait_until(lambda: page.buttons["BUTTON_DOUBLE"].currentData() == "images")
    pick(page.buttons["BUTTON_TRIPLE"], "id-card")
    assert "# mine" in paths.settings_file().read_text()


# --- tray

def menu_texts(menu):
    return [a.text().replace("&&", "&") for a in menu.actions() if not a.isSeparator()]


def submenu(app, title):
    return next(a.menu() for a in app.tray.menu.actions() if a.menu() and a.text() == title)


def test_tray_menu(app, calls):
    assert menu_texts(app.tray.menu)[0] == "Scan now: Document (PDF)"
    assert menu_texts(submenu(app, "Scan with")) == ["Document (PDF)", "ID card", "Images"]
    app.tray.menu.actions()[0].trigger()
    assert calls(4) == ["snaphatch", "scan", "--profile", "document"]


def test_tray_button_can_do_something_else(app, calls):
    button = submenu(app, "Scan button")
    assert menu_texts(button) == ["Document (PDF)", "ID card", "Images", "Open snaphatch", "Do nothing"]
    next(a for a in button.actions() if a.text() == "Do nothing").trigger()
    assert paths.settings().get("BUTTON_SINGLE") == ":nothing"
    assert [a.text() for a in submenu(app, "Scan button").actions() if a.isChecked()] == ["Do nothing"]
    # Scanning from the menu still works, with the first profile
    assert menu_texts(app.tray.menu)[0] == "Scan now: Document (PDF)"
    assert submenu(app, "File type").isEnabled()


def test_tray_switches_the_button_profile_and_its_options(app):
    next(a for a in submenu(app, "Scan button").actions() if a.text() == "Images").trigger()
    assert paths.settings().get("BUTTON_SINGLE") == "images"
    assert menu_texts(app.tray.menu)[0] == "Scan now: Images"
    next(a for a in submenu(app, "File type").actions() if a.text() == "PNG image").trigger()
    assert saved("images", "FORMAT") == "png"
    split = submenu(app, "One document per")
    assert menu_texts(split) == ["Side", "Sheet"]
    split.actions()[1].trigger()
    assert saved("images", "IMAGE_SPLIT") == "sheet"
    color = submenu(app, "Color")
    assert menu_texts(color) == ["Automatic for each page", "Color", "Grayscale", "Black and white"]
    assert [a.isChecked() for a in color.actions()] == [True, False, False, False]
    color.actions()[3].trigger()
    assert saved("images", "COLOR") == "bw"
    assert submenu(app, "Color").actions()[3].isChecked()
    ocr = next(a for a in app.tray.menu.actions() if a.text() == "OCR")
    assert not ocr.isChecked()
    ocr.trigger()
    assert saved("images", "OCR") == "true"
    app.window.profiles.select("images")
    assert app.window.profiles.editors["FORMAT"].currentData() == "png"


def test_tray_names_with_an_ampersand(app):
    profile = app_store().get("document")
    profile.set("NAME", "Bills & co")
    profile.save()
    assert wait_until(lambda: menu_texts(app.tray.menu)[0] == "Scan now: Bills & co")


def test_open_last_scan(app, home, calls):
    scan = home / "last.pdf"
    scan.write_text("x")
    attempt("one", [scan])
    app.model.reload()
    action = next(a for a in app.tray.menu.actions() if a.text() == "Open last scan")
    assert action.isEnabled()
    action.trigger()
    assert calls(2) == ["xdg-open", str(scan)]
    scan.unlink()
    app.model.reload()
    assert not next(a for a in app.tray.menu.actions() if a.text() == "Open last scan").isEnabled()


def test_clicking_the_tray_opens_the_window_and_clears_the_failure(app):
    attempt("bad", STATUS="failed", ERROR="Error: jam")
    app.model.reload()
    assert app.tray.state == "failed"
    app.tray.clicked()
    assert app.window.isVisible()
    app.window.show_page("history")
    assert app.tray.state == "ready"


def test_an_old_failure_does_not_mark_the_tray(qt, monkeypatch, home):
    attempt("bad", STATUS="failed", ERROR="Error: jam")
    monkeypatch.setattr("snaphatch_app.engine.Engine.scanner_connected", lambda self: True)
    running = App(tray_available=True)
    assert running.tray.state == "ready"
    running.close()


def test_closing_the_window(app, qt, monkeypatch):
    app.window.show()
    app.window.close()
    assert not app.window.isVisible()
    assert not app.quitting
    alone = App(tray_available=False)
    alone.window.show()
    alone.window.close()
    assert alone.quitting
    assert "tray" in alone.window.settings.tray_note.text()
    alone.close()


# --- while a scan runs, or files change

def focus(app, editor):
    app.window.show()
    app.window.activateWindow()
    editor.setFocus()
    assert wait_until(editor.hasFocus)


def test_nothing_is_redrawn_when_nothing_changed(app):
    attempt("one")
    app.model.reload()
    seen = []
    app.model.historyChanged.connect(lambda: seen.append("history"))
    app.model.configChanged.connect(lambda: seen.append("config"))
    first = app.tray.menu.actions()[0]
    app.model.reload()
    app.model.reload_history()
    assert seen == []
    attempt("two", STATUS="failed")
    app.model.reload()
    assert seen == ["history"]
    # An open menu isn't replaced for news it doesn't show
    assert app.tray.menu.actions()[0] is first


def test_history_keeps_its_scroll_position_and_selection(app):
    for i in range(80):
        attempt(f"a{i:02}", START=str(1000 + i))
    app.model.reload()
    app.window.show()
    app.window.show_page("history")
    page = app.window.history
    page.select("a79")
    bar = page.table.verticalScrollBar()
    assert wait_until(lambda: bar.maximum() > 30)
    bar.setValue(30)
    attempt("new", START="5000")
    app.model.reload()
    QApplication.processEvents()
    assert abs(bar.value() - 30) <= 1
    assert page.table.currentItem().data(0, Qt.UserRole) == "a79"


def test_typing_is_not_overwritten(app):
    page = profile_page(app)
    resolution = page.editors["RESOLUTION"].lineEdit()
    focus(app, resolution)
    resolution.selectAll()
    QTest.keyClicks(resolution, "45")
    paths.settings_file().write_text(paths.settings_file().read_text() + "BUTTON_TRIPLE=images\n")
    app.model.reload()
    assert resolution.text() == "45"
    QTest.keyClicks(resolution, "0")
    QTest.keyClick(resolution, Qt.Key_Return)
    assert saved("document", "RESOLUTION") == "450"

    quality = page.editors["JPEG_QUALITY"]
    focus(app, quality)
    quality.selectAll()
    QTest.keyClicks(quality, "7")
    app.model.set_setting("BUTTON_TRIPLE", "")
    assert quality.cleanText() == "7"


def test_a_bad_resolution_is_put_back(app):
    page = profile_page(app)
    resolution = page.editors["RESOLUTION"].lineEdit()
    focus(app, resolution)
    resolution.selectAll()
    QTest.keyClicks(resolution, "lots")
    QTest.keyClick(resolution, Qt.Key_Return)
    assert resolution.text() == "300"
    assert page.message.text()


def test_paperless_images_have_no_ocr_choice(app):
    app.model.set_option("images", "OCR", "true")
    app.model.set_option("images", "DELIVERY", "paperless-api")
    page = profile_page(app, "images")
    assert not page.editors["OCR"].isEnabled()
    assert not page.editors["OCR"].isChecked()
    assert "Paperless" in page.editors["OCR"].toolTip()
    app.model.set_setting("BUTTON_SINGLE", "images")
    ocr = next(a for a in app.tray.menu.actions() if a.text() == "OCR")
    assert not ocr.isEnabled() and not ocr.isChecked()
