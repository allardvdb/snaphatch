# snaphatch app Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans (native execution, chosen because the tasks share interfaces closely). Steps use checkbox syntax for tracking.

**Goal:** Profiles, button gestures, scan history and a tray app on top of snaphatch.

**Architecture:** The bash engine does all scanning and records every attempt; a Qt app edits the same config files, starts scans through the `snaphatch` command and shows the history. Tasks 1-6 are the engine and can go upstream alone; tasks 7-10 are the app.

**Tech Stack:** bash, SANE `scanimage`, ImageMagick 7, Tesseract, ocrmypdf; Python 3 with PySide6 (Widgets, DBus, Network); pytest.

**Spec:** `docs/superpowers/specs/2026-12-29-snaphatch-app-design.md`

## Global Constraints

- Config and profile files are plain `KEY=value`, parsed, never sourced. `snaphatch.conf` keeps mode 600.
- Settings order: environment, then profile, then `snaphatch.conf`.
- No profile given: one searchable PDF per scan (or the same Paperless delivery), same name, same place. Existing engine tests keep passing.
- Never lose a scan: anything not delivered goes to `<documents>/snaphatch/failed/`.
- Never overwrite an existing file: add `-2`, `-3`, ...
- Tests never touch the real scanner, service, notifications or home folder.
- `-u low` is never used for notifications; no `created` field is sent to Paperless.

## Review Focus

1. Profile keys such as `NAME` or `FORMAT` already set in the user's environment must not leak into a scan (Task 1).
2. A profile name, file name or folder with spaces, `&`, `=`, quotes or non-ASCII characters works end to end (Tasks 1, 3, 7).
3. An unanswered notification must not hold the scan lock (Task 3).
4. An odd number of sides, or a blank back in the middle of a stack, keeps sheets paired correctly (Task 4).
5. A profile file that is broken or was deleted while the button or app still refers to it gives a clear error or falls back, never a crash (Tasks 1, 5, 8).

## Files

| File | Responsibility |
|---|---|
| `snaphatch-config.sh` | + profile loading and validation |
| `snaphatch-caps.sh` (new) | scanner capabilities: parse, nearest resolution, cache |
| `snaphatch-history.sh` (new) | attempt folders and records |
| `snaphatch-desktop.sh` (new) | notifications and "show in folder", shared by scan and poll |
| `snaphatch-image.sh` (new) | straighten, crop, rotate, colour, sheet pairing |
| `snaphatch-scan`, `snaphatch-poll`, `snaphatch` | orchestration, gestures, commands |
| `app/snaphatch_app/*.py` | the app |

---

### Task 1: Profiles in the config parser

**Files:** Modify `snaphatch-config.sh`, `snaphatch`. Test: `tests/test-profiles.sh`.

**Interfaces, produces:**
- `load_config [FILE]` unchanged; `SNAPHATCH_KEYS` gains `BUTTON_SINGLE BUTTON_DOUBLE BUTTON_TRIPLE OCR_LANGS`.
- `profiles_dir` prints `${XDG_CONFIG_HOME:-~/.config}/snaphatch/profiles`.
- `load_profile ID` sets `SNAPHATCH_<KEY>` for each known key not already set under that prefixed name (so `NAME`, `FORMAT` in the environment can't leak); returns 1 with `Error: ...` if the id is not `[a-z0-9-]+` or the file is missing.
- `validate_profile` checks the `SNAPHATCH_*` values; prints `Error: profile: <KEY> ...` and returns 1.
- `snaphatch profiles` prints `id<TAB>name` per line.

- [ ] Write tests: values with spaces, `=`, `&`, quotes; `NAME=evil FORMAT=png` in the environment is ignored while `SNAPHATCH_FORMAT=png` wins; ids `../x`, `A b`, empty and missing are rejected; each enum rejects `foo`; `JPEG_QUALITY` 0 and 101 rejected; `RESOLUTION=abc` rejected.
- [ ] Run `bash tests/test-profiles.sh`: fails. Implement. Run: passes. Commit.

### Task 2: Scanner capabilities

**Files:** Create `snaphatch-caps.sh`. Test: `tests/test-caps.sh`.

**Interfaces, produces:**
- `parse_resolutions` (stdin: `scanimage -A`) prints `range MIN MAX STEP` or `list V V ...`; status 1 if none.
- `nearest_resolution "SPEC" WANT` prints a supported dpi.
- `save_capabilities DEVICE OPTIONS_TEXT` writes `<state>/capabilities` with `DEVICE=`, `RESOLUTION=`, `OPTIONS=` (space-separated settable option names); keeps the old file when the text has no resolution.

- [ ] Tests: S1500 line `--resolution 50..600dpi (in steps of 1) [600]` gives `range 50 600 1`; `150|200|300|600dpi [300]` gives `list 150 200 300 600`; nearest of 1200 is 600, of 20 is 50, of 250 in the list is 200 (ties go down), range step 50 from 50 with 310 is 300.
- [ ] Red, implement, green, commit.

### Task 3: History, lock and notifications

**Files:** Create `snaphatch-history.sh`, `snaphatch-desktop.sh`; modify `snaphatch-scan`. Test: `tests/test-history.sh`, existing `tests/test-upload.sh`.

**Interfaces, produces:**
- Record keys: `START END SOURCE PROFILE PROFILE_NAME STATUS STAGE SIDES BLANKS ERROR NOTE PID DELIVERY` and repeated `FILE`. `STATUS` is `running`, `done` or `failed`. Times are epoch seconds. Newlines in values become spaces.
- `history_start`, `history_set KEY VALUE...`, `history_add_file PATH`, `history_get FILE KEY` (all values, one per line). The attempt folder is `$SNAPHATCH_ATTEMPT` if set, else `<state>/history/<YYYYmmdd-HHMMSS>-<random>`.
- `SNAPHATCH_SOURCE` is `button`, `app` or `command` (default).
- `show_in_folder PATH...` (FileManager1.ShowItems, else `xdg-open` on the folder); `final_notification ID RECORD` (Open, Show in folder, Open Paperless, View logs as they apply).
- Lock: `flock -n` on `<state>/lock`, taken before the button service is paused; background notification shells close its descriptor.

- [ ] Tests: success, empty feeder, jam and failed upload each leave the right record; `log` holds the output; a second scan while the lock is held exits 1 with `Error: A scan is already running` and never calls `systemctl stop`; a notification still waiting for a click doesn't block the next scan; SIGTERM during scanning keeps the scanned page in `failed/`.
- [ ] Red, implement, green (all existing suites too), commit.

### Task 4: Profile scanning

**Files:** Create `snaphatch-image.sh`; modify `snaphatch-scan`. Test: `tests/test-image.sh`, `tests/test-outputs.sh`.

**Interfaces, produces:**
- `sheet_of PAGE_NUMBER SIDES`, `partner_angle ANGLE` (180 to 180, 90 to 270), `detect_angle IMAGE` (prints an angle, or nothing below confidence 2), `resolve_angles FRONT BACK` (prints two angles; an empty one follows the other; both empty gives `0 0`).
- `fix_edges IMAGE`: straighten and crop. Method settled by Task 6.
- `apply_color IMAGE MODE`.
- `snaphatch-scan [--profile ID] [name]`.

- [ ] Tests with a fake scanner feeding 4 distinguishable sides, side 2 blank: PDF, TIFF and text by batch, sheet and side give 1, 2 and 3 files; JPG and PNG give 3 by side and 2 by sheet; the second sheet always holds sides 3 and 4; 3 sides (odd) works; `FILENAME` tokens; collisions add `-2`; output folder with spaces; an unwritable folder keeps files in `failed/`; an unsupported resolution is replaced and noted; an invalid profile never calls the scanner; Paperless uploads each file and keeps only the failed ones.
- [ ] Red, implement, green, commit.

### Task 5: Button gestures

**Files:** Modify `snaphatch-poll`, `snaphatch.service`, `justfile`, docs. Test: `tests/test-poll.sh`, `tests/test-install.sh`.

**Interfaces, produces:** `count_presses` (first press seen; counts more until 0.5 s without one, maximum 3); `gesture_profile N` (reads settings fresh; double and triple fall back to single; a missing profile falls back to none with a log line); `drain_presses`.

- [ ] Tests with a fake press sequence: 1, 2, 3, 4 presses give 1, 2, 3, 3; no waiting when double and triple are unset; changed settings apply on the next press; presses during a scan are dropped.
- [ ] Red, implement, green, `just test` all green, commit.

### Task 6: Bench test on the S1500 (needs the card in the feeder)

- [ ] With the owner's go-ahead, pause the service; capture the card (a) with `swdeskew` and `swcrop`, (b) without either. Measure size and tilt. Accept: complete, within 1 mm of 85.6 x 54 mm, tilt under 0.3 degrees.
- [ ] Put the winning method in `fix_edges`, add a synthetic regression test, re-check colour detection and rotation on both sides.
- [ ] Time one button check and confirm quick double taps are counted with the scanner reopened each time; otherwise add the held-open helper. Commit.

### Task 7: App data layer

**Files:** Create `app/snaphatch_app/{conf,profiles,history,caps,engine,desktop}.py`. Test: `app/tests/`.

**Interfaces, produces:**
- `ConfFile(path)`: `.get(key, default)`, `.set(key, value)`, `.unset(key)`, `.save()`; keeps comments and unknown lines, atomic, keeps mode (600 for new files).
- `Profile` (`id`, `name`, `get`, `set`, `save`), `ProfileStore(dir)`: `list()`, `get(id)`, `create(name)`, `duplicate(id)`, `delete(id)`, `ensure_starters()`; `OPTIONS` describes each key's values and default; `disabled_reason(profile, key)`.
- `Attempt` (`status` including `interrupted`, `files`, `missing`, `when`, ...), `HistoryStore(dir)`: `list()`, `remove(attempt)`, `import_existing(folders)` (once).
- `Capabilities.load()`: `.supports(dpi)`, `.choices()`, `.maximum`.
- `Engine`: `scan(profile_id, name="")`, `scanner_connected()`.
- `open_files(paths)`, `show_in_folder(paths)`, `set_autostart(bool)`.

- [ ] Tests: round trip of awkward values against the bash parser itself; starters created only when the folder has never existed; id uniqueness; dead process means interrupted; import runs once; removal never deletes scans.
- [ ] Red, implement, green, commit.

### Task 8: Window

**Files:** Create `app/snaphatch_app/{window,page_scan,page_history,page_profiles,page_settings}.py`. Test: `app/tests/test_window.py` (offscreen).

- [ ] Tests: editing every option writes the file; switching PDF to JPG shows the image split; deleting a button's profile asks for a replacement; a broken profile file is listed with an error; history rows open and show files; settings write the button mapping.
- [ ] Red, implement, green, look at real screenshots, commit.

### Task 9: Tray and start-up

**Files:** Create `app/snaphatch_app/{tray,__main__}.py`, `app/snaphatch-app.desktop`, icons.

- [ ] Tests: menu contents follow the profiles; changing file type, split or OCR edits the button's profile; a second start raises the first window; with no tray, closing the window quits.
- [ ] Red, implement, green, commit.

### Task 10: Packaging and acceptance

- [ ] PKGBUILDs for the engine and `snaphatch-app-git`; install locally; run the by-hand list in the spec with the owner; review the whole branch. Publishing, pushing and pull requests wait for the owner.
