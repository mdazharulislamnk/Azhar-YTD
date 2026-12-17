"""Self-contained binary and asset resolution for yt-dlp, FFmpeg, and QuickJS."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path
from urllib.request import Request, urlopen

from app.config import get_app_data_dir


def get_app_root() -> Path:
    """Return the root directory of the application (source or frozen build)."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def get_meipass_dir() -> Path | None:
    """Return PyInstaller's temporary/internal bundle directory if present."""
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        return Path(meipass)
    return None


def get_asset_path(filename: str) -> Path | None:
    """Locate an asset file (icon, logo) in source, onedir, or onefile layouts."""
    candidates: list[Path] = []
    root = get_app_root()
    meipass = get_meipass_dir()

    candidates.append(root / "assets" / filename)
    candidates.append(root / "_internal" / "assets" / filename)
    candidates.append(root / filename)
    if meipass:
        candidates.append(meipass / "assets" / filename)
        candidates.append(meipass / filename)

    for candidate in candidates:
        if candidate.exists():
            return candidate
    return None


def get_user_bin_dir() -> Path:
    """Per-user writable bin directory used when updating yt-dlp in-place."""
    local_app = os.environ.get("LOCALAPPDATA") or str(get_app_data_dir())
    bin_dir = Path(local_app) / "AzharYTD" / "bin"
    bin_dir.mkdir(parents=True, exist_ok=True)
    return bin_dir


def _find_binary(name: str, check_user_bin: bool = False) -> Path | None:
    """Locate a bundled binary first, falling back to system PATH."""
    exe_name = f"{name}.exe" if sys.platform == "win32" and not name.endswith(".exe") else name
    candidates: list[Path] = []

    if check_user_bin:
        user_candidate = get_user_bin_dir() / exe_name
        if user_candidate.exists():
            candidates.append(user_candidate)

    root = get_app_root()
    meipass = get_meipass_dir()

    candidates.extend([
        root / "bin" / exe_name,
        root / "_internal" / "bin" / exe_name,
        root / exe_name,
    ])
    if meipass:
        candidates.extend([
            meipass / "bin" / exe_name,
            meipass / exe_name,
        ])

    for candidate in candidates:
        if candidate.is_file():
            return candidate

    found = shutil.which(name)
    return Path(found) if found else None


def find_yt_dlp() -> Path | None:
    return _find_binary("yt-dlp", check_user_bin=True)


def find_ffmpeg() -> Path | None:
    return _find_binary("ffmpeg", check_user_bin=False)


def find_quickjs() -> Path | None:
    return _find_binary("qjs", check_user_bin=False)


def subprocess_kwargs() -> dict:
    """Return platform-appropriate subprocess flags to hide console windows and enforce UTF-8."""
    env = os.environ.copy()
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    kwargs: dict = {"env": env}
    if sys.platform == "win32":
        kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
    return kwargs


def get_yt_dlp_version() -> str:
    """Return the version string of the active yt-dlp binary."""
    yt_dlp = find_yt_dlp()
    if not yt_dlp:
        return "Not found"
    try:
        res = subprocess.run(
            [str(yt_dlp), "--version"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="ignore",
            timeout=15,
            **subprocess_kwargs(),
        )
        ver = res.stdout.strip()
        return ver if ver else "Unknown"
    except Exception:
        return "Unknown"


def _is_writable_dir(path: Path) -> bool:
    try:
        test_file = path / ".write_test"
        test_file.write_text("ok", encoding="utf-8")
        test_file.unlink(missing_ok=True)
        return True
    except Exception:
        return False


def _fetch_latest_yt_dlp_tag() -> str | None:
    """Resolve the latest yt-dlp release tag via GitHub web redirect (never hits API rate limits)."""
    req = Request(
        "https://github.com/yt-dlp/yt-dlp/releases/latest",
        headers={"User-Agent": "Mozilla/5.0 AzharYTD/2.0"},
    )
    with urlopen(req, timeout=20) as resp:
        final_url = resp.geturl()
    if "/releases/tag/" in final_url:
        return final_url.rsplit("/releases/tag/", 1)[-1].strip().strip("/")
    return None


def update_yt_dlp() -> tuple[bool, str]:
    """Update standalone yt-dlp.exe via direct GitHub release redirect (avoids GitHub API 403 rate limits)."""
    yt_dlp = find_yt_dlp()
    if not yt_dlp:
        return False, "yt-dlp.exe was not found in the application folder."

    current_ver = get_yt_dlp_version()

    try:
        latest_tag = _fetch_latest_yt_dlp_tag()
        if not latest_tag:
            return False, "Could not determine the latest yt-dlp version. Please check your internet connection."

        if current_ver.strip() == latest_tag.strip():
            return True, f"Already up to date (v{current_ver})."

        # Choose writable target path (in-place or %LOCALAPPDATA%\AzharYTD\bin)
        target_exe = yt_dlp
        if not _is_writable_dir(yt_dlp.parent):
            target_exe = get_user_bin_dir() / "yt-dlp.exe"

        download_url = f"https://github.com/yt-dlp/yt-dlp/releases/download/{latest_tag}/yt-dlp.exe"
        tmp_exe = target_exe.with_suffix(".exe.new")

        req = Request(download_url, headers={"User-Agent": "Mozilla/5.0 AzharYTD/2.0"})
        with urlopen(req, timeout=90) as resp, open(tmp_exe, "wb") as out_f:
            shutil.copyfileobj(resp, out_f, length=256 * 1024)

        # Verify downloaded binary executes cleanly before replacing
        verify = subprocess.run(
            [str(tmp_exe), "--version"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="ignore",
            timeout=20,
            **subprocess_kwargs(),
        )
        if verify.returncode != 0 or not verify.stdout.strip():
            tmp_exe.unlink(missing_ok=True)
            return False, "Downloaded update failed verification. Keeping current version."

        os.replace(tmp_exe, target_exe)
        new_ver = verify.stdout.strip()
        return True, f"Updated yt-dlp successfully: v{current_ver} → v{new_ver}!"

    except Exception as exc:
        return False, f"Could not check or download update:\n{exc}"
