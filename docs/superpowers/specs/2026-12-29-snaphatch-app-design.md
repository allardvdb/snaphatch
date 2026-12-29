# snaphatch app: design

2026-12-29. Status: approved by the owner 2026-12-29, with resolution detection and fully user-defined profiles confirmed.

Items marked **[call]** are the author's choices, not something the owner asked for.

## Why

After a scan, the owner couldn't tell where the file had gone once the notification disappeared, and got one PDF when they wanted each side as its own image. snaphatch has one fixed way of scanning, no record of past scans, and no interface. The goal is something usable as a full ScanSnap client: pick how to scan, press the button or click, and find the result later.

## Goals

1. A tray icon that works on KDE, GNOME and other desktops, with a right-click menu to switch profile, change common options, scan now, and open the window or settings.
2. A window (opened by clicking the tray icon) with Scan, History, Profiles and Settings.
3. Named profiles: destination, file type, quality, OCR, and one document per batch, per sheet or per side.
4. A profile per button gesture: single, double and triple press.
5. A history of every scan and failed attempt, which can open the files or show them selected in the file manager.
6. Straight, complete, right-way-up images, including small items such as ID cards.

## Not goals

- Long press. The S1500 reports one pulse per press and nothing about how long it was held (measured 2026-12-29), so it can't be told from a tap.
- Scanners that SANE's `fujitsu` backend doesn't support; Wi-Fi scanning; editing or annotating pages.
- A page preview before saving.

## This would be a failure even if it "works"

- A scan is lost, or its location can't be found from the app.
- The button stops working because the window is closed, the app isn't running, or the desktop has no tray.
- Someone who installs the new snaphatch and never makes a profile stops getting what they get today: one searchable PDF per scan, or the same Paperless delivery, in the same place.

## Approaches considered

| Approach | Trade-off |
|---|---|
| **Build on snaphatch (chosen by the owner)** | Keeps its safeguards and upstream fixes, and engine changes can go upstream. More bash to maintain. |
| Standalone Python app | Cleaner code, but duplicates snaphatch and competes with it for the scanner. |

## Shape

```
 scanner button                      tray icon + window
       |                                    |
 snaphatch.service (snaphatch-poll)   snaphatch-app (Python, Qt)
       |  gesture -> profile                |  "Scan now" -> profile
       +----------> snaphatch-scan --profile ID <-----------+
                          |
             files, history record, notification
```

**The engine (existing bash) does all scanning and records every scan. The app edits settings, starts scans and shows history; its only history writes are importing old scans and removing entries.** The button therefore works without the app, and scans from the button, the app and the command line all appear in history.

The app is Python with Qt Widgets (PySide6). **[call]** Qt provides the tray icon through the cross-desktop StatusNotifier standard and follows the desktop's theme.

## Engine changes

### Profiles

One file per profile: `~/.config/snaphatch/profiles/<id>.conf`, plain `KEY=value`, read by the existing `load_config` parser (never sourced). `<id>` is a lowercase slug that stays the same when the profile is renamed.

| Key | Values | Default |
|---|---|---|
| `NAME` | display name | the id |
| `FORMAT` | `pdf`, `jpg`, `png`, `tiff`, `text` | `pdf` |
| `SPLIT` | `batch`, `sheet`, `side`; used by PDF, TIFF and text | `batch` |
| `IMAGE_SPLIT` | `side`, `sheet`; used by JPG and PNG | `side` |
| `DELIVERY` | `folder`, `paperless-api`, `paperless-folder` | as today, from the Paperless settings |
| `OUTPUT_DIR` | folder | `<documents>/snaphatch` |
| `FILENAME` | pattern with `{date}`, `{time}`, `{profile}` | `scan-{date}-{time}` |
| `SIDES` | `both`, `front` | `both` |
| `RESOLUTION` | any dpi the scanner reports (S1500: 50-600 in steps of 1) | 300 |
| `JPEG_QUALITY` | 1-100 | 85, or 60 for PDFs that go through OCR, as today |
| `COLOR` | `auto`, `color`, `gray`, `bw` | from `COLOR_DETECT` |
| `OCR` | `true`, `false` | `true` for folder delivery, otherwise `false` |
| `OCR_LANGS` | Tesseract codes joined by `+` | `nld+eng` |
| `SKIP_BLANK` | `true`, `false` | `true` |
| `STRAIGHTEN` | `true`, `false` | `true` |
| `CROP` | `auto`, `card`, `a4`, `letter`, `none` | `auto` |
| `ROTATE` | `auto`, `0`, `90`, `180`, `270` | `auto` |

**Resolution comes from the scanner, not a fixed list.** `scanimage -A` reports either a range with a step (`50..600dpi (in steps of 1)`) or a list of values. The engine reads both forms. `snaphatch capabilities` prints what was found, and the last result is kept so profiles can be edited while the scanner is unplugged. The editor offers the common values the scanner supports, its maximum, and a custom value. If a profile asks for a resolution the connected scanner lacks, the nearest supported one is used and noted in the history. **[call]**

There is one processing path, with or without a profile. **[call]** Without one, `snaphatch scan` still makes the same kind of file in the same place, but also gets the straightening, cropping and rotation fixes, because the trimming fault is in today's path too. A command-line name overrides `FILENAME`. Existing files are never overwritten: `-2`, `-3` and so on is added (today a repeated name replaces the file).

Settings apply in this order: command-line environment, then profile, then `snaphatch.conf`.

**How split and format combine**

| | One per batch | One per sheet | One per side |
|---|---|---|---|
| PDF, TIFF, text | one file | one file, front then back | one file each |
| JPG, PNG | not offered (they can't hold several pages) | one image, front above back **[call]** | one image each |

- The two split settings are stored separately, so switching a profile from PDF to JPG gives one image per side straight away, and switching back restores the PDF choice. **[call]**
- Sheets are paired by scan order before blank sides are removed, so a removed back never shifts later pages.
- Several files from one scan are named `<name>-01`, `<name>-02`, and so on.
- `OCR=true` with an image format also saves a `.txt` beside each image. **[call]** `text` always runs OCR.
- Paperless delivery accepts PDF, JPG, PNG and TIFF. Split files are uploaded one by one, and any that fail are kept in `failed/`, as today.
- An invalid value stops before any paper is fed, with a clear error.

### Straightening and cropping

Fault seen on 2026-12-29 with an ID card: the front lost about 3 mm of height, probably to the driver's `swcrop`; the back stayed about 1° tilted and upside down. OCR's own deskew and rotation are not enough, and they don't run at all for images or Paperless.

**The first build task is a bench test with the card**, because the best method depends on what the raw image looks like around the edges. Compare (a) the driver's `swdeskew` with `swcrop`, and (b) capture without `swcrop`, then straighten and crop in ImageMagick. Pick the one that meets this: the card is complete, within 1 mm of 85.6 x 54 mm, and tilted less than 0.3°. If neither does for pale cards, `CROP=card` places a fixed card-size frame around the detected centre.

Automatic rotation uses Tesseract's orientation detection for every format. When it is confident about only one side of a sheet, the other side follows it. **[call]** That matches the card: the front was detected as upside down and turned, and the back, fed the same way up, was not. A half turn is the same for both sides; a quarter turn is mirrored on the back. If neither side is confident, both are left alone. A fixed `ROTATE` angle describes the front, and the back follows by the same rule.

Colour detection changed since the installed version that turned the card's front gray. Re-test it with the same card; `COLOR=color` turns detection off.

### Button gestures

`snaphatch.conf` gains `BUTTON_SINGLE`, `BUTTON_DOUBLE` and `BUTTON_TRIPLE`, each a profile id. If none is set, any press does what it does today.

- After the first press the poller counts further presses until 0.5 s passes without one. It waits only if double or triple is assigned.
- Measured gaps between quick taps were 0.11-0.26 s with the scanner held open. The poller opens it afresh for each check, so confirm that it still counts quick taps. If not, replace the check with a small helper that keeps the scanner open.
- An unassigned double or triple press runs the single-press profile. **[call]**
- Presses made during a scan are discarded when it ends, so they don't start another.
- Settings are re-read on every press. That means removing the unit's `EnvironmentFile=` line and not exporting settings at startup, because `load_config` never replaces a value already in the environment.

### History

`snaphatch-scan` writes one folder per attempt, `~/.local/state/snaphatch/history/<timestamp>-<random>/`, holding `record` and `log`. `record` has `KEY=value` lines: start, end, source (`button`, `app`, `command`), profile id and name, status, stage, sides scanned, blanks removed, error, process id, and one `FILE=` line per result, including kept failed scans.

- It is written when the attempt starts (status `running`), updated at each stage, and replaced atomically. Attempts that find an empty feeder are recorded too.
- A `running` record whose process is gone is shown as "Interrupted".
- Nothing expires automatically. **[call]**
- A lock allows one scan at a time; a second attempt fails with "A scan is already running". It is taken before a manual scan pauses the button service, since pausing it would kill a button scan in progress.
- If a scan is interrupted, for example by unplugging the scanner, the pages already scanned are kept in `failed/`. Today they are deleted.
- Paperless deliveries are recorded as "Sent to Paperless", with an "Open Paperless" button. No local copy is kept, and a file that Paperless has taken from its folder is not shown as missing. **[call]**

### Commands

- `snaphatch scan [--profile ID] [name]`
- `snaphatch profiles` lists profiles.
- `snaphatch capabilities` prints the connected scanner's resolutions and supported options.

## The app

One instance per user; starting it again brings up the window. It has an application-menu entry and can start at login.

### Tray

Icon states: ready, scanning, last scan failed, scanner disconnected. Left click opens the window.

```
 Scan now: Document (PDF)
 Scan with                 >  Document (PDF) / Images / ID card
 ----------------------------
 Button profile            >  (o) Document (PDF)  ( ) Images  ( ) ID card
 File type                 >  (o) PDF  ( ) JPG  ( ) PNG  ( ) TIFF  ( ) Text
 One document per          >  (o) Batch  ( ) Sheet  ( ) Side      (JPG, PNG: Sheet or Side)
 [x] OCR
 ----------------------------
 Open last scan
 Show last scan in folder
 ----------------------------
 Open snaphatch / Settings / Quit
```

"Button profile" sets the single-press profile, which "Scan now" also uses. File type, One document per and OCR change that profile itself, the same as editing it in the window. **[call]** Quitting the app leaves the button working.

If the desktop has no tray (GNOME without the AppIndicator extension, some window managers), the app opens as a normal window and Settings says why there's no icon.

### Window

```
+-----------+--------------------------------------------------------------+
| Scan      |  Today                                                       |
| History   |  10:32  Document (PDF)  2 sides   scan-...-103247.pdf        |
| Profiles  |                                   [Open] [Show in folder]    |
| Settings  |  10:15  Images          Failed    No paper in the feeder     |
|           |                                   [Details]                  |
+-----------+--------------------------------------------------------------+
```

- **Scan:** scanner status, a profile picker, an optional name, a Scan button, live progress, and the last result.
- **History:** newest first, with search and a filter for failures. Open one file or all of them, show them selected in the file manager, view the log, or scan again with the same profile. Files that have moved are marked as missing. Removing an entry never deletes its files. Existing scans in `~/Documents/scanner-inbox` and `<documents>/snaphatch` are listed once as "Imported".
- **Profiles:** list plus editor; add, duplicate, rename, delete. Options that don't apply are disabled with a short reason. Deleting a profile used by the button asks which one replaces it.
- **Settings:** the scanner, the profile for each press, Paperless address, token, certificate and folder, blank-page sensitivity, start at login, and notifications.

"Show in folder" uses the cross-desktop `org.freedesktop.FileManager1.ShowItems` call, and opens the folder if that isn't available.

Profiles are entirely user-defined: every option above can be set in every profile, and any profile can be renamed, changed or deleted. No profile has special behaviour in the code. First start creates three ordinary ones as a starting point **[call]**: **Document (PDF)** (all defaults), **Images** (JPG, one per side) and **ID card** (JPG, colour, card crop, one per side). Images and ID card always save to a folder, even when Paperless is set up. Single press is set to Document (PDF); double and triple are left unset.

### Settings files

The app and engine share the same files. The app writes atomically, keeps lines and comments it doesn't know, and keeps mode 600 on `snaphatch.conf`, which holds the Paperless token. The app notices outside edits.

### Notifications

The engine keeps sending them. A finished scan offers Open and Show in folder.

## Where it lives and how it ships **[call]**

- Work happens on the owner's fork, on a branch from upstream's current `master`. Engine changes are kept separate from the app so they can be offered upstream alone. The app sits in `app/`; if upstream doesn't want it, it moves to its own repository.
- Arch: `snaphatch-git` packages the engine. The app gets its own package, `snaphatch-app-git`, depending on it and on `pyside6`, so command-line users don't need Qt. Until upstream accepts the engine changes, both build from the fork.
- Publishing to the AUR, pushing and opening pull requests each wait for the owner's go-ahead.

## Checking it works

- **Engine:** extend the existing bash tests, which use a fake scanner: every split and format pair, sheet pairing with blank backs, name collisions, invalid profiles, history for success, failure and interruption, gesture counting, rotation of a side that follows its partner, settings order, the lock, and the same file type, name and place as today with no profiles.
- **App:** automated tests for settings and history handling, and window tests without a display.
- **By hand on the S1500:** the ID card, a mixed stack, each gesture, and unplugging mid-scan. On KDE, plus GNOME with and without the tray extension if available.

## Left to the builder

Internal code layout, exact wording and spacing, icon artwork, and ImageMagick details, within the limits above.
