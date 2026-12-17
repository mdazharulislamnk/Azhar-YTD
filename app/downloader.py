"""Thread-safe download engine managing metadata fetch, download, pause, resume, and cancel."""

from __future__ import annotations

import json
import os
import queue
import re
import subprocess
import sys
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from app.binaries import find_ffmpeg, find_quickjs, find_yt_dlp, subprocess_kwargs
from app.config import QUALITY_PRESETS
from app.utils import build_unique_output_path, format_bytes, format_duration, format_views

# Regex patterns for yt-dlp progress output
PROGRESS_RE = re.compile(
    r"\[download\]\s+"
    r"(?:(?P<pct>\d+(?:\.\d+)?)%\s+of\s+~?\s*(?P<tot1>[\d\.]+[KMGTP]?i?B)"
    r"|(?P<done>[\d\.]+[KMGTP]?i?B)\s+of\s+~?\s*(?P<tot2>[\d\.]+[KMGTP]?i?B))"
    r"(?:\s+at\s+(?P<speed>(?:[\d\.]+[KMGTP]?i?B/s|Unknown\s+\S+)))?"
    r"(?:\s+ETA\s+(?P<eta>\S+))?",
    re.IGNORECASE,
)

COMPLETE_RE = re.compile(
    r"\[download\]\s+(?P<pct>100(?:\.0+)?)%\s+of\s+~?\s*(?P<tot>[\d\.]+[KMGTP]?i?B)\s+in\s+(?P<time>\S+)",
    re.IGNORECASE,
)

PERCENT_ONLY_RE = re.compile(r"\[download\]\s+(\d+(?:\.\d+)?)%")


@dataclass
class VideoInfo:
    url: str
    title: str
    uploader: str = ""
    duration_text: str = "--:--"
    views_text: str = ""
    thumbnail_url: str = ""
    max_height: int | None = None


@dataclass
class DownloadEvent:
    kind: str  # "info", "info_error", "status", "progress", "filename", "paused", "cancelled", "completed", "error"
    payload: dict[str, Any] = field(default_factory=dict)


def kill_process_tree(proc: subprocess.Popen | None) -> None:
    """Terminate a subprocess and all of its child processes cleanly (Windows-safe)."""
    if proc is None or proc.poll() is not None:
        return
    try:
        if sys.platform == "win32":
            subprocess.run(
                ["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=10,
                **subprocess_kwargs(),
            )
        else:
            proc.terminate()
    except Exception:
        try:
            proc.kill()
        except Exception:
            pass
    try:
        proc.wait(timeout=5)
    except Exception:
        pass


def translate_error(raw_output: str) -> str:
    """Convert raw yt-dlp stderr/stdout into a clear, actionable message."""
    err_match = re.search(r"ERROR:\s*(.*)", raw_output, re.DOTALL)
    detail = err_match.group(1).strip() if err_match else raw_output.strip()
    low = detail.lower()

    if "private video" in low:
        return "This video is private and cannot be downloaded."
    if "video unavailable" in low or "this video is not available" in low:
        return "This video is unavailable or has been removed from YouTube."
    if "sign in to confirm your age" in low or "age-restricted" in low:
        return "This video is age-restricted by YouTube and requires sign-in."
    if "getaddrinfo failed" in low or "unable to download webpage" in low or "timed out" in low:
        return "Network error — please check your internet connection and try again."
    if "not a valid url" in low or "unsupported url" in low:
        return "Invalid or unsupported URL. Please paste a valid YouTube link."
    if "ffmpeg" in low and ("not found" in low or "could not find codec" in low):
        return "FFmpeg error — ensure ffmpeg.exe is present in the app's bin folder."
    if "requested format is not available" in low:
        return "The selected quality is not available for this video. Try 'Best Available'."

    # Keep first meaningful line(s) concise
    lines = [ln.strip() for ln in detail.splitlines() if ln.strip()]
    if lines:
        return "\n".join(lines[:3])
    return "Download failed. Check the URL, your internet connection, or click 'Update Engine'."


def _compute_downloaded_str(pct: float | None, tot: str, done_raw: str | None) -> str:
    """Compute human-readable downloaded amount (e.g. '56.8 MiB') from percentage & total size."""
    if done_raw:
        return done_raw
    if pct is not None and tot and tot != "-":
        m = re.match(r"([\d\.]+)\s*([KMGTP]?i?B)", tot, re.IGNORECASE)
        if m:
            try:
                val = float(m.group(1)) * (pct / 100.0)
                unit = m.group(2)
                return f"{val:.2f} {unit}"
            except ValueError:
                pass
        return f"{pct:.1f}% of {tot}"
    return "-"


def parse_progress_line(line: str) -> dict[str, Any] | None:
    """Parse a yt-dlp progress or completion stdout line into structured metrics."""
    m = PROGRESS_RE.search(line)
    if m:
        pct_str = m.group("pct")
        pct = float(pct_str) if pct_str else None
        tot = m.group("tot1") or m.group("tot2") or "-"
        speed = m.group("speed") or "-"
        if "unknown" in speed.lower():
            speed = "Calculating..."
        eta = m.group("eta") or "-"
        if eta.lower() == "unknown":
            eta = "--:--"
        downloaded_text = _compute_downloaded_str(pct, tot, m.group("done"))
        return {
            "percent": pct,
            "total": tot,
            "downloaded": downloaded_text,
            "speed": speed,
            "eta": eta,
            "complete": False,
        }

    mc = COMPLETE_RE.search(line)
    if mc:
        tot = mc.group("tot")
        return {
            "percent": 100.0,
            "total": tot,
            "downloaded": f"{tot} of {tot}",
            "speed": "-",
            "eta": "00:00",
            "complete": True,
        }

    mp = PERCENT_ONLY_RE.search(line)
    if mp:
        try:
            return {"percent": float(mp.group(1)), "complete": False}
        except ValueError:
            pass
    return None


class DownloadManager:
    """Coordinates metadata fetching and video/audio downloads on background threads."""

    def __init__(self) -> None:
        self.events: queue.Queue[DownloadEvent] = queue.Queue()
        self._lock = threading.Lock()
        self._process: subprocess.Popen | None = None
        self._is_running = False
        self._stop_requested = False
        self._cancel_requested = False

        # Saved state for reliable Pause -> Resume
        self._last_command: list[str] | None = None
        self._last_output_path: Path | None = None
        self._last_quality: str = "Best Available"
        self._last_title: str = ""
        self._tracked_files: set[Path] = set()

        # Preserve video stream stats during audio download / FFmpeg merge
        self._last_video_stats: dict[str, str] = {
            "total": "-",
            "downloaded": "-",
            "speed": "-",
        }

    @property
    def is_running(self) -> bool:
        with self._lock:
            return self._is_running

    @property
    def can_resume(self) -> bool:
        with self._lock:
            return (not self._is_running) and (self._last_command is not None)

    def _emit(self, kind: str, **payload: Any) -> None:
        self.events.put(DownloadEvent(kind=kind, payload=payload))

    def _base_yt_dlp_args(self) -> tuple[list[str], str | None]:
        """Build base yt-dlp command with bundled FFmpeg and QuickJS runtime."""
        yt_dlp = find_yt_dlp()
        if not yt_dlp:
            return [], "yt-dlp.exe was not found. Please reinstall Azhar YouTube Video Downloader."

        args = [
            str(yt_dlp),
            "--no-config",
            "--no-playlist",
            "--newline",
            "--encoding",
            "utf-8",
        ]

        ffmpeg = find_ffmpeg()
        if ffmpeg:
            args.extend(["--ffmpeg-location", str(ffmpeg.parent)])

        qjs = find_quickjs()
        if qjs:
            args.extend(["--js-runtimes", f"quickjs:{qjs}"])

        return args, None

    # ---------------------- Metadata Fetch ---------------------- #
    def fetch_info(self, url: str) -> None:
        """Fetch video metadata (title, channel, duration, thumbnail) asynchronously."""
        threading.Thread(target=self._fetch_info_worker, args=(url,), daemon=True).start()

    def _fetch_info_worker(self, url: str) -> None:
        base_args, err = self._base_yt_dlp_args()
        if err:
            self._emit("info_error", message=err, url=url)
            return

        cmd = base_args + ["--dump-single-json", "--skip-download", "--no-warnings", url]
        try:
            res = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="ignore",
                timeout=45,
                **subprocess_kwargs(),
            )
            if res.returncode != 0 or not res.stdout.strip():
                self._emit("info_error", message=translate_error(res.stderr or res.stdout), url=url)
                return

            data = json.loads(res.stdout)
            heights = [
                f.get("height")
                for f in (data.get("formats") or [])
                if isinstance(f.get("height"), int)
            ]
            max_h = max(heights) if heights else None
            info = VideoInfo(
                url=url,
                title=data.get("title") or "Untitled Video",
                uploader=data.get("uploader") or data.get("channel") or "",
                duration_text=format_duration(data.get("duration")),
                views_text=format_views(data.get("view_count")),
                thumbnail_url=data.get("thumbnail") or "",
                max_height=max_h,
            )
            self._emit("info", info=info)
        except subprocess.TimeoutExpired:
            self._emit("info_error", message="Fetching video details timed out.", url=url)
        except Exception as exc:
            self._emit("info_error", message=f"Could not inspect video: {exc}", url=url)

    # ---------------------- Download Lifecycle ---------------------- #
    def start_download(
        self,
        url: str,
        quality: str,
        output_dir: Path,
        known_title: str | None = None,
    ) -> None:
        with self._lock:
            if self._is_running:
                return
            self._is_running = True
            self._stop_requested = False
            self._cancel_requested = False
            self._tracked_files.clear()
            self._last_video_stats = {"total": "-", "downloaded": "-", "speed": "-"}
            self._last_quality = quality

        threading.Thread(
            target=self._download_worker,
            args=(url, quality, output_dir, known_title, False),
            daemon=True,
        ).start()

    def resume(self) -> bool:
        """Resume a previously paused download."""
        with self._lock:
            if self._is_running or not self._last_command or not self._last_output_path:
                return False
            self._is_running = True
            self._stop_requested = False
            self._cancel_requested = False
            cmd = list(self._last_command)
            output_path = self._last_output_path
            quality = self._last_quality
            title = self._last_title

        self._emit("status", status="Resuming...", state="downloading")
        threading.Thread(
            target=self._run_process_worker,
            args=(cmd, output_path, quality, title),
            daemon=True,
        ).start()
        return True

    def pause(self) -> None:
        """Pause active download while keeping partial files for later resume."""
        with self._lock:
            if not self._is_running:
                return
            self._stop_requested = True
            self._cancel_requested = False
            proc = self._process
        self._emit("status", status="Pausing...", state="paused")
        threading.Thread(target=kill_process_tree, args=(proc,), daemon=True).start()

    def cancel(self) -> None:
        """Cancel active or paused download and clean up all partial temp files."""
        with self._lock:
            was_running = self._is_running
            self._cancel_requested = True
            self._stop_requested = False
            proc = self._process
            if not was_running:
                self._last_command = None

        if was_running:
            self._emit("status", status="Cancelling...", state="idle")
            threading.Thread(target=kill_process_tree, args=(proc,), daemon=True).start()
        else:
            self._cleanup_partial_files()
            self._emit("cancelled")

    def _cleanup_partial_files(self) -> None:
        """Remove tracked .part / .ytdl / intermediate stream files safely."""
        with self._lock:
            files_to_check = list(self._tracked_files)
            output_path = self._last_output_path
            self._tracked_files.clear()

        candidates: set[Path] = set()
        for f in files_to_check:
            candidates.add(f)
            candidates.add(Path(str(f) + ".part"))
            candidates.add(Path(str(f) + ".ytdl"))

        if output_path:
            candidates.add(Path(str(output_path) + ".part"))
            candidates.add(Path(str(output_path) + ".ytdl"))
            # Also catch yt-dlp format-suffixed partials like "Title.f137.mp4.part"
            try:
                stem = output_path.stem
                if output_path.parent.exists():
                    for item in output_path.parent.iterdir():
                        if item.name.startswith(stem) and (
                            item.name.endswith(".part")
                            or item.name.endswith(".ytdl")
                            or ".part-" in item.name
                        ):
                            candidates.add(item)
            except Exception:
                pass

        # Brief retry loop in case Windows antivirus/process takes a moment to release handles
        for _ in range(5):
            remaining = []
            for path in candidates:
                if path.exists():
                    try:
                        path.unlink()
                    except Exception:
                        remaining.append(path)
            if not remaining:
                break
            candidates = set(remaining)
            time.sleep(0.2)

    def _download_worker(
        self,
        url: str,
        quality: str,
        output_dir: Path,
        known_title: str | None,
        _is_resume: bool,
    ) -> None:
        base_args, err = self._base_yt_dlp_args()
        if err:
            self._finish_with_error(err)
            return

        if quality != "Audio Only" and find_ffmpeg() is None:
            self._finish_with_error(
                "FFmpeg was not found!\n\nVideo downloads require ffmpeg.exe to merge high-quality video and audio."
            )
            return

        try:
            title = (known_title or "").strip()
            if not title:
                self._emit("status", status="Fetching video info...", state="fetching")
                title_cmd = base_args + ["--print", "%(title)s", "--skip-download", "--no-warnings", url]
                title_proc = subprocess.run(
                    title_cmd,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="ignore",
                    timeout=45,
                    **subprocess_kwargs(),
                )
                with self._lock:
                    if self._cancel_requested:
                        self._is_running = False
                        self._emit("cancelled")
                        return
                    if self._stop_requested:
                        self._is_running = False
                        self._emit("paused", can_resume=False)
                        return

                title = next((ln.strip() for ln in title_proc.stdout.splitlines() if ln.strip()), "")
                if not title:
                    self._finish_with_error(translate_error(title_proc.stderr or title_proc.stdout))
                    return

            output_path = build_unique_output_path(output_dir, title, quality)
            self._emit("filename", filename=output_path.name)

            format_code = QUALITY_PRESETS.get(quality, QUALITY_PRESETS["Best Available"])
            if quality == "Audio Only":
                cmd = base_args + [
                    "--continue",
                    "-f", format_code,
                    "-o", str(output_path),
                    url,
                ]
            else:
                cmd = base_args + [
                    "--continue",
                    "-f", format_code,
                    "--merge-output-format", "mp4",
                    "-o", str(output_path),
                    url,
                ]

            with self._lock:
                self._last_command = cmd
                self._last_output_path = output_path
                self._last_title = title
                self._tracked_files.add(output_path)

            self._run_process_worker(cmd, output_path, quality, title)

        except subprocess.TimeoutExpired:
            self._finish_with_error("Timed out while contacting YouTube. Please check your connection.")
        except Exception as exc:
            self._finish_with_error(str(exc))

    def _run_process_worker(
        self,
        cmd: list[str],
        output_path: Path,
        quality: str,
        title: str,
    ) -> None:
        is_audio_only = quality == "Audio Only"
        current_stream = "audio" if is_audio_only else "video"
        output_lines: list[str] = []

        self._emit("status", status="Starting download...", state="downloading")

        try:
            proc = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="ignore",
                bufsize=1,
                **subprocess_kwargs(),
            )
            with self._lock:
                self._process = proc

            assert proc.stdout is not None
            for raw_line in proc.stdout:
                line = raw_line.strip()
                if not line:
                    continue
                output_lines.append(line)

                if line.startswith("[download] Destination:"):
                    dest_str = line.split("Destination:", 1)[1].strip()
                    dest_path = Path(dest_str)
                    with self._lock:
                        self._tracked_files.add(dest_path)

                    low = dest_path.name.lower()
                    if is_audio_only:
                        current_stream = "audio"
                    elif low.endswith((".m4a", ".webm", ".opus")) and (
                        ".f140" in low
                        or ".f251" in low
                        or ".f250" in low
                        or ".f249" in low
                        or ".f139" in low
                        or ".f234" in low
                        or ".f233" in low
                        or low.endswith(".m4a")
                    ):
                        current_stream = "audio"
                        self._emit("status", status="Downloading audio...", state="downloading")
                    else:
                        current_stream = "video"
                        self._emit("status", status="Downloading video...", state="downloading")

                elif line.startswith("[Merger]") or "Merging formats into" in line:
                    self._emit("status", status="Merging video & audio...", state="merging")
                    if not is_audio_only:
                        self._emit(
                            "progress",
                            percent=99.0,
                            total=self._last_video_stats["total"],
                            downloaded=self._last_video_stats["downloaded"],
                            speed="Merging",
                            eta="Almost done",
                        )

                elif line.startswith("[download]"):
                    parsed = parse_progress_line(line)
                    if parsed:
                        show_stats = is_audio_only or current_stream == "video"
                        if show_stats:
                            status_lbl = "Downloading audio..." if is_audio_only else "Downloading video..."
                            self._emit("status", status=status_lbl, state="downloading")
                            self._emit("progress", **parsed)
                            if current_stream == "video":
                                if parsed.get("total"):
                                    self._last_video_stats["total"] = parsed["total"]
                                if parsed.get("downloaded"):
                                    self._last_video_stats["downloaded"] = parsed["downloaded"]
                                if parsed.get("speed"):
                                    self._last_video_stats["speed"] = parsed["speed"]

                with self._lock:
                    if self._stop_requested or self._cancel_requested:
                        break

            proc.wait()
            full_output = "\n".join(output_lines)

            with self._lock:
                stopped = self._stop_requested
                cancelled = self._cancel_requested
                self._process = None
                self._is_running = False

            if stopped:
                self._emit("paused", can_resume=True)
                return

            if cancelled:
                self._cleanup_partial_files()
                with self._lock:
                    self._last_command = None
                self._emit("cancelled")
                return

            if "WARNING: FFmpeg not found" in full_output and not is_audio_only:
                self._emit(
                    "error",
                    message="FFmpeg not found! Video and audio could not be merged.",
                )
                return

            if proc.returncode == 0:
                # Locate actual final file (in case audio ext differed slightly)
                final_path = output_path
                if not final_path.exists():
                    for tracked in list(self._tracked_files):
                        if tracked.exists() and not tracked.name.endswith(".part"):
                            final_path = tracked
                            break

                file_size = (
                    format_bytes(final_path.stat().st_size)
                    if final_path.exists()
                    else self._last_video_stats.get("total", "-")
                )
                with self._lock:
                    self._last_command = None
                    self._tracked_files.clear()

                self._emit(
                    "completed",
                    title=title,
                    quality=quality,
                    file_path=str(final_path),
                    filename=final_path.name,
                    file_size=file_size,
                    timestamp=datetime.now().strftime("%Y-%m-%d %H:%M"),
                )
            else:
                self._emit("error", message=translate_error(full_output))

        except FileNotFoundError:
            self._finish_with_error("yt-dlp.exe was not found in the application directory.")
        except Exception as exc:
            self._finish_with_error(str(exc))

    def _finish_with_error(self, message: str) -> None:
        with self._lock:
            self._is_running = False
            self._process = None
        self._emit("error", message=message)
