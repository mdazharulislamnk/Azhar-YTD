"""Configuration, quality presets, themes, and persistent user settings."""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

APP_NAME = "Azhar YouTube Video Downloader"
APP_SHORT_NAME = "Azhar YTD"
APP_VERSION = "2.0.0"
APP_AUTHOR = "Azhar"

# All 9 original quality presets preserved, with resilient fallbacks so
# H.264/AAC is preferred for max compatibility without failing on VP9/AV1-only videos.
QUALITY_PRESETS: dict[str, str] = {
    "Best Available": "bestvideo+bestaudio/best",
    "4K (2160p)": "bestvideo[height<=2160]+bestaudio/best[height<=2160]",
    "2K (1440p)": "bestvideo[height<=1440]+bestaudio/best[height<=1440]",
    "1080p": (
        "bestvideo[height<=1080][vcodec^=avc]+bestaudio[acodec^=mp4a]/"
        "bestvideo[height<=1080]+bestaudio/best[height<=1080]"
    ),
    "720p": (
        "bestvideo[height<=720][vcodec^=avc]+bestaudio[acodec^=mp4a]/"
        "bestvideo[height<=720]+bestaudio/best[height<=720]"
    ),
    "480p": (
        "bestvideo[height<=480][vcodec^=avc]+bestaudio[acodec^=mp4a]/"
        "bestvideo[height<=480]+bestaudio/best[height<=480]"
    ),
    "360p": (
        "bestvideo[height<=360][vcodec^=avc]+bestaudio[acodec^=mp4a]/"
        "bestvideo[height<=360]+bestaudio/best[height<=360]"
    ),
    "144p": (
        "bestvideo[height<=144][vcodec^=avc]+bestaudio[acodec^=mp4a]/"
        "bestvideo[height<=144]+bestaudio/best[height<=144]"
    ),
    "Audio Only": "bestaudio[ext=m4a]/bestaudio",
}

QUALITY_DESCRIPTIONS: dict[str, str] = {
    "Best Available": "Highest resolution & audio (MP4)",
    "4K (2160p)": "Ultra HD 2160p (MP4)",
    "2K (1440p)": "Quad HD 1440p (MP4)",
    "1080p": "Full HD 1080p (MP4)",
    "720p": "HD 720p (MP4)",
    "480p": "Standard 480p (MP4)",
    "360p": "Compact 360p (MP4)",
    "144p": "Data Saver 144p (MP4)",
    "Audio Only": "Best audio track (M4A)",
}

THEMES: dict[str, dict[str, str]] = {
    "dark": {
        "bg": "#0B1120",
        "surface": "#111A2E",
        "card": "#162036",
        "card_alt": "#1D2A44",
        "input_bg": "#0D1526",
        "border": "#26344F",
        "border_focus": "#38BDF8",
        "text": "#F1F5F9",
        "text_secondary": "#94A3B8",
        "text_muted": "#64748B",
        "accent": "#38BDF8",
        "accent_hover": "#0EA5E9",
        "accent_text": "#06101F",
        "success": "#22C55E",
        "success_hover": "#16A34A",
        "warning": "#F59E0B",
        "warning_hover": "#D97706",
        "danger": "#EF4444",
        "danger_hover": "#DC2626",
        "secondary_btn": "#1E293B",
        "secondary_btn_hover": "#2B3B55",
        "progress_bg": "#0B1221",
        "pill_bg": "#1B2942",
    },
    "light": {
        "bg": "#F1F5F9",
        "surface": "#FFFFFF",
        "card": "#FFFFFF",
        "card_alt": "#F8FAFC",
        "input_bg": "#F8FAFC",
        "border": "#CBD5E1",
        "border_focus": "#0284C7",
        "text": "#0F172A",
        "text_secondary": "#475569",
        "text_muted": "#64748B",
        "accent": "#0284C7",
        "accent_hover": "#0369A1",
        "accent_text": "#FFFFFF",
        "success": "#16A34A",
        "success_hover": "#15803D",
        "warning": "#D97706",
        "warning_hover": "#B45309",
        "danger": "#DC2626",
        "danger_hover": "#B91C1C",
        "secondary_btn": "#E2E8F0",
        "secondary_btn_hover": "#CBD5E1",
        "progress_bg": "#E2E8F0",
        "pill_bg": "#E2E8F0",
    },
}


def get_app_data_dir() -> Path:
    """Return writable per-user config directory (%APPDATA%\\AzharYTD)."""
    base = os.environ.get("APPDATA") or str(Path.home())
    data_dir = Path(base) / "AzharYTD"
    data_dir.mkdir(parents=True, exist_ok=True)
    return data_dir


def get_default_download_dir() -> Path:
    """Return user's default download folder (always writable, even from Program Files)."""
    downloads = Path.home() / "Downloads"
    target = downloads / "Azhar YouTube Video Downloader"
    return target


@dataclass
class HistoryEntry:
    title: str
    quality: str
    file_path: str
    file_size: str
    timestamp: str


@dataclass
class AppSettings:
    download_dir: str = field(default_factory=lambda: str(get_default_download_dir()))
    theme: str = "dark"
    last_quality: str = "Best Available"
    history: list[dict[str, Any]] = field(default_factory=list)

    @classmethod
    def settings_file(cls) -> Path:
        return get_app_data_dir() / "settings.json"

    @classmethod
    def load(cls) -> "AppSettings":
        path = cls.settings_file()
        if path.exists():
            try:
                raw = json.loads(path.read_text(encoding="utf-8"))
                settings = cls(
                    download_dir=raw.get("download_dir") or str(get_default_download_dir()),
                    theme=raw.get("theme") if raw.get("theme") in THEMES else "dark",
                    last_quality=(
                        raw.get("last_quality")
                        if raw.get("last_quality") in QUALITY_PRESETS
                        else "Best Available"
                    ),
                    history=raw.get("history", [])[:50],
                )
                return settings
            except Exception:
                pass
        return cls()

    def save(self) -> None:
        path = self.settings_file()
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(asdict(self), indent=2), encoding="utf-8")
        except Exception:
            pass

    def add_history(self, entry: HistoryEntry) -> None:
        self.history.insert(0, asdict(entry))
        self.history = self.history[:50]
        self.save()
