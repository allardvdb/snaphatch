import os
import stat
import subprocess
import time

import pytest
from conftest import REPO

from snaphatch_app import desktop, paths
from snaphatch_app.caps import Capabilities
from snaphatch_app.conf import ConfFile
from snaphatch_app.engine import Engine
from snaphatch_app.history import HistoryStore
from snaphatch_app.profiles import OPTIONS, ProfileStore


def bash(script, *args):
    lib = REPO / "snaphatch-config.sh"
    return subprocess.run(["bash", "-c", f'source "{lib}"; {script}', "_", *args],
                          capture_output=True, text=True).stdout


# --- settings files

def test_conf_keeps_what_it_does_not_know(home):
    path = home / "a.conf"
    path.write_text("# note\nBUTTON_SINGLE=old\nOTHER=1\ngarbage\n")
    conf = ConfFile(path)
    conf.set("BUTTON_SINGLE", "new")
    conf.set("NEW", "x")
    conf.unset("MISSING")
    conf.save()
    assert path.read_text() == "# note\nBUTTON_SINGLE=new\nOTHER=1\ngarbage\nNEW=x\n"
    conf.unset("OTHER")
    conf.save()
    assert "OTHER" not in path.read_text()


def test_new_conf_is_private_and_mode_is_kept(home):
    path = home / "sub" / "b.conf"
    conf = ConfFile(path)
    conf.set("PAPERLESS_TOKEN", "t")
    conf.save()
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    path.chmod(0o640)
    conf.set("A", "1")
    conf.save()
    assert stat.S_IMODE(path.stat().st_mode) == 0o640


@pytest.mark.parametrize("value", [
    "plain", "with spaces ", ' "quoted" ', '"all quoted"', "'single'", '"', "a=b & c", "é ünï", "$HOME `x`", ""])
def test_the_engine_reads_what_the_app_writes(value):
    store = ProfileStore()
    profile = store.create("Awkward")
    profile.set("NAME", value)
    profile.save()
    assert ProfileStore().get(profile.id).get("NAME") == value
    if value:
        assert bash('load_profile "$1"; printf %s "$SNAPHATCH_NAME"', profile.id) == value


def test_a_line_break_cannot_add_a_setting():
    profile = ProfileStore().create("x")
    profile.set("NAME", "a\nOUTPUT_DIR=/etc")
    profile.save()
    assert ProfileStore().get(profile.id).get("OUTPUT_DIR") == ""


# --- profiles

def test_starters_only_once():
    store = ProfileStore()
    assert store.ensure_starters()
    assert [p.name for p in store.list()] == ["Document (PDF)", "ID card", "Images"]
    assert paths.settings().get("BUTTON_SINGLE") == "document"
    for profile in store.list():
        store.delete(profile.id)
    assert not store.ensure_starters()
    assert store.list() == []


def test_starters_leave_a_chosen_button_alone():
    conf = paths.settings()
    conf.set("BUTTON_SINGLE", "mine")
    conf.save()
    ProfileStore().ensure_starters()
    assert paths.settings().get("BUTTON_SINGLE") == "mine"


def test_ids_are_unique_and_valid():
    store = ProfileStore()
    ids = [store.create(n).id for n in ("Bills & co", "Bills & co", "Été!", "日本", "日本")]
    assert ids == ["bills-co", "bills-co-2", "ete", "profile", "profile-2"]


def test_duplicate_and_rename_keep_the_id():
    store = ProfileStore()
    one = store.create("One")
    one.set("FORMAT", "png")
    one.save()
    two = store.duplicate(one.id)
    assert (two.name, two.get("FORMAT")) == ("One (copy)", "png")
    two.set("NAME", "Renamed")
    two.save()
    assert store.get(two.id).name == "Renamed"


def test_every_offered_value_is_accepted_by_the_engine():
    profile = ProfileStore().create("all")
    for option in OPTIONS:
        for value, _label in option.values:
            profile.set(option.key, value)
            profile.save()
            out = bash('load_profile all && validate_profile', "all")
            assert out == "", f"{option.key}={value}: {out}"


def test_every_engine_key_has_an_option():
    keys = bash('echo "$PROFILE_KEYS"').split()
    assert sorted(o.key for o in OPTIONS) == sorted(keys)


def test_a_broken_profile_is_reported():
    store = ProfileStore()
    profile = store.create("Bad")
    profile.set("FORMAT", "gif")
    profile.save()
    assert "FORMAT" in store.get("bad").problem()
    assert store.create("Fine").problem() == ""


def test_effective_values_follow_the_engine():
    profile = ProfileStore().create("x")
    conf = paths.settings()
    assert profile.effective("OCR", conf) == "true"
    profile.set("FORMAT", "jpg")
    assert profile.effective("OCR", conf) == "false"
    conf.set("PAPERLESS_URL", "https://p")
    conf.set("PAPERLESS_TOKEN", "t")
    conf.set("COLOR_DETECT", "false")
    assert profile.effective("DELIVERY", conf) == "paperless-api"
    assert profile.effective("COLOR", conf) == "gray"


def test_options_that_do_not_apply():
    conf = paths.settings()
    profile = ProfileStore().create("x")
    assert profile.disabled_reason("SPLIT", conf) == ""
    assert profile.disabled_reason("IMAGE_SPLIT", conf)
    profile.set("FORMAT", "png")
    assert profile.disabled_reason("SPLIT", conf)
    assert profile.disabled_reason("JPEG_QUALITY", conf)
    profile.set("DELIVERY", "paperless-api")
    assert profile.disabled_reason("OUTPUT_DIR", conf)


# --- history

def attempt(name, files=(), **values):
    folder = paths.history_dir() / name
    folder.mkdir(parents=True)
    values = {"STATUS": "done", "START": "1000", **values}
    text = "".join(f"{k}={v}\n" for k, v in values.items()) + "".join(f"FILE={f}\n" for f in files)
    (folder / "record").write_text(text)
    (folder / "log").write_text("log\n")
    return folder


def test_history_is_newest_first_and_knows_missing_files(home):
    here = home / "a b.pdf"
    here.write_text("x")
    attempt("one", [here, home / "gone.pdf"], START="1000")
    attempt("two", START="2000", STATUS="failed", ERROR="No pages")
    items = HistoryStore().list()
    assert [a.id for a in items] == ["two", "one"]
    assert items[0].error == "No pages"
    assert items[1].existing == [here]
    assert items[1].missing == [home / "gone.pdf"]


def test_a_running_record_without_its_process_was_interrupted(home):
    dead = subprocess.Popen(["true"])
    dead.wait()
    attempt("dead", STATUS="running", PID=str(dead.pid))
    # A live process that isn't a scan: the number was used again
    attempt("reused", STATUS="running", PID=str(os.getpid()))
    script = home / "snaphatch-scan"
    script.write_text("#!/bin/bash\nread -r -t 20 < <(sleep 20)\n")
    live = subprocess.Popen(["bash", str(script)])
    try:
        attempt("live", STATUS="running", PID=str(live.pid))
        time.sleep(0.2)
        assert {a.id: a.status for a in HistoryStore().list()} == {
            "dead": "interrupted", "reused": "interrupted", "live": "running"}
    finally:
        live.kill()
        live.wait()


def test_a_half_made_or_broken_record_is_no_problem():
    (paths.history_dir() / "empty").mkdir(parents=True)
    attempt("odd", START="soon", SIDES="x")
    assert [a.id for a in HistoryStore().list()] == ["odd"]


def test_changes_are_noticed():
    store = HistoryStore()
    folder = attempt("one", STATUS="failed")
    assert store.list()[0].status == "failed"
    new = folder / "record.new"
    new.write_text("STATUS=done\nSTART=1000\n")
    new.replace(folder / "record")
    assert store.list()[0].status == "done"


def test_removing_an_entry_keeps_its_files(home):
    scan = home / "keep.pdf"
    scan.write_text("x")
    attempt("one", [scan])
    store = HistoryStore()
    store.remove(store.list()[0])
    assert store.list() == []
    assert scan.exists()


def test_existing_scans_are_imported_once(home):
    old = home / "Docs" / "scanner-inbox"
    new = home / "Docs" / "snaphatch"
    for folder in (old, new, new / "failed"):
        folder.mkdir(parents=True)
    for path in (old / "a.pdf", new / "b.jpg", new / "known.pdf", new / "failed" / "f.pdf", old / "note.doc"):
        path.write_text("x")
    os.utime(old / "a.pdf", (5000, 5000))
    attempt("known", [new / "known.pdf"])
    store = HistoryStore()
    assert store.import_existing() == 2
    imported = {a.existing[0].name: a for a in store.list() if a.source == "import"}
    assert sorted(imported) == ["a.pdf", "b.jpg"]
    assert imported["a.pdf"].start == 5000
    for a in store.list():
        store.remove(a)
    assert store.import_existing() == 0


# --- scanner, engine, desktop

def test_capabilities():
    assert Capabilities.load().choices() == [150, 200, 300, 400, 600]
    path = paths.state_dir() / "capabilities"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("DEVICE=fujitsu:ScanSnap S1500:1\nRESOLUTION=range 50 600 1\nOPTIONS=swcrop\n")
    caps = Capabilities.load()
    assert (caps.model, caps.maximum) == ("ScanSnap S1500", 600)
    assert caps.supports(317) and not caps.supports(1200)
    assert caps.choices() == [75, 100, 150, 200, 240, 300, 400, 600]
    path.write_text("RESOLUTION=list 150 300 1200\n")
    caps = Capabilities.load()
    assert caps.choices() == [150, 300, 1200]
    assert not caps.supports(200)
    path.write_text("RESOLUTION=range x\n")
    assert Capabilities.load().maximum is None


def test_scan_starts_the_command(calls):
    Engine().scan("images", "my name")
    assert calls(5) == ["snaphatch", "scan", "--profile", "images", "my name"]


def test_a_name_that_looks_like_an_option(calls):
    Engine().scan("", "-x")
    assert calls(4) == ["snaphatch", "scan", "--", "-x"]


def test_show_in_folder_selects_the_files(home, calls):
    desktop.show_in_folder([home / "a b&é.pdf"])
    lines = calls(9)
    assert "ShowItems" in lines
    assert f"file://{home}/a%20b%26%C3%A9.pdf" in lines


def test_autostart(home):
    assert not desktop.autostart()
    desktop.set_autostart(True)
    entry = home / "config" / "autostart" / "snaphatch-app.desktop"
    assert "--background" in entry.read_text()
    assert desktop.autostart()
    desktop.set_autostart(False)
    assert not entry.exists()


def test_command_is_a_program_not_the_folder_of_that_name(tmp_path, monkeypatch):
    """~/.local/lib holds the folder snaphatch beside snaphatch-app."""
    from snaphatch_app import engine
    monkeypatch.setattr(engine.shutil, "which", lambda name: None)
    package = tmp_path / "lib/snaphatch-app/snaphatch_app"
    package.mkdir(parents=True)
    (tmp_path / "lib/snaphatch").mkdir()
    monkeypatch.setattr(engine, "__file__", str(package / "engine.py"))
    assert engine.Engine().command() is None
    assert not engine.Engine().scan("document")
    program = tmp_path / "lib/snaphatch/snaphatch"
    program.write_text("#!/bin/sh\n")
    program.chmod(0o755)
    assert engine.Engine().command() == str(program)
