# Azhar YouTube Video Downloader (v2.0.0)

A modern, self-contained Windows desktop application for downloading YouTube videos (up to **4K Ultra HD**) and audio (**M4A**) with live video preview, real-time download telemetry, Pause/Resume/Cancel, Dark & Light themes, full Unicode/Bangla filename preservation, automatic `Video` / `Audio` folder organization, and a **one-click Windows installer** — **no Python, FFmpeg, Node.js, or external tools required for end users**.

---

## Screenshots

### Dark Mode — Live Download & Telemetry
![Azhar YouTube Video Downloader — Dark Mode Live Download](docs/screenshot-dark-downloading.png)

### Light Mode — Completed Download with Quick Actions
![Azhar YouTube Video Downloader — Light Mode Completed](docs/screenshot-light-completed.png)

### Download History
![Azhar YouTube Video Downloader — Download History](docs/screenshot-history.png)

---

## Table of Contents

1. [Key Features](#1-key-features)
2. [End-User Guide (Install & Use — Zero Prerequisites)](#2-end-user-guide-install--use--zero-prerequisites)
3. [How to Use the App (Step by Step)](#3-how-to-use-the-app-step-by-step)
4. [Quality Presets & Output Organization](#4-quality-presets--output-organization)
5. [Developer Guide (A to Z Setup from Source)](#5-developer-guide-a-to-z-setup-from-source)
6. [Running Automated Tests](#6-running-automated-tests)
7. [Building the Portable EXE & Windows Installer](#7-building-the-portable-exe--windows-installer)
8. [Publishing to GitHub & Code Signing Guide](#8-publishing-to-github--code-signing-guide)
9. [Project Structure & Architecture](#9-project-structure--architecture)
10. [Troubleshooting & FAQ](#10-troubleshooting--faq)
11. [Credits & License](#11-credits--license)

---

## 1. Key Features

- **Zero-Prerequisite One-Click Windows Installer (`AzharYTD-Setup-2.0.0.exe`)**
  - Bundles the app, embedded Python runtime, standalone `yt-dlp.exe`, static `ffmpeg.exe`, and `qjs.exe` (QuickJS runtime for YouTube JS challenges).
  - Supports installing to either the **default location** or any **custom folder** (no admin password required by default).
  - Checked-by-default options (uncheckable) for **Desktop shortcut**, **Start Menu**, and **Pin to Taskbar**, plus a clean Windows Apps & Features uninstaller.
- **Exact YouTube Filename Preservation (IDM-Style)**
  - Full UTF-8 support preserves Bangla, Arabic, Hindi, Japanese, Korean, emoji, and English titles identically (only replacing characters forbidden by Windows such as `\ / : * ? " < > |`), with automatic `(1)`, `(2)` deduplication if a file already exists.
- **Automatic `Video` & `Audio` Subfolders**
  - Videos save automatically into `<Save Location>\Video\<YouTube Title>.mp4`.
  - Audio Only downloads save into `<Save Location>\Audio\<YouTube Title>.m4a`.
- **Smart URL Sanitizer & Live Video Preview**
  - Accepts standard watch links, Shorts, Live streams, Embeds, YouTube Music, and `youtu.be` links — automatically strips playlist/tracking junk and shows thumbnail, title, channel, duration, view count, and max resolution.
- **Live Telemetry & Full Playback Controls**
  - Smooth animated progress bar, color-coded status badge, percentage, **Total Size**, **Downloaded (MiB)**, **Download Speed**, and **Time Remaining (ETA)**.
  - Reliable **Pause** (keeps `.part` file), **Resume** (`--continue`), and **Cancel** (cleanly terminates process tree and removes all temporary `.part`/`.ytdl` files).
- **Modern Design & Extras**
  - Signature animated breathing color-cycling 5-point star + **"Azhar"** badge.
  - **Dark & Light Theme Toggle** (saved automatically).
  - **Custom Save Location Picker** (defaults safely to `Downloads\Azhar YouTube Video Downloader`).
  - **Persistent Download History** tab with 1-click **Play** and **Show in Folder**.
  - **1-Click Engine Updater (`↻ Update Engine`)** using direct GitHub release redirects (never hits GitHub's 403 API rate limit).

---

## 2. End-User Guide (Install & Use — Zero Prerequisites)

### System Requirements
- **OS:** Windows 10 or Windows 11 (64-bit)
- **Prerequisites:** None — do **not** install Python, FFmpeg, or anything else.

### Option A — Standard Installer (Recommended)
1. Download **`AzharYTD-Setup-2.0.0.exe`** (from `release\` or GitHub Releases).
2. Double-click **`AzharYTD-Setup-2.0.0.exe`**.
   > **Note on Windows SmartScreen:** Because the installer is not signed with a paid certificate, Windows may display *"Windows protected your PC"*. Click **More info → Run anyway** to proceed.
3. Choose the **default folder** (recommended) or click **Browse** to pick a custom install folder.
4. Keep or uncheck **Desktop shortcut**, **Add to Start Menu**, and **Pin to Taskbar** (all checked by default).
5. Click **Install**, then **Finish** to launch **Azhar YouTube Video Downloader**.

### Option B — Portable Version (No Installation)
1. Open the `release\AzharYTD-Portable\` folder.
2. Double-click **`AzharYTD.exe`** to run directly. *(Keep all files inside that folder together.)*

### Uninstalling
- Open **Windows Settings → Apps → Installed apps** (or Control Panel → Programs and Features), find **Azhar YouTube Video Downloader**, and click **Uninstall**. Your downloaded videos and audio files are never deleted.

---

## 3. How to Use the App (Step by Step)

1. **Copy any YouTube link** from your browser (regular video, Short, Live stream, or `youtu.be` link).
2. Click **Paste** (or press `Ctrl+V` in the link box). The app automatically fetches and displays the video's thumbnail, title, channel, duration, views, and max resolution.
3. Choose your desired **Quality Preset** from the dropdown (default: `Best Available`).
4. *(Optional)* Click **Change** under **Save Location** to choose where your `Video` and `Audio` folders are stored.
5. Click **`↓ DOWNLOAD`**.
   - Watch live progress, **Total Size**, **Downloaded**, **Download Speed**, and **Time Remaining**.
   - Click **`‖ Pause`** at any time to pause while keeping the partial file, **`▶ Resume`** to continue where you left off, or **`✕ Cancel`** to stop and remove partial files.
6. When complete, click **`▶ Open File`** to play immediately or **`Show in Folder`** to locate the file in Windows Explorer.
7. Switch to the **History** tab anytime to replay or locate past downloads, click **Light / Dark** to switch themes, or click **`↻ Update Engine`** whenever YouTube makes changes.

---

## 4. Quality Presets & Output Organization

| Preset | Format & Fallback Behavior | Output Subfolder | Extension |
| --- | --- | --- | --- |
| **Best Available** | Highest available video + best audio merged | `<Save Location>\Video\` | `.mp4` |
| **4K (2160p)** | Best video up to 2160p + best audio merged | `<Save Location>\Video\` | `.mp4` |
| **2K (1440p)** | Best video up to 1440p + best audio merged | `<Save Location>\Video\` | `.mp4` |
| **1080p** | Prefers H.264/AAC up to 1080p, falls back to best codec | `<Save Location>\Video\` | `.mp4` |
| **720p** | Prefers H.264/AAC up to 720p, falls back to best codec | `<Save Location>\Video\` | `.mp4` |
| **480p** | Prefers H.264/AAC up to 480p, falls back to best codec | `<Save Location>\Video\` | `.mp4` |
| **360p** | Prefers H.264/AAC up to 360p, falls back to best codec | `<Save Location>\Video\` | `.mp4` |
| **144p** | Prefers H.264/AAC up to 144p, falls back to best codec | `<Save Location>\Video\` | `.mp4` |
| **Audio Only** | Best M4A audio track (no re-encoding) | `<Save Location>\Audio\` | `.m4a` |

**Default Save Location:**  
`C:\Users\<YourUsername>\Downloads\Azhar YouTube Video Downloader\`
- Videos → `...\Azhar YouTube Video Downloader\Video\<Exact YouTube Title>.mp4`
- Audio → `...\Azhar YouTube Video Downloader\Audio\<Exact YouTube Title>.m4a`

**User Settings Storage:**  
`%APPDATA%\AzharYTD\settings.json` (stores chosen theme, save folder, last selected quality, and download history).

---

## 5. Developer Guide (A to Z Setup from Source)

### Prerequisites (For Developers Only)
- **Python 3.10+** (64-bit, with Tkinter included — standard Windows Python installer includes it)
- **Git** (optional, for version control)
- **Inno Setup 6** (only needed to compile the `.exe` installer: https://jrsoftware.org/isdl.php)

### Step 1 — Clone the Repository
```powershell
git clone https://github.com/<your-username>/Azhar-YTD.git
cd Azhar-YTD
```

### Step 2 — Create & Activate a Virtual Environment (Recommended)
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

### Step 3 — Install Python Dependencies
```powershell
pip install -r requirements.txt
```
Dependencies (`requirements.txt`):
- `customtkinter>=5.2.0` — modern themed Tkinter widgets
- `Pillow>=10.0.0` — thumbnail decoding/resizing & icon handling
- `pyinstaller>=6.0.0` — standalone executable bundler

### Step 4 — Download Bundled Binaries (`yt-dlp.exe`, `ffmpeg.exe`, `qjs.exe`)
Because `ffmpeg.exe` (~100 MB) exceeds GitHub's file size limit, binaries are excluded via `.gitignore`. Populate `bin\` automatically with one command:
```powershell
powershell -ExecutionPolicy Bypass -File scripts\fetch-binaries.ps1
```
This downloads:
- `bin\yt-dlp.exe` — official standalone YouTube downloader engine
- `bin\qjs.exe` — official QuickJS-NG Windows binary (~1.8 MB) for YouTube JS challenge solving
- `bin\ffmpeg.exe` — static FFmpeg essentials build for muxing video + audio into `.mp4`

### Step 5 — Run the App from Source
```powershell
python main.py
```

---

## 6. Running Automated Tests

Run all unit tests (URL sanitization, Bangla/Unicode filename handling, `Video`/`Audio` path routing, progress parsing, error translation):
```powershell
python -m unittest discover -s tests -k TestUtils -v
python -m unittest discover -s tests -k TestDownloaderParsing -v
```

Run the **complete suite including a live end-to-end YouTube download + FFmpeg merge test**:
```powershell
python -m unittest discover -s tests -v
```

---

## 7. Building the Portable EXE & Windows Installer

Make sure `bin\yt-dlp.exe`, `bin\ffmpeg.exe`, `bin\qjs.exe`, `assets\azhar.ico`, and **Inno Setup 6** are present, then run the single automated build script:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\build.ps1
```

### What `scripts\build.ps1` Does Automatically
1. Verifies all required binaries and icon assets exist.
2. Runs **PyInstaller** using `AzharYTD.spec` (`--onedir`, `--clean`, `console=False`, `assets/azhar.ico`, `installer/version_info.txt`, excluding unused heavy ML libraries for fast startup and small size).
3. Assembles `release\AzharYTD-Portable\` with `AzharYTD.exe`, `_internal\`, `assets\`, and `bin\`.
4. Compiles `installer\AzharYTD.iss` with **Inno Setup 6 (`ISCC.exe`)** using `lzma2/max` solid compression into **`release\AzharYTD-Setup-2.0.0.exe`** (~59 MB).

### Updating the App Version for Future Releases
Update the version string in these 4 places before running `scripts\build.ps1`:
1. `app/__init__.py` → `__version__`
2. `app/config.py` → `APP_VERSION`
3. `installer/version_info.txt` → `filevers`, `prodvers`, `FileVersion`, `ProductVersion`
4. `installer/AzharYTD.iss` → `#define MyAppVersion`

### Regenerating `assets/azhar.ico` from a PNG Logo
```powershell
python -c "from PIL import Image; Image.open('assets/logo.png').convert('RGBA').save('assets/azhar.ico', sizes=[(256,256),(128,128),(64,64),(48,48),(32,32),(16,16)])"
```

---

## 8. Publishing to GitHub & Code Signing Guide

### Pushing Source Code to GitHub
The included `.gitignore` automatically excludes `bin/*.exe`, `release/`, `build/`, `dist/`, `.venv/`, `__pycache__/`, and downloaded media files so your Git repo stays tiny and clean:
```powershell
git init
git add .
git commit -m "Initial release v2.0.0"
git branch -M main
git remote add origin https://github.com/<your-username>/Azhar-YTD.git
git push -u origin main
```

### Distributing the Installer via GitHub Releases
1. Go to your GitHub repo → **Releases** → **Draft a new release**.
2. Create tag `v2.0.0`, title it **Azhar YouTube Video Downloader v2.0.0**.
3. Drag and drop **`release\AzharYTD-Setup-2.0.0.exe`** into the release assets and publish.
4. Anyone can now download and install that single `.exe` directly from your Releases page.

### Removing Windows SmartScreen Warnings (Optional)
Windows SmartScreen warns on unsigned executables downloaded from the internet. To eliminate the warning for all users:
- **Free (Open-Source Projects):** Apply for [SignPath Foundation](https://signpath.org/) free code signing via GitHub Actions.
- **Paid (Commercial / Personal):** Use [Microsoft Azure Trusted Signing](https://azure.microsoft.com/en-us/products/trusted-signing) and sign both `AzharYTD.exe` and `AzharYTD-Setup-2.0.0.exe` in your build pipeline.

---

## 9. Project Structure & Architecture

```text
Azhar-YTD/
├── app/
│   ├── __init__.py          # Package version
│   ├── config.py            # App metadata, 9 quality presets, Dark/Light palettes, JSON settings
│   ├── utils.py             # URL sanitizer, UTF-8 Windows filename sanitizer, Video/Audio routing
│   ├── binaries.py          # Bundled yt-dlp / FFmpeg / QuickJS resolver, UTF-8 env, direct updater
│   ├── downloader.py        # Thread-safe DownloadManager (preview, download, pause/resume/cancel)
│   └── ui.py                # Responsive CustomTkinter UI, Azhar breathing badge, smooth progress bar
├── assets/
│   ├── azhar.ico            # Multi-resolution Windows app & installer icon
│   └── logo.png             # Source brand logo
├── bin/
│   ├── .gitkeep             # Keeps folder in Git (binaries ignored via .gitignore)
│   ├── yt-dlp.exe           # Standalone yt-dlp engine (downloaded via fetch-binaries.ps1)
│   ├── ffmpeg.exe           # Static FFmpeg binary for MP4 muxing
│   └── qjs.exe              # QuickJS-NG runtime for YouTube JS challenge solving
├── docs/
│   ├── screenshot-dark-downloading.png
│   ├── screenshot-light-completed.png
│   └── screenshot-history.png
├── installer/
│   ├── AzharYTD.iss         # Inno Setup 6 installer script (custom path + shortcuts + pinning)
│   └── version_info.txt     # Windows PE version metadata embedded in AzharYTD.exe
├── scripts/
│   ├── fetch-binaries.ps1   # One-command downloader for yt-dlp.exe, qjs.exe, ffmpeg.exe
│   └── build.ps1            # Automated PyInstaller + Inno Setup release pipeline
├── tests/
│   └── test_core.py         # Automated unit & live end-to-end download tests
├── release/                 # Generated builds (ignored in Git; upload to GitHub Releases)
│   ├── AzharYTD-Setup-2.0.0.exe
│   └── AzharYTD-Portable/
├── main.py                  # Entry point (sets Windows AppUserModelID for taskbar icon)
├── AzharYTD.spec            # Lean PyInstaller spec file
├── requirements.txt         # Python dependencies
├── .gitignore               # Clean Git ignore rules
└── README.md                # Complete A-to-Z documentation
```

### Architecture Highlights
- **100% Thread-Safe UI:** All subprocess calls (`yt-dlp`, `ffmpeg`) run on daemon threads and push structured `DownloadEvent` objects into a `queue.Queue` polled by the UI main loop every 40 ms — zero cross-thread Tkinter calls.
- **Zero Console Window Flashing:** Every subprocess uses `CREATE_NO_WINDOW` plus `PYTHONUTF8=1` / `PYTHONIOENCODING=utf-8` and `--encoding utf-8`.
- **Clean Process Tree Termination:** `Pause` and `Cancel` use `taskkill /F /T /PID` on Windows so child processes (like FFmpeg) are never orphaned and file locks are released before cleaning `.part` files.
- **Writable Self-Updater:** If installed in a read-only folder (e.g., `Program Files`), `Update Engine` transparently stores the updated `yt-dlp.exe` in `%LOCALAPPDATA%\AzharYTD\bin\` and prioritizes it automatically.

---

## 10. Troubleshooting & FAQ

- **Downloads suddenly fail across all YouTube videos:**  
  YouTube periodically updates its site extraction. Click **`↻ Update Engine`** in the top-right header to update `yt-dlp.exe` in one click.
- **Selected quality (e.g., 4K) downloads at 1080p instead:**  
  The preset selects the best quality *up to* your chosen resolution. If the YouTube video was only uploaded in 1080p, 1080p is the maximum available.
- **Age-restricted or private video error:**  
  Private videos and YouTube age-restricted videos requiring account login cannot be downloaded anonymously.
- **Windows Defender / SmartScreen warning on a new PC:**  
  Unsigned independent executables trigger SmartScreen until signed or widely trusted. Click **More info → Run anyway** (see Section 8 for code-signing options).
- **Pin to Taskbar didn't pin automatically during setup:**  
  Microsoft restricts programmatic taskbar pinning on some Windows 10/11 builds. You can pin manually anytime by right-clicking the **Azhar YouTube Video Downloader** icon on your Desktop or Start Menu and selecting **Pin to taskbar**.

---

## 11. Credits & License

- **Author:** Azhar
- **Powered by:**
  - [yt-dlp](https://github.com/yt-dlp/yt-dlp) (Unlicense)
  - [FFmpeg](https://ffmpeg.org/) (LGPL/GPL)
  - [QuickJS-NG](https://github.com/quickjs-ng/quickjs) (MIT)
  - [CustomTkinter](https://github.com/TomSchimansky/CustomTkinter) (MIT)
  - [Inno Setup](https://jrsoftware.org/isinfo.php)
- **License:** MIT
