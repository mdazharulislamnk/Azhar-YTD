"""Utility helpers for URL sanitization, filename safety, formatting, and OS actions."""

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import parse_qs, urlparse

_WINDOWS_FORBIDDEN_RE = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_WHITESPACE_RE = re.compile(r"\s+")
_RESERVED_NAMES = {
    "CON", "PRN", "AUX", "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
}
_YT_VIDEO_ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")


def is_valid_url(url: str) -> bool:
    """Return True if string looks like an HTTP(S) URL with a network host."""
    if not url or not isinstance(url, str):
        return False
    parsed = urlparse(url.strip())
    return parsed.scheme in ("http", "https") and bool(parsed.netloc)


def extract_youtube_video_id(url: str) -> str | None:
    """Extract an 11-character YouTube video ID from any common YouTube URL form."""
    if not url:
        return None
    raw = url.strip()
    if not raw.startswith(("http://", "https://")):
        if any(dom in raw for dom in ("youtube.com", "youtu.be")):
            raw = "https://" + raw
        else:
            return None

    parsed = urlparse(raw)
    host = (parsed.hostname or "").lower()
    path = parsed.path or ""
    query = parse_qs(parsed.query)

    candidate: str | None = None

    if host in ("youtu.be", "www.youtu.be"):
        parts = [p for p in path.split("/") if p]
        if parts:
            candidate = parts[0]
    elif host.endswith("youtube.com") or host.endswith("youtube-nocookie.com"):
        if "v" in query and query["v"]:
            candidate = query["v"][0]
        else:
            parts = [p for p in path.split("/") if p]
            if len(parts) >= 2 and parts[0] in ("shorts", "live", "embed", "v"):
                candidate = parts[1]

    if candidate:
        candidate = candidate.strip()
        if _YT_VIDEO_ID_RE.match(candidate):
            return candidate
    return None


def to_watch_url(url: str) -> str:
    """Canonicalize YouTube watch/shorts/live/embed/youtu.be URLs to watch?v=<id>."""
    raw = (url or "").strip()
    if not raw:
        return ""
    video_id = extract_youtube_video_id(raw)
    if video_id:
        return f"https://www.youtube.com/watch?v={video_id}"
    return raw


def sanitize_filename(name: str, max_len: int = 160) -> str:
    """Return a clean, Windows-safe filename stem."""
    cleaned = _WINDOWS_FORBIDDEN_RE.sub(" ", name or "")
    cleaned = _WHITESPACE_RE.sub(" ", cleaned).strip(" .")
    if not cleaned:
        cleaned = "video"
    if len(cleaned) > max_len:
        cleaned = cleaned[:max_len].rstrip(" .")
    if cleaned.upper() in _RESERVED_NAMES:
        cleaned = f"_{cleaned}"
    return cleaned


def build_unique_output_path(folder: Path, title: str, quality: str) -> Path:
    """Save exact YouTube title into Video/ or Audio/ subfolder with safe deduplication."""
    is_audio = quality == "Audio Only"
    subfolder = "Audio" if is_audio else "Video"
    target_dir = folder if folder.name.lower() == subfolder.lower() else folder / subfolder
    target_dir.mkdir(parents=True, exist_ok=True)

    base_name = sanitize_filename(title)
    ext = ".m4a" if is_audio else ".mp4"

    candidate = target_dir / f"{base_name}{ext}"
    counter = 1
    while candidate.exists():
        candidate = target_dir / f"{base_name} ({counter}){ext}"
        counter += 1
    return candidate


def format_duration(seconds: int | float | None) -> str:
    """Format seconds into MM:SS or H:MM:SS."""
    if seconds is None:
        return "--:--"
    try:
        total = max(0, int(round(float(seconds))))
    except (ValueError, TypeError):
        return "--:--"
    hours, rem = divmod(total, 3600)
    minutes, secs = divmod(rem, 60)
    if hours > 0:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes:02d}:{secs:02d}"


def format_bytes(num_bytes: int | float | None) -> str:
    """Format raw byte count into a human-readable string."""
    if num_bytes is None:
        return "-"
    try:
        value = float(num_bytes)
    except (ValueError, TypeError):
        return "-"
    if value < 0:
        return "-"
    units = ["B", "KB", "MB", "GB", "TB"]
    idx = 0
    while value >= 1024.0 and idx < len(units) - 1:
        value /= 1024.0
        idx += 1
    return f"{value:.2f} {units[idx]}" if idx >= 2 else f"{value:.0f} {units[idx]}"


def format_views(count: int | None) -> str:
    """Format view count concisely (e.g. 1.4M views)."""
    if count is None:
        return ""
    try:
        n = int(count)
    except (ValueError, TypeError):
        return ""
    if n >= 1_000_000_000:
        return f"{n / 1_000_000_000:.1f}B views"
    if n >= 1_000_000:
        return f"{n / 1_000_000:.1f}M views"
    if n >= 1_000:
        return f"{n / 1_000:.1f}K views"
    return f"{n} views"


def open_folder(folder: Path) -> None:
    """Open a directory in the system file manager."""
    folder.mkdir(parents=True, exist_ok=True)
    if sys.platform == "win32":
        os.startfile(str(folder))  # type: ignore[attr-defined]
    elif sys.platform == "darwin":
        subprocess.Popen(["open", str(folder)])
    else:
        subprocess.Popen(["xdg-open", str(folder)])


def reveal_file(file_path: Path) -> None:
    """Highlight a file in Windows Explorer or open its parent directory."""
    if sys.platform == "win32" and file_path.exists():
        subprocess.Popen(["explorer", "/select,", str(file_path)])
    elif file_path.parent.exists():
        open_folder(file_path.parent)


def open_media_file(file_path: Path) -> None:
    """Open a downloaded video/audio file with the default system player."""
    if not file_path.exists():
        return
    if sys.platform == "win32":
        os.startfile(str(file_path))  # type: ignore[attr-defined]
    elif sys.platform == "darwin":
        subprocess.Popen(["open", str(file_path)])
    else:
        subprocess.Popen(["xdg-open", str(file_path)])
