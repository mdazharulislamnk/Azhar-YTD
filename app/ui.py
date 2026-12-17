"""Modern, responsive CustomTkinter user interface for Azhar YouTube Video Downloader."""

from __future__ import annotations

import io
import math
import queue
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox
from typing import Any
from urllib.request import Request, urlopen

import customtkinter as ctk
from PIL import Image, ImageOps

from app.binaries import (
    get_asset_path,
    update_yt_dlp,
)
from app.config import (
    APP_AUTHOR,
    APP_NAME,
    APP_VERSION,
    QUALITY_DESCRIPTIONS,
    QUALITY_PRESETS,
    THEMES,
    AppSettings,
    HistoryEntry,
)
from app.downloader import DownloadEvent, DownloadManager, VideoInfo
from app.utils import is_valid_url, open_folder, open_media_file, reveal_file, to_watch_url


def _hex_to_rgb(hex_color: str) -> tuple[int, int, int]:
    h = hex_color.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def _rgb_to_hex(r: int, g: int, b: int) -> str:
    return f"#{max(0, min(255, r)):02x}{max(0, min(255, g)):02x}{max(0, min(255, b)):02x}"


def _lerp_color(c1: str, c2: str, t: float) -> str:
    r1, g1, b1 = _hex_to_rgb(c1)
    r2, g2, b2 = _hex_to_rgb(c2)
    return _rgb_to_hex(
        int(r1 + (r2 - r1) * t),
        int(g1 + (g2 - g1) * t),
        int(b1 + (b2 - b1) * t),
    )


def _star_points(cx: float, cy: float, r_outer: float, r_inner: float) -> list[float]:
    pts: list[float] = []
    for i in range(10):
        angle = math.radians(-90 + i * 36)
        r = r_outer if i % 2 == 0 else r_inner
        pts.extend([cx + r * math.cos(angle), cy + r * math.sin(angle)])
    return pts


class AzharBadge(tk.Canvas):
    """Signature breathing color-cycling 5-point star + 'Azhar' glow pill."""

    _CYCLE_COLORS = ["#ef4444", "#22c55e", "#38bdf8", "#ec4899"]

    def __init__(self, master: Any, bg_color: str) -> None:
        super().__init__(
            master,
            width=126,
            height=38,
            bg=bg_color,
            highlightthickness=0,
            bd=0,
        )
        self._bg_color = bg_color
        self._tick = 0
        self._after_id: str | None = None
        self._animate()

    def set_bg_color(self, bg_color: str) -> None:
        self._bg_color = bg_color
        self.configure(bg=bg_color)

    def _draw_rounded_rect(self, x1: int, y1: int, x2: int, y2: int, r: int, **kwargs: Any) -> None:
        pts = [
            x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r,
            x2, y2 - r, x2, y2, x2 - r, y2, x1 + r, y2,
            x1, y2, x1, y2 - r, x1, y1 + r, x1, y1,
        ]
        self.create_polygon(pts, smooth=True, **kwargs)

    def _animate(self) -> None:
        if not self.winfo_exists():
            return
        self.delete("all")

        # Smooth color transition across the 4 signature hues
        seg = 75
        idx = (self._tick // seg) % len(self._CYCLE_COLORS)
        nxt = (idx + 1) % len(self._CYCLE_COLORS)
        frac = (self._tick % seg) / seg
        base = _lerp_color(self._CYCLE_COLORS[idx], self._CYCLE_COLORS[nxt], frac)

        # Smooth cosine breathing wave 0..1
        breath = 0.5 - 0.5 * math.cos(self._tick * 0.085)
        outer_col = _lerp_color(self._bg_color, base, 0.25 + 0.30 * breath)
        inner_col = _lerp_color(base, "#ffffff", 0.12 + 0.18 * breath)
        star_col = _lerp_color("#ffffff", base, 0.20)

        self._draw_rounded_rect(2, 2, 124, 36, 17, fill=outer_col, outline="")
        self._draw_rounded_rect(6, 5, 120, 33, 14, fill=inner_col, outline="")

        # Breathing 5-point star on the left + "Azhar" name
        star_r = 7.2 + 1.2 * breath
        self.create_polygon(
            _star_points(24, 19, star_r, star_r * 0.45),
            fill=star_col,
            outline="",
        )
        self.create_text(
            74,
            19,
            text=APP_AUTHOR,
            fill="#ffffff",
            font=("Segoe UI", 11, "bold"),
        )

        self._tick += 1
        self._after_id = self.after(55, self._animate)

    def stop(self) -> None:
        if self._after_id:
            try:
                self.after_cancel(self._after_id)
            except Exception:
                pass
            self._after_id = None


class SmoothProgressBar(tk.Canvas):
    """Crisp rounded progress bar with smooth fill and subtle active shimmer."""

    def __init__(self, master: Any, theme: dict[str, str], height: int = 14) -> None:
        super().__init__(
            master,
            height=height,
            bg=theme["card"],
            highlightthickness=0,
            bd=0,
        )
        self._theme = theme
        self._height = height
        self._target = 0.0
        self._current = 0.0
        self._active = False
        self._shimmer_pos = -0.25
        self._mode = "normal"  # "normal" | "merging" | "paused" | "error" | "done"
        self._after_id: str | None = None
        self.bind("<Configure>", lambda _e: self._redraw())
        self._tick()

    def set_theme(self, theme: dict[str, str]) -> None:
        self._theme = theme
        self.configure(bg=theme["card"])
        self._redraw()

    def set_progress(self, percent: float, active: bool = True, mode: str = "normal") -> None:
        self._target = max(0.0, min(100.0, float(percent)))
        self._active = active
        self._mode = mode

    def reset(self) -> None:
        self._target = 0.0
        self._current = 0.0
        self._active = False
        self._mode = "normal"
        self._redraw()

    def _fill_color(self) -> str:
        if self._mode == "paused":
            return self._theme["warning"]
        if self._mode == "error":
            return self._theme["danger"]
        if self._mode == "merging":
            return self._theme["accent"]
        return self._theme["success"]

    def _draw_pill(self, x1: float, y1: float, x2: float, y2: float, fill: str) -> None:
        h = y2 - y1
        if x2 - x1 < h:
            if x2 - x1 > 1:
                self.create_oval(x1, y1, max(x2, x1 + h * 0.6), y2, fill=fill, outline="")
            return
        r = h / 2.0
        self.create_oval(x1, y1, x1 + h, y2, fill=fill, outline="")
        self.create_oval(x2 - h, y1, x2, y2, fill=fill, outline="")
        self.create_rectangle(x1 + r, y1, x2 - r, y2, fill=fill, outline="")

    def _redraw(self) -> None:
        if not self.winfo_exists():
            return
        w = self.winfo_width()
        h = self._height
        if w <= 4:
            return
        self.delete("all")

        # Track
        self._draw_pill(0, 0, w, h, self._theme["progress_bg"])

        # Filled portion
        fill_w = w * (self._current / 100.0)
        base_fill = self._fill_color()
        if fill_w > 1:
            self._draw_pill(0, 0, fill_w, h, base_fill)

            # Subtle light highlight strictly inside the filled bar while active
            if self._active and fill_w > 24:
                band_w = max(36.0, min(90.0, fill_w * 0.25))
                sx1 = self._shimmer_pos * fill_w
                sx2 = sx1 + band_w
                cx1 = max(h / 2.0, sx1)
                cx2 = min(fill_w - h / 2.0, sx2)
                if cx2 > cx1:
                    glow = _lerp_color(base_fill, "#ffffff", 0.35)
                    self.create_rectangle(cx1, 2, cx2, h - 2, fill=glow, outline="")

    def _tick(self) -> None:
        if not self.winfo_exists():
            return
        needs_draw = False
        diff = self._target - self._current
        if abs(diff) > 0.08:
            self._current += diff * 0.28
            needs_draw = True
        elif self._current != self._target:
            self._current = self._target
            needs_draw = True

        if self._active:
            self._shimmer_pos += 0.035
            if self._shimmer_pos > 1.25:
                self._shimmer_pos = -0.35
            needs_draw = True

        if needs_draw:
            self._redraw()

        self._after_id = self.after(35, self._tick)

    def stop(self) -> None:
        if self._after_id:
            try:
                self.after_cancel(self._after_id)
            except Exception:
                pass
            self._after_id = None


class AzharYTDApp(ctk.CTk):
    """Main desktop application window for Azhar YouTube Video Downloader."""

    def __init__(self) -> None:
        super().__init__()

        self.settings = AppSettings.load()
        self.theme_name = self.settings.theme
        self.t = THEMES[self.theme_name]
        self.manager = DownloadManager()

        self._current_info: VideoInfo | None = None
        self._last_completed_path: Path | None = None
        self._thumb_image: ctk.CTkImage | None = None
        self._active_tab = "downloader"
        self._status_state = "idle"
        self._poll_after_id: str | None = None
        self._preview_request_url: str = ""
        self._updating_engine = False

        ctk.set_appearance_mode("dark" if self.theme_name == "dark" else "light")
        ctk.set_default_color_theme("blue")

        self._configure_window()
        self._build_layout()
        self._apply_theme()
        self._poll_events()

    # ---------------------- Window Setup ---------------------- #
    def _configure_window(self) -> None:
        self.title(APP_NAME)
        win_w, win_h = 1040, 740
        self.minsize(920, 680)

        self.update_idletasks()
        sx = max(0, (self.winfo_screenwidth() - win_w) // 2)
        sy = max(0, (self.winfo_screenheight() - win_h) // 2 - 20)
        self.geometry(f"{win_w}x{win_h}+{sx}+{sy}")

        ico_path = get_asset_path("azhar.ico")
        if ico_path:
            try:
                self.iconbitmap(str(ico_path))
            except Exception:
                pass

        self.protocol("WM_DELETE_WINDOW", self._on_close)

    # ---------------------- Layout Construction ---------------------- #
    def _build_layout(self) -> None:
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        # ---- Top Header Bar ---- #
        self.header = ctk.CTkFrame(self, corner_radius=0, height=68)
        self.header.grid(row=0, column=0, sticky="ew")
        self.header.grid_columnconfigure(1, weight=1)
        self.header.grid_propagate(False)

        header_left = ctk.CTkFrame(self.header, fg_color="transparent")
        header_left.grid(row=0, column=0, padx=(20, 10), pady=12, sticky="w")

        self.badge = AzharBadge(header_left, self.t["surface"])
        self.badge.pack(side="left", padx=(0, 14))

        title_box = ctk.CTkFrame(header_left, fg_color="transparent")
        title_box.pack(side="left")

        self.title_label = ctk.CTkLabel(
            title_box,
            text=APP_NAME,
            font=ctk.CTkFont(family="Segoe UI", size=19, weight="bold"),
        )
        self.title_label.pack(anchor="w")

        self.subtitle_label = ctk.CTkLabel(
            title_box,
            text="Fast, reliable video & audio downloads up to 4K Ultra HD",
            font=ctk.CTkFont(family="Segoe UI", size=11),
        )
        self.subtitle_label.pack(anchor="w")

        header_right = ctk.CTkFrame(self.header, fg_color="transparent")
        header_right.grid(row=0, column=2, padx=(10, 20), pady=14, sticky="e")

        self.tab_downloader_btn = ctk.CTkButton(
            header_right,
            text="Downloader",
            width=105,
            height=34,
            corner_radius=8,
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            command=lambda: self._switch_tab("downloader"),
        )
        self.tab_downloader_btn.pack(side="left", padx=(0, 6))

        self.tab_history_btn = ctk.CTkButton(
            header_right,
            text=f"History ({len(self.settings.history)})",
            width=105,
            height=34,
            corner_radius=8,
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            command=lambda: self._switch_tab("history"),
        )
        self.tab_history_btn.pack(side="left", padx=(0, 10))

        self.update_btn = ctk.CTkButton(
            header_right,
            text="↻ Update Engine",
            width=120,
            height=34,
            corner_radius=8,
            font=ctk.CTkFont(family="Segoe UI", size=12),
            command=self._on_update_engine,
        )
        self.update_btn.pack(side="left", padx=(0, 6))

        self.theme_btn = ctk.CTkButton(
            header_right,
            text="☀ Light" if self.theme_name == "dark" else "☾ Dark",
            width=82,
            height=34,
            corner_radius=8,
            font=ctk.CTkFont(family="Segoe UI", size=12),
            command=self._toggle_theme,
        )
        self.theme_btn.pack(side="left")

        # ---- Main Content Area ---- #
        self.content_area = ctk.CTkFrame(self, fg_color="transparent")
        self.content_area.grid(row=1, column=0, sticky="nsew", padx=24, pady=(16, 10))
        self.content_area.grid_columnconfigure(0, weight=1)
        self.content_area.grid_rowconfigure(0, weight=1)

        self._build_downloader_view()
        self._build_history_view()
        self._switch_tab("downloader")

        # ---- Bottom Footer Bar ---- #
        self.footer = ctk.CTkFrame(self, corner_radius=0, height=34)
        self.footer.grid(row=2, column=0, sticky="ew")
        self.footer.grid_columnconfigure(0, weight=1)
        self.footer.grid_propagate(False)

        self.version_label = ctk.CTkLabel(
            self.footer,
            text=f"v{APP_VERSION}  •  Built by {APP_AUTHOR}",
            font=ctk.CTkFont(family="Segoe UI", size=11),
        )
        self.version_label.grid(row=0, column=0, padx=20, pady=6, sticky="e")

    def _build_downloader_view(self) -> None:
        self.downloader_frame = ctk.CTkFrame(self.content_area, fg_color="transparent")
        self.downloader_frame.grid(row=0, column=0, sticky="nsew")
        self.downloader_frame.grid_columnconfigure(0, weight=1)
        self.downloader_frame.grid_rowconfigure(2, weight=1)

        # ---- Card 1: URL + Quality + Folder ---- #
        self.input_card = ctk.CTkFrame(self.downloader_frame, corner_radius=14, border_width=1)
        self.input_card.grid(row=0, column=0, sticky="ew", pady=(0, 12))
        self.input_card.grid_columnconfigure(0, weight=1)

        url_head = ctk.CTkFrame(self.input_card, fg_color="transparent")
        url_head.grid(row=0, column=0, sticky="ew", padx=18, pady=(14, 6))
        url_head.grid_columnconfigure(0, weight=1)

        self.url_heading = ctk.CTkLabel(
            url_head,
            text="YouTube Video Link",
            font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"),
        )
        self.url_heading.grid(row=0, column=0, sticky="w")

        url_row = ctk.CTkFrame(self.input_card, fg_color="transparent")
        url_row.grid(row=1, column=0, sticky="ew", padx=18, pady=(0, 12))
        url_row.grid_columnconfigure(0, weight=1)

        self.url_var = tk.StringVar()
        self.url_entry = ctk.CTkEntry(
            url_row,
            textvariable=self.url_var,
            placeholder_text="Paste YouTube URL here (e.g. https://www.youtube.com/watch?v=...)",
            height=42,
            corner_radius=10,
            font=ctk.CTkFont(family="Segoe UI", size=13),
        )
        self.url_entry.grid(row=0, column=0, sticky="ew", padx=(0, 8))
        self.url_entry.bind("<Return>", lambda _e: self._on_download())
        self.url_entry.bind("<<Paste>>", lambda _e: self.after(120, self._maybe_auto_preview))

        self.paste_btn = ctk.CTkButton(
            url_row,
            text="Paste",
            width=76,
            height=42,
            corner_radius=10,
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            command=self._on_paste,
        )
        self.paste_btn.grid(row=0, column=1, padx=(0, 6))

        self.fetch_btn = ctk.CTkButton(
            url_row,
            text="Preview",
            width=82,
            height=42,
            corner_radius=10,
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            command=self._on_fetch_preview,
        )
        self.fetch_btn.grid(row=0, column=2, padx=(0, 6))

        self.clear_btn = ctk.CTkButton(
            url_row,
            text="Clear",
            width=66,
            height=42,
            corner_radius=10,
            font=ctk.CTkFont(family="Segoe UI", size=12),
            command=self._on_clear_url,
        )
        self.clear_btn.grid(row=0, column=3)

        # Options Row: Quality + Output Folder
        opts_row = ctk.CTkFrame(self.input_card, fg_color="transparent")
        opts_row.grid(row=2, column=0, sticky="ew", padx=18, pady=(0, 16))
        opts_row.grid_columnconfigure(0, weight=0)
        opts_row.grid_columnconfigure(1, weight=1)

        # Left: Quality
        q_box = ctk.CTkFrame(opts_row, fg_color="transparent")
        q_box.grid(row=0, column=0, sticky="w", padx=(0, 24))

        self.quality_heading = ctk.CTkLabel(
            q_box,
            text="Quality Preset",
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
        )
        self.quality_heading.grid(row=0, column=0, sticky="w", pady=(0, 4))

        q_ctrl = ctk.CTkFrame(q_box, fg_color="transparent")
        q_ctrl.grid(row=1, column=0, sticky="w")

        self.quality_var = tk.StringVar(value=self.settings.last_quality)
        self.quality_menu = ctk.CTkOptionMenu(
            q_ctrl,
            variable=self.quality_var,
            values=list(QUALITY_PRESETS.keys()),
            width=190,
            height=36,
            corner_radius=8,
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            command=self._on_quality_change,
        )
        self.quality_menu.pack(side="left", padx=(0, 10))

        self.quality_desc_label = ctk.CTkLabel(
            q_ctrl,
            text=QUALITY_DESCRIPTIONS.get(self.quality_var.get(), ""),
            font=ctk.CTkFont(family="Segoe UI", size=11),
        )
        self.quality_desc_label.pack(side="left")

        # Right: Output Folder
        f_box = ctk.CTkFrame(opts_row, fg_color="transparent")
        f_box.grid(row=0, column=1, sticky="ew")
        f_box.grid_columnconfigure(0, weight=1)

        self.folder_heading = ctk.CTkLabel(
            f_box,
            text="Save Location",
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
        )
        self.folder_heading.grid(row=0, column=0, sticky="w", pady=(0, 4))

        f_ctrl = ctk.CTkFrame(f_box, fg_color="transparent")
        f_ctrl.grid(row=1, column=0, sticky="ew")
        f_ctrl.grid_columnconfigure(0, weight=1)

        self.folder_path_label = ctk.CTkLabel(
            f_ctrl,
            text=self._short_path(self.settings.download_dir),
            anchor="w",
            height=36,
            corner_radius=8,
            padx=12,
            font=ctk.CTkFont(family="Segoe UI", size=11),
        )
        self.folder_path_label.grid(row=0, column=0, sticky="ew", padx=(0, 6))

        self.browse_btn = ctk.CTkButton(
            f_ctrl,
            text="Change",
            width=76,
            height=36,
            corner_radius=8,
            font=ctk.CTkFont(family="Segoe UI", size=12),
            command=self._on_browse_folder,
        )
        self.browse_btn.grid(row=0, column=1, padx=(0, 6))

        self.open_folder_btn = ctk.CTkButton(
            f_ctrl,
            text="Open",
            width=66,
            height=36,
            corner_radius=8,
            font=ctk.CTkFont(family="Segoe UI", size=12),
            command=lambda: open_folder(Path(self.settings.download_dir)),
        )
        self.open_folder_btn.grid(row=0, column=2)

        # ---- Card 2: Video Preview Strip ---- #
        self.preview_card = ctk.CTkFrame(self.downloader_frame, corner_radius=14, border_width=1, height=118)
        self.preview_card.grid(row=1, column=0, sticky="ew", pady=(0, 12))
        self.preview_card.grid_columnconfigure(1, weight=1)
        self.preview_card.grid_propagate(False)

        self.thumb_frame = ctk.CTkFrame(self.preview_card, width=164, height=92, corner_radius=10)
        self.thumb_frame.grid(row=0, column=0, padx=(14, 14), pady=13, sticky="w")
        self.thumb_frame.grid_propagate(False)

        self.thumb_label = ctk.CTkLabel(
            self.thumb_frame,
            text="▶",
            font=ctk.CTkFont(family="Segoe UI", size=28, weight="bold"),
        )
        self.thumb_label.place(relx=0.5, rely=0.5, anchor="center")

        preview_info = ctk.CTkFrame(self.preview_card, fg_color="transparent")
        preview_info.grid(row=0, column=1, sticky="nsew", padx=(0, 18), pady=14)
        preview_info.grid_columnconfigure(0, weight=1)

        self.preview_title_label = ctk.CTkLabel(
            preview_info,
            text="Ready to download",
            anchor="w",
            justify="left",
            font=ctk.CTkFont(family="Segoe UI", size=14, weight="bold"),
        )
        self.preview_title_label.grid(row=0, column=0, sticky="ew")

        self.preview_channel_label = ctk.CTkLabel(
            preview_info,
            text="Paste a YouTube link and click Preview or DOWNLOAD to begin.",
            anchor="w",
            font=ctk.CTkFont(family="Segoe UI", size=12),
        )
        self.preview_channel_label.grid(row=1, column=0, sticky="ew", pady=(4, 8))

        self.preview_meta_row = ctk.CTkFrame(preview_info, fg_color="transparent", height=24)
        self.preview_meta_row.grid(row=2, column=0, sticky="w")

        self.meta_duration_pill = ctk.CTkLabel(
            self.preview_meta_row,
            text="",
            corner_radius=6,
            padx=8,
            pady=2,
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
        )
        self.meta_views_pill = ctk.CTkLabel(
            self.preview_meta_row,
            text="",
            corner_radius=6,
            padx=8,
            pady=2,
            font=ctk.CTkFont(family="Segoe UI", size=11),
        )
        self.meta_res_pill = ctk.CTkLabel(
            self.preview_meta_row,
            text="",
            corner_radius=6,
            padx=8,
            pady=2,
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
        )

        # ---- Card 3: Controls + Progress + Live Stats ---- #
        self.status_card = ctk.CTkFrame(self.downloader_frame, corner_radius=14, border_width=1)
        self.status_card.grid(row=2, column=0, sticky="nsew")
        self.status_card.grid_columnconfigure(0, weight=1)

        # Action Buttons Row
        actions_row = ctk.CTkFrame(self.status_card, fg_color="transparent")
        actions_row.grid(row=0, column=0, sticky="ew", padx=18, pady=(16, 14))
        actions_row.grid_columnconfigure(0, weight=1)

        self.download_btn = ctk.CTkButton(
            actions_row,
            text="↓  DOWNLOAD",
            width=210,
            height=44,
            corner_radius=10,
            font=ctk.CTkFont(family="Segoe UI", size=15, weight="bold"),
            command=self._on_download,
        )
        self.download_btn.grid(row=0, column=0, sticky="w")

        ctrl_group = ctk.CTkFrame(actions_row, fg_color="transparent")
        ctrl_group.grid(row=0, column=1, sticky="e")

        self.resume_btn = ctk.CTkButton(
            ctrl_group,
            text="▶ Resume",
            width=102,
            height=40,
            corner_radius=10,
            state="disabled",
            font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"),
            command=self._on_resume,
        )
        self.resume_btn.pack(side="left", padx=(0, 8))

        self.pause_btn = ctk.CTkButton(
            ctrl_group,
            text="‖ Pause",
            width=96,
            height=40,
            corner_radius=10,
            state="disabled",
            font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"),
            command=self._on_pause,
        )
        self.pause_btn.pack(side="left", padx=(0, 8))

        self.cancel_btn = ctk.CTkButton(
            ctrl_group,
            text="✕ Cancel",
            width=96,
            height=40,
            corner_radius=10,
            state="disabled",
            font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"),
            command=self._on_cancel,
        )
        self.cancel_btn.pack(side="left")

        # Progress Header Row
        prog_head = ctk.CTkFrame(self.status_card, fg_color="transparent")
        prog_head.grid(row=1, column=0, sticky="ew", padx=18, pady=(0, 8))
        prog_head.grid_columnconfigure(0, weight=1)

        self.status_badge = ctk.CTkLabel(
            prog_head,
            text="●  Idle",
            corner_radius=8,
            padx=12,
            pady=4,
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
        )
        self.status_badge.grid(row=0, column=0, sticky="w")

        self.percent_label = ctk.CTkLabel(
            prog_head,
            text="0.0%",
            font=ctk.CTkFont(family="Consolas", size=16, weight="bold"),
        )
        self.percent_label.grid(row=0, column=1, sticky="e")

        # Smooth Progress Bar
        self.progress_bar = SmoothProgressBar(self.status_card, self.t, height=14)
        self.progress_bar.grid(row=2, column=0, sticky="ew", padx=18, pady=(0, 14))

        # Filename + Completion Quick Actions Row (fixed compact height so metric tiles stay visible)
        file_row = ctk.CTkFrame(self.status_card, corner_radius=10, height=44)
        file_row.grid(row=3, column=0, sticky="ew", padx=18, pady=(0, 12))
        file_row.grid_columnconfigure(1, weight=1)
        file_row.grid_propagate(False)
        self.file_row_frame = file_row

        self.filename_key_label = ctk.CTkLabel(
            file_row,
            text="Filename:",
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
        )
        self.filename_key_label.grid(row=0, column=0, padx=(12, 8), pady=8, sticky="w")

        self.filename_val_label = ctk.CTkLabel(
            file_row,
            text="-",
            anchor="w",
            font=ctk.CTkFont(family="Segoe UI", size=12),
        )
        self.filename_val_label.grid(row=0, column=1, padx=(0, 8), pady=8, sticky="ew")

        self.quick_open_frame = ctk.CTkFrame(file_row, fg_color="transparent", width=210, height=28)
        self.quick_open_frame.grid(row=0, column=2, padx=(0, 10), pady=8, sticky="e")

        self.open_file_btn = ctk.CTkButton(
            self.quick_open_frame,
            text="▶ Open File",
            width=92,
            height=28,
            corner_radius=7,
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
            command=self._on_open_last_file,
        )
        self.open_file_btn.pack(side="left", padx=(0, 6))

        self.reveal_file_btn = ctk.CTkButton(
            self.quick_open_frame,
            text="Show in Folder",
            width=106,
            height=28,
            corner_radius=7,
            font=ctk.CTkFont(family="Segoe UI", size=11),
            command=self._on_reveal_last_file,
        )
        self.reveal_file_btn.pack(side="left")
        self.quick_open_frame.grid_remove()

        # 4-Column Metric Tiles
        metrics_grid = ctk.CTkFrame(self.status_card, fg_color="transparent")
        metrics_grid.grid(row=4, column=0, sticky="ew", padx=18, pady=(0, 16))
        for col in range(4):
            metrics_grid.grid_columnconfigure(col, weight=1, uniform="metrics")

        self.metric_tiles: list[ctk.CTkFrame] = []
        self.metric_keys: list[ctk.CTkLabel] = []
        self.metric_vals: dict[str, ctk.CTkLabel] = {}

        metric_defs = [
            ("total", "Total Size"),
            ("downloaded", "Downloaded"),
            ("speed", "Download Speed"),
            ("eta", "Time Remaining"),
        ]
        for idx, (key, title) in enumerate(metric_defs):
            tile = ctk.CTkFrame(metrics_grid, corner_radius=10)
            tile.grid(
                row=0,
                column=idx,
                sticky="ew",
                padx=(0 if idx == 0 else 6, 0 if idx == 3 else 6),
            )
            k_lbl = ctk.CTkLabel(
                tile,
                text=title,
                font=ctk.CTkFont(family="Segoe UI", size=11),
            )
            k_lbl.pack(anchor="w", padx=12, pady=(8, 2))

            v_lbl = ctk.CTkLabel(
                tile,
                text="-",
                font=ctk.CTkFont(family="Consolas", size=13, weight="bold"),
            )
            v_lbl.pack(anchor="w", padx=12, pady=(0, 9))

            self.metric_tiles.append(tile)
            self.metric_keys.append(k_lbl)
            self.metric_vals[key] = v_lbl

    def _build_history_view(self) -> None:
        self.history_frame = ctk.CTkFrame(self.content_area, corner_radius=14, border_width=1)
        self.history_frame.grid(row=0, column=0, sticky="nsew")
        self.history_frame.grid_columnconfigure(0, weight=1)
        self.history_frame.grid_rowconfigure(1, weight=1)

        hist_head = ctk.CTkFrame(self.history_frame, fg_color="transparent")
        hist_head.grid(row=0, column=0, sticky="ew", padx=18, pady=(14, 10))
        hist_head.grid_columnconfigure(0, weight=1)

        self.history_title_lbl = ctk.CTkLabel(
            hist_head,
            text="Download History",
            font=ctk.CTkFont(family="Segoe UI", size=16, weight="bold"),
        )
        self.history_title_lbl.grid(row=0, column=0, sticky="w")

        self.clear_history_btn = ctk.CTkButton(
            hist_head,
            text="Clear List",
            width=92,
            height=32,
            corner_radius=8,
            font=ctk.CTkFont(family="Segoe UI", size=12),
            command=self._on_clear_history,
        )
        self.clear_history_btn.grid(row=0, column=1, sticky="e")

        self.history_scroll = ctk.CTkScrollableFrame(
            self.history_frame,
            fg_color=self.t["card"],
            corner_radius=10,
        )
        self.history_scroll.grid(row=1, column=0, sticky="nsew", padx=14, pady=(0, 14))
        self.history_scroll.grid_columnconfigure(0, weight=1)

        self._render_history()

    # ---------------------- Theme & Styling ---------------------- #
    def _apply_theme(self) -> None:
        t = THEMES[self.theme_name]
        self.t = t

        self.configure(fg_color=t["bg"])
        self.header.configure(fg_color=t["surface"])
        self.footer.configure(fg_color=t["surface"])
        self.badge.set_bg_color(t["surface"])

        self.title_label.configure(text_color=t["text"])
        self.subtitle_label.configure(text_color=t["text_secondary"])
        self.version_label.configure(text_color=t["text_muted"])

        # Cards
        for card in (self.input_card, self.preview_card, self.status_card, self.history_frame):
            card.configure(fg_color=t["card"], border_color=t["border"])

        self.history_scroll.configure(
            fg_color=t["card"],
            scrollbar_button_color=t["border"],
            scrollbar_button_hover_color=t["accent"],
        )

        self.thumb_frame.configure(fg_color=t["card_alt"])
        self.thumb_label.configure(text_color=t["text_muted"])

        # Inputs & labels
        self.url_heading.configure(text_color=t["text"])
        self.url_entry.configure(
            fg_color=t["input_bg"],
            border_color=t["border"],
            text_color=t["text"],
            placeholder_text_color=t["text_muted"],
        )
        self.quality_heading.configure(text_color=t["text"])
        self.quality_menu.configure(
            fg_color=t["input_bg"],
            button_color=t["secondary_btn"],
            button_hover_color=t["secondary_btn_hover"],
            text_color=t["text"],
            dropdown_fg_color=t["card"],
            dropdown_text_color=t["text"],
            dropdown_hover_color=t["secondary_btn_hover"],
        )
        self.quality_desc_label.configure(text_color=t["text_secondary"])

        self.folder_heading.configure(text_color=t["text"])
        self.folder_path_label.configure(fg_color=t["input_bg"], text_color=t["text_secondary"])

        # Preview texts
        self.preview_title_label.configure(text_color=t["text"])
        self.preview_channel_label.configure(text_color=t["text_secondary"])
        self.meta_duration_pill.configure(fg_color=t["pill_bg"], text_color=t["text"])
        self.meta_views_pill.configure(fg_color=t["pill_bg"], text_color=t["text_secondary"])
        self.meta_res_pill.configure(fg_color=t["pill_bg"], text_color=t["accent"])

        # Secondary utility buttons
        for btn in (
            self.paste_btn,
            self.fetch_btn,
            self.clear_btn,
            self.browse_btn,
            self.open_folder_btn,
            self.update_btn,
            self.theme_btn,
            self.clear_history_btn,
            self.reveal_file_btn,
        ):
            btn.configure(
                fg_color=t["secondary_btn"],
                hover_color=t["secondary_btn_hover"],
                text_color=t["text"],
            )

        # Primary & playback buttons
        self.download_btn.configure(
            fg_color=t["accent"],
            hover_color=t["accent_hover"],
            text_color=t["accent_text"],
        )
        self.resume_btn.configure(
            fg_color=t["success"],
            hover_color=t["success_hover"],
            text_color="#ffffff",
        )
        self.pause_btn.configure(
            fg_color=t["warning"],
            hover_color=t["warning_hover"],
            text_color="#0f172a",
        )
        self.cancel_btn.configure(
            fg_color=t["danger"],
            hover_color=t["danger_hover"],
            text_color="#ffffff",
        )
        self.open_file_btn.configure(
            fg_color=t["success"],
            hover_color=t["success_hover"],
            text_color="#ffffff",
        )

        # Progress & Stats
        self.progress_bar.set_theme(t)
        self.percent_label.configure(text_color=t["text"])
        self.file_row_frame.configure(fg_color=t["card_alt"])
        self.filename_key_label.configure(text_color=t["text_secondary"])
        self.filename_val_label.configure(text_color=t["text"])
        self.history_title_lbl.configure(text_color=t["text"])

        for tile in self.metric_tiles:
            tile.configure(fg_color=t["card_alt"])
        for k_lbl in self.metric_keys:
            k_lbl.configure(text_color=t["text_secondary"])
        for v_lbl in self.metric_vals.values():
            v_lbl.configure(text_color=t["text"])

        self._style_status_badge(
            self._status_state,
            self.status_badge.cget("text").replace("●  ", ""),
        )
        self._style_tab_buttons()
        self._render_history()

    def _style_tab_buttons(self) -> None:
        t = self.t
        for name, btn in (("downloader", self.tab_downloader_btn), ("history", self.tab_history_btn)):
            if self._active_tab == name:
                btn.configure(
                    fg_color=t["accent"],
                    hover_color=t["accent_hover"],
                    text_color=t["accent_text"],
                )
            else:
                btn.configure(
                    fg_color=t["secondary_btn"],
                    hover_color=t["secondary_btn_hover"],
                    text_color=t["text"],
                )

    def _style_status_badge(self, state: str, text: str) -> None:
        self._status_state = state
        t = self.t
        color_map = {
            "idle": t["text_secondary"],
            "fetching": t["accent"],
            "downloading": t["success"],
            "merging": t["accent"],
            "paused": t["warning"],
            "completed": t["success"],
            "error": t["danger"],
        }
        fg = color_map.get(state, t["text_secondary"])
        self.status_badge.configure(
            text=f"●  {text}",
            fg_color=t["pill_bg"],
            text_color=fg,
        )

    def _toggle_theme(self) -> None:
        self.theme_name = "light" if self.theme_name == "dark" else "dark"
        self.settings.theme = self.theme_name
        self.settings.save()
        ctk.set_appearance_mode("dark" if self.theme_name == "dark" else "light")
        self.theme_btn.configure(text="☀ Light" if self.theme_name == "dark" else "☾ Dark")
        self._apply_theme()

    def _switch_tab(self, tab_name: str) -> None:
        self._active_tab = tab_name
        if tab_name == "downloader":
            self.history_frame.grid_remove()
            self.downloader_frame.grid()
        else:
            self.downloader_frame.grid_remove()
            self._render_history()
            self.history_frame.grid()
        self._style_tab_buttons()

    # ---------------------- Helpers ---------------------- #
    def _short_path(self, path_str: str, max_len: int = 44) -> str:
        if len(path_str) <= max_len:
            return path_str
        return "..." + path_str[-(max_len - 3):]

    def _set_controls_state(self, mode: str) -> None:
        """Update action button states cleanly: 'idle' | 'downloading' | 'paused'."""
        if mode == "downloading":
            self.download_btn.configure(state="disabled")
            self.resume_btn.configure(state="disabled")
            self.pause_btn.configure(state="normal")
            self.cancel_btn.configure(state="normal")
        elif mode == "paused":
            self.download_btn.configure(state="normal")
            self.resume_btn.configure(state="normal" if self.manager.can_resume else "disabled")
            self.pause_btn.configure(state="disabled")
            self.cancel_btn.configure(state="normal")
        else:
            self.download_btn.configure(state="normal")
            self.resume_btn.configure(state="disabled")
            self.pause_btn.configure(state="disabled")
            self.cancel_btn.configure(state="disabled")

    def _hide_quick_open(self) -> None:
        self.quick_open_frame.grid_remove()

    def _show_quick_open(self) -> None:
        self.quick_open_frame.grid()

    def _truncate_filename(self, name: str, max_len: int = 72) -> str:
        if len(name) <= max_len:
            return name
        return name[: max_len - 18].rstrip() + " ... " + name[-13:]

    def _reset_stats_ui(self) -> None:
        self.progress_bar.reset()
        self.percent_label.configure(text="0.0%")
        self._style_status_badge("idle", "Idle")
        self.filename_val_label.configure(text="-")
        for lbl in self.metric_vals.values():
            lbl.configure(text="-")
        self._hide_quick_open()

    def _reset_preview_ui(self) -> None:
        self._current_info = None
        self._thumb_image = None
        self.thumb_label.configure(image=None, text="▶")
        self.preview_title_label.configure(text="Ready to download")
        self.preview_channel_label.configure(
            text="Paste a YouTube link and click Preview or DOWNLOAD to begin."
        )
        self.meta_duration_pill.pack_forget()
        self.meta_views_pill.pack_forget()
        self.meta_res_pill.pack_forget()

    # ---------------------- User Actions ---------------------- #
    def _on_paste(self) -> None:
        try:
            clip = self.clipboard_get().strip()
        except Exception:
            clip = ""
        if not clip:
            return
        self.url_var.set(clip)
        self._maybe_auto_preview()

    def _maybe_auto_preview(self) -> None:
        raw = self.url_var.get().strip()
        clean = to_watch_url(raw)
        if is_valid_url(clean) and clean != self._preview_request_url:
            self._on_fetch_preview()

    def _on_clear_url(self) -> None:
        self.url_var.set("")
        self._reset_preview_ui()

    def _on_quality_change(self, choice: str) -> None:
        self.quality_desc_label.configure(text=QUALITY_DESCRIPTIONS.get(choice, ""))
        self.settings.last_quality = choice
        self.settings.save()

    def _on_browse_folder(self) -> None:
        chosen = filedialog.askdirectory(
            title="Select Download Folder",
            initialdir=self.settings.download_dir,
        )
        if chosen:
            self.settings.download_dir = chosen
            self.settings.save()
            self.folder_path_label.configure(text=self._short_path(chosen))

    def _on_fetch_preview(self) -> None:
        raw = self.url_var.get().strip()
        if not raw:
            messagebox.showwarning("Missing URL", "Please paste a YouTube link first.")
            return
        clean = to_watch_url(raw)
        if not is_valid_url(clean):
            messagebox.showerror("Invalid URL", "Please enter a valid YouTube link.")
            return

        self._preview_request_url = clean
        self.preview_title_label.configure(text="Fetching video details...")
        self.preview_channel_label.configure(text=clean)
        self.meta_duration_pill.pack_forget()
        self.meta_views_pill.pack_forget()
        self.meta_res_pill.pack_forget()
        self.thumb_label.configure(image=None, text="...")
        self.fetch_btn.configure(state="disabled")
        self.manager.fetch_info(clean)

    def _on_download(self) -> None:
        raw = self.url_var.get().strip()
        if not raw:
            messagebox.showerror("Missing URL", "Please enter a YouTube URL first!")
            return
        clean_url = to_watch_url(raw)
        if not is_valid_url(clean_url):
            messagebox.showerror("Invalid URL", "That doesn't look like a valid URL. Please check and try again.")
            return

        quality = self.quality_var.get()
        if quality not in QUALITY_PRESETS:
            messagebox.showerror("Invalid Quality", "Please select a valid quality preset.")
            return

        output_dir = Path(self.settings.download_dir)
        try:
            output_dir.mkdir(parents=True, exist_ok=True)
        except Exception as exc:
            messagebox.showerror("Folder Error", f"Cannot access download folder:\n{exc}")
            return

        known_title = None
        if self._current_info and self._current_info.url == clean_url:
            known_title = self._current_info.title
        else:
            # Kick off preview in parallel so user sees thumbnail while downloading
            self._preview_request_url = clean_url
            self.manager.fetch_info(clean_url)

        self._last_completed_path = None
        self._reset_stats_ui()
        self._style_status_badge("fetching", "Queued")
        self._set_controls_state("downloading")
        self.manager.start_download(clean_url, quality, output_dir, known_title=known_title)

    def _on_pause(self) -> None:
        self.pause_btn.configure(state="disabled")
        self.manager.pause()

    def _on_resume(self) -> None:
        if self.manager.resume():
            self._set_controls_state("downloading")

    def _on_cancel(self) -> None:
        self.cancel_btn.configure(state="disabled")
        self.pause_btn.configure(state="disabled")
        self.resume_btn.configure(state="disabled")
        self.manager.cancel()

    def _on_open_last_file(self) -> None:
        if self._last_completed_path and self._last_completed_path.exists():
            open_media_file(self._last_completed_path)

    def _on_reveal_last_file(self) -> None:
        if self._last_completed_path:
            reveal_file(self._last_completed_path)

    def _on_update_engine(self) -> None:
        if self._updating_engine:
            return
        if self.manager.is_running:
            messagebox.showinfo("Download Active", "Please wait for the current download to finish before updating.")
            return
        self._updating_engine = True
        self.update_btn.configure(text="Updating...", state="disabled")

        def _worker() -> None:
            ok, msg = update_yt_dlp()
            self.after(0, lambda: self._finish_engine_update(ok, msg))

        threading.Thread(target=_worker, daemon=True).start()

    def _finish_engine_update(self, ok: bool, msg: str) -> None:
        self._updating_engine = False
        self.update_btn.configure(text="↻ Update Engine", state="normal")
        if ok:
            messagebox.showinfo("Engine Update", msg)
        else:
            messagebox.showerror("Engine Update Failed", msg)

    def _on_clear_history(self) -> None:
        if not self.settings.history:
            return
        if messagebox.askyesno(
            "Clear History",
            "Clear the download history list?\n(Your downloaded files on disk will NOT be deleted.)",
        ):
            self.settings.history = []
            self.settings.save()
            self.tab_history_btn.configure(text="History (0)")
            self._render_history()

    # ---------------------- Thumbnail Loading ---------------------- #
    def _load_thumbnail_async(self, url: str) -> None:
        if not url:
            return

        def _worker() -> None:
            try:
                req = Request(url, headers={"User-Agent": "Mozilla/5.0"})
                with urlopen(req, timeout=10) as resp:
                    raw = resp.read()
                img = Image.open(io.BytesIO(raw)).convert("RGB")
                img = ImageOps.fit(img, (164, 92), method=Image.Resampling.LANCZOS)
                self.after(0, lambda im=img: self._set_thumbnail(im))
            except Exception:
                pass

        threading.Thread(target=_worker, daemon=True).start()

    def _set_thumbnail(self, pil_img: Image.Image) -> None:
        if not self.winfo_exists():
            return
        self._thumb_image = ctk.CTkImage(light_image=pil_img, dark_image=pil_img, size=(164, 92))
        self.thumb_label.configure(image=self._thumb_image, text="")

    # ---------------------- History Rendering ---------------------- #
    def _render_history(self) -> None:
        for child in self.history_scroll.winfo_children():
            child.destroy()

        t = self.t
        if not self.settings.history:
            empty = ctk.CTkLabel(
                self.history_scroll,
                text="No completed downloads yet.\nVideos and audio you download will appear here for quick access.",
                justify="center",
                fg_color="transparent",
                font=ctk.CTkFont(family="Segoe UI", size=13),
                text_color=t["text_muted"],
            )
            empty.pack(pady=80)
            return

        for item in self.settings.history:
            row = ctk.CTkFrame(self.history_scroll, fg_color=t["card_alt"], corner_radius=10)
            row.pack(fill="x", pady=4, padx=4)
            row.grid_columnconfigure(0, weight=1)

            info_col = ctk.CTkFrame(row, fg_color="transparent")
            info_col.grid(row=0, column=0, sticky="ew", padx=14, pady=10)

            ctk.CTkLabel(
                info_col,
                text=item.get("title", "Untitled"),
                anchor="w",
                font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"),
                text_color=t["text"],
            ).pack(anchor="w")

            meta = f"{item.get('quality', '')}  •  {item.get('file_size', '-')}  •  {item.get('timestamp', '')}"
            ctk.CTkLabel(
                info_col,
                text=meta,
                anchor="w",
                font=ctk.CTkFont(family="Segoe UI", size=11),
                text_color=t["text_secondary"],
            ).pack(anchor="w", pady=(2, 0))

            btns = ctk.CTkFrame(row, fg_color="transparent")
            btns.grid(row=0, column=1, padx=12, pady=10, sticky="e")

            file_path = Path(item.get("file_path", ""))
            exists = file_path.exists()

            play_btn = ctk.CTkButton(
                btns,
                text="▶ Play" if exists else "Moved",
                width=74,
                height=30,
                corner_radius=8,
                state="normal" if exists else "disabled",
                fg_color=t["success"] if exists else t["secondary_btn"],
                hover_color=t["success_hover"],
                text_color="#ffffff" if exists else t["text_muted"],
                font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
                command=lambda p=file_path: open_media_file(p),
            )
            play_btn.pack(side="left", padx=(0, 6))

            dir_btn = ctk.CTkButton(
                btns,
                text="Folder",
                width=68,
                height=30,
                corner_radius=8,
                fg_color=t["secondary_btn"],
                hover_color=t["secondary_btn_hover"],
                text_color=t["text"],
                font=ctk.CTkFont(family="Segoe UI", size=11),
                command=lambda p=file_path: reveal_file(p),
            )
            dir_btn.pack(side="left")

    # ---------------------- Event Queue Polling ---------------------- #
    def _poll_events(self) -> None:
        if not self.winfo_exists():
            return
        try:
            while True:
                ev = self.manager.events.get_nowait()
                self._handle_event(ev)
        except queue.Empty:
            pass
        self._poll_after_id = self.after(40, self._poll_events)

    def _handle_event(self, ev: DownloadEvent) -> None:
        p = ev.payload

        if ev.kind == "info":
            self.fetch_btn.configure(state="normal")
            info: VideoInfo = p["info"]
            if self._preview_request_url and info.url != self._preview_request_url:
                return
            self._current_info = info
            self.preview_title_label.configure(text=info.title)
            self.preview_channel_label.configure(text=info.uploader or "YouTube Video")

            self.meta_duration_pill.configure(text=f"⏱ {info.duration_text}")
            self.meta_duration_pill.pack(side="left", padx=(0, 6))

            if info.views_text:
                self.meta_views_pill.configure(text=info.views_text)
                self.meta_views_pill.pack(side="left", padx=(0, 6))
            else:
                self.meta_views_pill.pack_forget()

            if info.max_height:
                tag = (
                    "4K 2160p" if info.max_height >= 2160
                    else "2K 1440p" if info.max_height >= 1440
                    else f"Up to {info.max_height}p"
                )
                self.meta_res_pill.configure(text=tag)
                self.meta_res_pill.pack(side="left")
            else:
                self.meta_res_pill.pack_forget()

            self._load_thumbnail_async(info.thumbnail_url)

        elif ev.kind == "info_error":
            self.fetch_btn.configure(state="normal")
            if not self.manager.is_running:
                self.thumb_label.configure(image=None, text="!")
                self.preview_title_label.configure(text="Could not load preview")
                self.preview_channel_label.configure(text=p.get("message", "Unknown error"))

        elif ev.kind == "status":
            state = p.get("state", "idle")
            text = p.get("status", "Idle")
            self._style_status_badge(state, text)
            if state == "merging":
                self.progress_bar.set_progress(99.0, active=True, mode="merging")

        elif ev.kind == "filename":
            self.filename_val_label.configure(text=self._truncate_filename(p.get("filename", "-")))

        elif ev.kind == "progress":
            pct = p.get("percent")
            if pct is not None:
                mode = "merging" if p.get("speed") == "Merging" else "normal"
                self.progress_bar.set_progress(pct, active=True, mode=mode)
                self.percent_label.configure(text=f"{pct:.1f}%")
            if "total" in p:
                self.metric_vals["total"].configure(text=str(p["total"]))
            if "downloaded" in p:
                self.metric_vals["downloaded"].configure(text=str(p["downloaded"]))
            if "speed" in p:
                self.metric_vals["speed"].configure(text=str(p["speed"]))
            if "eta" in p:
                self.metric_vals["eta"].configure(text=str(p["eta"]))

        elif ev.kind == "paused":
            self._style_status_badge("paused", "Paused (partial kept)")
            self.progress_bar.set_progress(self.progress_bar._target, active=False, mode="paused")
            self.metric_vals["speed"].configure(text="Paused")
            self._set_controls_state("paused")

        elif ev.kind == "cancelled":
            self._reset_stats_ui()
            self._set_controls_state("idle")

        elif ev.kind == "completed":
            self.progress_bar.set_progress(100.0, active=False, mode="done")
            self.percent_label.configure(text="100.0%")
            self._style_status_badge("completed", "Completed")
            self.filename_val_label.configure(text=self._truncate_filename(p.get("filename", "-"), max_len=54))
            self.metric_vals["total"].configure(text=p.get("file_size", "-"))
            self.metric_vals["downloaded"].configure(text="100%")
            self.metric_vals["speed"].configure(text="Done")
            self.metric_vals["eta"].configure(text="00:00")

            self._last_completed_path = Path(p.get("file_path", ""))
            self._show_quick_open()
            self._set_controls_state("idle")

            # Save to persistent history
            self.settings.add_history(
                HistoryEntry(
                    title=p.get("title", "Video"),
                    quality=p.get("quality", ""),
                    file_path=p.get("file_path", ""),
                    file_size=p.get("file_size", "-"),
                    timestamp=p.get("timestamp", ""),
                )
            )
            self.tab_history_btn.configure(text=f"History ({len(self.settings.history)})")
            messagebox.showinfo(
                "Download Complete",
                f"Saved successfully!\n\nFile: {p.get('filename', '')}\nSize: {p.get('file_size', '-')}",
            )

        elif ev.kind == "error":
            self.progress_bar.set_progress(self.progress_bar._target, active=False, mode="error")
            self._style_status_badge("error", "Error")
            self._set_controls_state("idle")
            messagebox.showerror("Download Failed", p.get("message", "An unknown error occurred."))

    # ---------------------- Clean Shutdown ---------------------- #
    def _on_close(self) -> None:
        if self.manager.is_running:
            if not messagebox.askyesno(
                "Download in Progress",
                "A download is currently running.\nDo you want to stop it and exit?",
            ):
                return
            self.manager.pause()

        if self._poll_after_id:
            try:
                self.after_cancel(self._poll_after_id)
            except Exception:
                pass
        self.badge.stop()
        self.progress_bar.stop()
        self.destroy()
