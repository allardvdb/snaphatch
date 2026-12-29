# snaphatch

One-button scanning workflow for Fujitsu ScanSnap scanners on Linux.

Press the scanner button → get a PDF. That's it. snaphatch passes your scans on to [Paperless-ngx](https://docs.paperless-ngx.com/) (or to a folder) instead of keeping them, like a serving hatch.

Formerly **ix500-linux**; see [Moving from ix500-linux](#moving-from-ix500-linux) if you installed it under that name.

Originally written for the [ScanSnap iX500](https://www.fujitsu.com/global/products/computing/peripheral/scanners/scansnap/ix500/), but the scripts and udev rule auto-detect any ScanSnap model supported by the SANE `fujitsu` backend (iX500, S1500, etc.).

## Why snaphatch

I ran a paperless office on my MacBook: ScanSnap Home scanned from the iX500 into DEVONthink. When I moved that workflow to Linux and migrated my DEVONthink library into [Paperless-ngx](https://docs.paperless-ngx.com/), there was no ScanSnap Home for Linux, so the scanner's button did nothing. I needed something that would munch whatever is in the iX500 when I press the button and drop it into Paperless.

snaphatch does exactly that and nothing more: it scans, cleans up (blank pages out, colour only where it's needed, small PDFs) and passes the result on. Like a serving hatch, it keeps nothing itself: Paperless (or a folder) does the OCR and the archiving.

## Features

- **One-button scanning** - press the hardware button, get a PDF
- **Duplex A4 color** - scans both sides automatically
- **Smart blank detection** - removes empty back pages, also when the other side shows through
- **Auto color/grayscale** - converts B&W pages to grayscale for smaller files
- **Compact PDFs** - JPEG-compressed pages (~1.5 MB per page instead of ~33 MB uncompressed)
- **Three output modes** - upload to [Paperless-ngx](https://docs.paperless-ngx.com/) via API, write to a Paperless consume folder, or save locally with OCR
- **Clickable notifications** - open the result directly from the notification
- **Profiles** - PDF, JPG, PNG, TIFF or text; one file for everything, per sheet or per side; your own folder, quality and OCR, and another profile for a double or triple press, which can also open the app or do nothing
- **History** - every scan and failed attempt, with its log and where the files went
- **Tray icon and window** (optional) - scan, switch profiles, change settings and find earlier scans on any desktop
- **Runs only while the scanner is connected** - udev starts the button service when you plug the scanner in, systemd stops it when you unplug it

### Paperless-ngx API mode (recommended)
When `PAPERLESS_URL` and `PAPERLESS_TOKEN` are set, scans are uploaded directly to Paperless-ngx via its API. Paperless handles OCR, archiving and search. Paperless keeps the uploaded original unchanged, so the PDF is compressed before upload. No created date is sent: Paperless takes the date from the document itself.

### Paperless-ngx folder mode
When `PAPERLESS_CONSUME_DIR` is set, scans are written directly to the Paperless consume folder. Paperless picks them up from there.

### Local mode
Without Paperless configured, scans are processed locally with ocrmypdf (Dutch + English OCR, auto-rotate, deskew, cleanup) and saved to `~/Documents/snaphatch/` (your documents folder, as set by `xdg-user-dir`).

## Requirements

- **just** - task runner
- **sane-backends** (`scanimage`) - scanner driver
- **ImageMagick** (`magick`) - image processing and PDF creation
- **libnotify** (`notify-send`), **xdg-utils** (`xdg-open`) - desktop notifications

Optional:
- **usbutils** (`usbreset`) - wakes up a scanner that got stuck

Local mode only:
- **ocrmypdf** - OCR and PDF creation
- **tesseract** with `nld` and `eng` language data

Paperless API mode only:
- **curl** - API upload

The tray icon and window only:
- **Python 3.11+** with **PySide6**

Tests only:
- **pdfimages** (poppler-utils)
- **pytest** and PySide6 for the app's tests (skipped without them)

Run `just check` to see which dependencies are installed, and `just test` to run the tests.

## Installation

```bash
just install
```

The interactive installer detects the scanner, asks for mode and preferences, configures settings, installs files, and activates the service. Re-running it offers to keep the current settings; it still checks that the saved scanner is connected and lets you choose again if it isn't.

It installs:

| What | Where |
|---|---|
| The `snaphatch` command | `~/.local/bin/snaphatch` (a symlink) |
| The scripts | `~/.local/lib/snaphatch/` |
| The button service | `~/.config/systemd/user/snaphatch.service` |
| The udev rule | `/etc/udev/rules.d/99-snaphatch.rules` (needs `sudo`) |
| Your settings | `~/.config/snaphatch/snaphatch.conf` |

`~/.local/bin` must be on your `PATH`; the installer warns if it isn't.

### The tray icon and window
```bash
just install-app
```

Then start **snaphatch** from the application menu; Settings has an option to start it at login. On GNOME the tray icon needs the [AppIndicator extension](https://extensions.gnome.org/extension/615/appindicator-support/); without it, the app is an ordinary window.

### Moving from ix500-linux
snaphatch was called ix500-linux before. Running `just install` on an ix500-linux install moves it over automatically:

- your settings move from `~/.config/environment.d/scanner.conf` to `~/.config/snaphatch/snaphatch.conf`, including lines you added by hand;
- the old `scan-button.service`, `scan` and `scan-button-poll` scripts and `99-scansnap.rules` are removed (a different program called `scan` is left alone);
- scans in `~/Documents/scanner-inbox/failed/` and pages in `removed/` move to their new places below, without overwriting anything;
- earlier local-mode scans stay in `~/Documents/scanner-inbox/`.

The old install keeps working until the new one is in place, so an interrupted install leaves it as it was. Apps that were already running keep the old settings in their environment until you next log out.

## Usage

### One-button scanning
1. Put documents in the feeder
2. Press the blue Scan button on the scanner
3. Wait for desktop notification "Scan Complete"
4. Click **Open** or **Show in folder** on the notification

Press the button twice or three times quickly to scan with another profile, see [Profiles](#profiles). The scanner doesn't report how long the button is held, so a long press counts as one press.

### Manual scanning
```bash
snaphatch scan                  # Auto-named: scan-YYYY-MM-DD-HHMMSS.pdf
snaphatch scan my-document      # Custom name: my-document.pdf
snaphatch scan --profile photos # With the settings of a profile
snaphatch profiles              # List the profiles
snaphatch capabilities          # What the scanner supports, e.g. its resolutions
```

While the button service is running, it keeps the scanner busy, so a manual scan pauses the service and starts it again when it's done.

### The app
Click the tray icon to open the window. Right-click it to scan, choose the profile of the button, change that profile's file type, splitting, color or OCR, or open the last scan.

- **Scan**: scan with any profile, optionally with a name
- **History**: all scans and failed attempts; open a file, show it in its folder, scan again, or read the log. Removing one from the history keeps its files
- **Profiles**: add, change, duplicate and delete them. On the first start there are three to begin with
- **Settings**: the profile for one, two and three presses, Paperless, blank pages, notifications and starting at login

The app only edits the files described below and runs `snaphatch scan`. The scanner button works without it.

### Service management
```bash
snaphatch status    # Show service status
snaphatch logs      # Follow service logs
snaphatch restart   # Restart the service
```

From the repository: `just uninstall` removes snaphatch (it asks before removing your settings; your scans stay).

## Configuration

Settings are stored in `~/.config/snaphatch/snaphatch.conf` (managed by `just install`, readable by you only, as it holds the Paperless token). `snaphatch scan` reads it every time, as does the button service on every press, so changes apply to the next scan. Only a changed `SCANNER_DEVICE` needs `snaphatch restart`. Settings you add by hand, such as `BLANK_THRESHOLD`, are kept when you re-run the installer. A value set in the environment, such as `PAPERLESS_URL=… snaphatch scan`, wins over the file.

| Variable | Description |
|---|---|
| `SCANNER_DEVICE` | SANE device string (auto-detected if unset) |
| `COLOR_DETECT` | `true` (default) or `false` — auto-detect color vs grayscale per page |
| `PAPERLESS_URL` | Paperless-ngx base URL (API mode) |
| `PAPERLESS_TOKEN` | Paperless-ngx API token (API mode) |
| `PAPERLESS_CA` | CA certificate file for a Paperless behind a private CA, such as Caddy's internal CA (API mode, optional; system trust if unset) |
| `PAPERLESS_CONSUME_DIR` | Path to Paperless consume folder (folder mode) |
| `BLANK_THRESHOLD` | Ink coverage (% of the page) below which a page counts as blank (default `0.02`) |
| `JPEG_QUALITY` | JPEG quality of the PDF pages (default `85`) |
| `OCR_LANGS` | Tesseract languages, joined by `+` (default `nld+eng`) |
| `NOTIFICATIONS` | `all` (default), `errors` or `none` |
| `BUTTON_SINGLE`, `BUTTON_DOUBLE`, `BUTTON_TRIPLE` | Id of the profile for one, two or three presses. `:app` opens the snaphatch app instead and `:nothing` does nothing. An unused one acts as a single press; without any, the button scans without a profile. With a double or triple set, a single press waits half a second for more |

### Profiles
A profile is a file `~/.config/snaphatch/profiles/<id>.conf` (`<id>`: lowercase letters, digits and `-`) that says what to make of a scan and where it goes. Every line is optional.

| Key | Values | Default |
|---|---|---|
| `NAME` | Name to show | the id |
| `FORMAT` | `pdf`, `jpg`, `png`, `tiff`, `text` | `pdf` |
| `SPLIT` | One document per `batch`, `sheet` or `side` (PDF, TIFF, text) | `batch` |
| `IMAGE_SPLIT` | One image per `side` or `sheet`, front above back (JPG, PNG) | `side` |
| `DELIVERY` | `folder`, `paperless-api`, `paperless-folder` | by the settings above |
| `OUTPUT_DIR` | Full path of the folder | `~/Documents/snaphatch` |
| `FILENAME` | May contain `{date}`, `{time}` and `{profile}` | `scan-{date}-{time}` |
| `SIDES` | `both`, `front` | `both` |
| `RESOLUTION` | dpi; the nearest the scanner supports is used | `300` |
| `JPEG_QUALITY` | 1-100 | 85, or 60 for PDFs with OCR |
| `COLOR` | `auto` (per page), `color`, `gray`, `bw` | `auto`, or `gray` with `COLOR_DETECT=false` |
| `OCR` | `true`, `false`; with images, saves a `.txt` beside them (not for Paperless, which recognizes the text itself) | `true` for PDFs saved to a folder |
| `OCR_LANGS` | As above | as above |
| `SKIP_BLANK` | Remove blank sides | `true` |
| `STRAIGHTEN` | Straighten skewed pages | `true` |
| `CROP` | `auto` or `card` (cut out the sheet, card or photo), `a4`, `letter`, `none` | `auto` |
| `ROTATE` | `auto` (by the text), `0`, `90`, `180`, `270` clockwise | `auto` |

Existing files are never overwritten: a used name gets `-2`, `-3` and so on. Put `SNAPHATCH_` before a key to override it once: `SNAPHATCH_FORMAT=png snaphatch scan --profile photos`.

### Straightening and cropping
snaphatch finds the edges of each sheet, card or photo itself, turns it straight and cuts it out. That is more precise than the scanner driver, which can trim too far, or leave background beside a crooked sheet. It prefers leaving a thin line of shadow along one side to cutting into the sheet. When the edges of a page aren't clear, the page stays whole. It takes about a second per side.

### Turning pages upright
Tesseract says which way up the text is. When it is only sure about one side of a sheet, the other side is turned with it. A page without recognizable text is left as it is.

### History
Every scan and failed attempt gets a folder in `~/.local/state/snaphatch/history/` with its log and a `record` of what happened and where the files are. Nothing is removed automatically.

### Scanner options (in `snaphatch-scan`, only those the connected scanner supports)

| Option | Value | Purpose |
|--------|-------|---------|
| `--swdeskew` | yes | Straighten (`STRAIGHTEN`) with `CROP=a4`, `letter` or `none` |
| `--swdespeck` | 2 | Remove small artifacts |
| `--overscan` | On | Better feed handling |
| `--prepick` | On | Pre-pick next page (faster) |
| `--buffermode` | On | Faster processing |

### OCR options (local mode only, in `snaphatch-scan`)

| Option | Value | Purpose |
|--------|-------|---------|
| `-l` | `OCR_LANGS` | Languages |
| `-O` | 3 | Maximum optimization |
| `--jpeg-quality` | 60 | Good compression |

Lossy JBIG2 is deliberately not used: it can swap look-alike characters, such as digits in amounts.

### Blank page detection
The scanner's own blank-page skip (`--swskip`) counts all darkish pixels, so text showing through from the other side makes a blank back look like a page. Instead, snaphatch turns each page into hard black and white at 50% gray, which drops the light gray bleed-through, and removes pages with less than `BLANK_THRESHOLD` (0.02%) ink. A 3% border is ignored to skip edge shadows. A page of text has a few percent ink; a signature alone is around 0.07%.

Removed pages are kept as JPEG in `~/.local/state/snaphatch/removed/` for 30 days. The "Scan Complete" notification says how many were removed, and its "Show blank pages" button opens that folder.

### Scans that can't be delivered
A scan is never thrown away. If the upload to Paperless fails or times out, the consume folder can't be written, OCR fails, or the scanner stops with an error partway through (such as a paper jam), the scan is saved as a PDF in `~/Documents/snaphatch/failed/`. The "Scan Failed" notification says why and where, and has "Show in folder" and "View log" buttons. If the scan is interrupted, for example by unplugging the scanner, the pages scanned so far are saved there too. A partial scan after a jam is not delivered, so you can rescan the whole document. If even that folder can't be written, the pages stay in `~/.cache/snaphatch/` and the notification says where. These files are not deleted automatically.

### A scanner that stops answering
A ScanSnap can get stuck: it is connected, but accepts no commands, so its button does nothing. An S1500 does this when it goes to sleep, about 15 minutes after it was last used. The button service then resets its USB connection (with `usbreset` from **usbutils**), which usually wakes it up. If that doesn't help, a notification asks you to turn the scanner off and on. A scanner that another program is using is left alone.

### Color detection
A page counts as color when more than 0.5% of its pixels have over 15% chroma; other pages are converted to grayscale. Chroma is used rather than HSL saturation, because near-white paper with a faint tint has a high HSL saturation.

## How it works

```
┌─────────────┐     ┌──────────────┐     ┌─────────────────┐
│  Button     │────▶│ snaphatch-   │────▶│ snaphatch-scan  │
│  pressed    │     │ poll         │     │                 │
└─────────────┘     └──────────────┘     └─────────────────┘
                                                  │
                    ┌─────────────────────────────┘
                    ▼
┌─────────────┐     ┌──────────────┐     ┌─────────────────┐
│  scanimage  │────▶│ ImageMagick  │────▶│ Paperless API / │
│  (SANE)     │     │ (PDF)        │     │ folder / OCR    │
└─────────────┘     └──────────────┘     └─────────────────┘
```

1. **Button poll service** checks scanner button every 100ms
2. **scanimage** captures duplex color TIFF pages
3. **ImageMagick** removes blank pages, turns pages upright, detects color vs grayscale, and creates the files the profile asks for
4. Delivery: **Paperless API** upload, **Paperless folder** write, or local **ocrmypdf**
5. **Clickable notification** confirms completion

## Tested on

- **OS**: [Bluefin](https://projectbluefin.io/) (Fedora Silverblue based)
- **Scanners**: Fujitsu ScanSnap iX500, ScanSnap S1500
- **SANE**: sane-backends with fujitsu driver

Should work on any Linux with SANE support for the scanner. The udev rule matches any USB device from Fujitsu (vendor `04c5`) whose product string contains "ScanSnap", so other models supported by SANE's `fujitsu` backend should work out of the box. Models that need a different backend, such as `epjitsu` for the S1100 and S1300i, are not supported: the button service logs that it found no supported scanner and stops.

Temporary page images are written to `~/.cache/snaphatch/` and removed after each scan.

The service is started by udev and bound to the scanner (`BindsTo=dev-scansnap.device`), so it runs for every logged-in user while a ScanSnap is connected, and stops when it is disconnected. This needs no root command or user name in the udev rule. With two ScanSnaps connected at once, both share the `/dev/scansnap` alias; this setup is not tested.

## Credits

- [corporategoth](https://github.com/corporategoth) - support for all ScanSnap models, progress notifications and reusing an existing install ([#3](https://github.com/allardvdb/snaphatch/pull/3))
- [oliver-](https://github.com/oliver-) - testing on an iX500 and bug reports
- [Rida Ayed's ix500 Linux guide](https://ridaayed.com/posts/setup_fujitsu_ix500_scanner_linux/) - scanner options and swskip threshold
- [foxey/scanbdScanSnapIntegration](https://github.com/foxey/scanbdScanSnapIntegration) - inspiration for button daemon
- [OCRmyPDF](https://ocrmypdf.readthedocs.io/) - excellent OCR tool

## License

MIT
