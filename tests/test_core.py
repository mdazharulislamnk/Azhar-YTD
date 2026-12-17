"""Automated tests for Azhar YouTube Video Downloader core modules."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from app.binaries import find_ffmpeg, find_quickjs, find_yt_dlp, get_asset_path
from app.config import QUALITY_PRESETS
from app.downloader import DownloadManager, parse_progress_line, translate_error
from app.utils import (
    build_unique_output_path,
    extract_youtube_video_id,
    format_bytes,
    format_duration,
    is_valid_url,
    sanitize_filename,
    to_watch_url,
)


class TestUtils(unittest.TestCase):
    def test_to_watch_url_variants(self) -> None:
        vid = "dQw4w9WgXcQ"
        expected = f"https://www.youtube.com/watch?v={vid}"
        cases = [
            f"https://www.youtube.com/watch?v={vid}&si=abc123&t=42s",
            f"https://youtu.be/{vid}?si=xyz",
            f"https://www.youtube.com/shorts/{vid}?feature=share",
            f"https://www.youtube.com/shorts/{vid}/",
            f"https://youtube.com/live/{vid}?si=123",
            f"https://www.youtube.com/embed/{vid}",
            f"https://music.youtube.com/watch?v={vid}&list=RD123",
            f"youtu.be/{vid}",
        ]
        for url in cases:
            with self.subTest(url=url):
                self.assertEqual(to_watch_url(url), expected)
                self.assertEqual(extract_youtube_video_id(url), vid)

    def test_is_valid_url(self) -> None:
        self.assertTrue(is_valid_url("https://www.youtube.com/watch?v=jNQXAC9IVRw"))
        self.assertFalse(is_valid_url("not a url"))
        self.assertFalse(is_valid_url(""))

    def test_sanitize_filename(self) -> None:
        self.assertEqual(sanitize_filename('My: "Cool" / Video*?<>|'), "My Cool Video")
        self.assertEqual(sanitize_filename("CON"), "_CON")
        self.assertEqual(sanitize_filename("   ...   "), "video")
        bangla = "পাগল করা সুরের গজল। হৃদয় উজাড় করে ভালোবাসি তোমায়। Hridoy Ujar Kore Valobashi Tomay।Sharif Mahmud"
        self.assertEqual(sanitize_filename(bangla), bangla)

    def test_build_unique_output_path(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            folder = Path(td)
            p1 = build_unique_output_path(folder, "Test Video", "Best Available")
            self.assertEqual(p1.parent.name, "Video")
            self.assertEqual(p1.name, "Test Video.mp4")
            p1.write_text("x")

            p2 = build_unique_output_path(folder, "Test Video", "Best Available")
            self.assertEqual(p2.parent.name, "Video")
            self.assertEqual(p2.name, "Test Video (1).mp4")

            p3 = build_unique_output_path(folder, "Another Video", "1080p")
            self.assertEqual(p3.parent.name, "Video")
            self.assertEqual(p3.name, "Another Video.mp4")

            p4 = build_unique_output_path(folder, "Test Song", "Audio Only")
            self.assertEqual(p4.parent.name, "Audio")
            self.assertEqual(p4.name, "Test Song.m4a")

    def test_formatters(self) -> None:
        self.assertEqual(format_duration(65), "01:05")
        self.assertEqual(format_duration(3661), "1:01:01")
        self.assertEqual(format_bytes(1024 * 1024 * 12.5), "12.50 MB")


class TestDownloaderParsing(unittest.TestCase):
    def test_all_9_presets_exist(self) -> None:
        expected = [
            "Best Available",
            "4K (2160p)",
            "2K (1440p)",
            "1080p",
            "720p",
            "480p",
            "360p",
            "144p",
            "Audio Only",
        ]
        self.assertEqual(list(QUALITY_PRESETS.keys()), expected)

    def test_parse_progress_standard(self) -> None:
        line = "[download]  45.2% of   52.34MiB at    4.21MiB/s ETA 00:07"
        res = parse_progress_line(line)
        self.assertIsNotNone(res)
        assert res is not None
        self.assertAlmostEqual(res["percent"], 45.2)
        self.assertEqual(res["total"], "52.34MiB")
        self.assertEqual(res["speed"], "4.21MiB/s")
        self.assertEqual(res["eta"], "00:07")

    def test_parse_progress_tilde_size(self) -> None:
        line = "[download]  12.5% of ~ 120.50MiB at Unknown B/s ETA Unknown"
        res = parse_progress_line(line)
        self.assertIsNotNone(res)
        assert res is not None
        self.assertAlmostEqual(res["percent"], 12.5)
        self.assertEqual(res["total"], "120.50MiB")
        self.assertEqual(res["speed"], "Calculating...")

    def test_parse_complete_line(self) -> None:
        line = "[download] 100% of   18.42MiB in 00:00:04 at 4.55MiB/s"
        res = parse_progress_line(line)
        self.assertIsNotNone(res)
        assert res is not None
        self.assertEqual(res["percent"], 100.0)
        self.assertEqual(res["total"], "18.42MiB")

    def test_translate_error(self) -> None:
        self.assertIn("private", translate_error("ERROR: [youtube] xyz: Private video").lower())
        self.assertIn("network", translate_error("ERROR: Unable to download webpage: getaddrinfo failed").lower())


class TestBundledAssetsAndBinaries(unittest.TestCase):
    def test_bundled_files_present(self) -> None:
        self.assertIsNotNone(find_yt_dlp())
        self.assertIsNotNone(find_ffmpeg())
        self.assertIsNotNone(find_quickjs())
        self.assertIsNotNone(get_asset_path("azhar.ico"))
        self.assertIsNotNone(get_asset_path("logo.png"))

    def test_live_info_and_download_smoke(self) -> None:
        """End-to-end test downloading a tiny 18-second YouTube video + FFmpeg merge."""
        mgr = DownloadManager()
        url = "https://www.youtube.com/watch?v=jNQXAC9IVRw"
        with tempfile.TemporaryDirectory() as td:
            out_dir = Path(td)
            mgr.start_download(url, "144p", out_dir)
            completed_event = None
            error_event = None
            for _ in range(1200):  # up to 60s
                try:
                    ev = mgr.events.get(timeout=0.05)
                except Exception:
                    continue
                if ev.kind == "completed":
                    completed_event = ev
                    break
                if ev.kind == "error":
                    error_event = ev
                    break
            self.assertIsNone(error_event, f"Download errored: {error_event}")
            self.assertIsNotNone(completed_event, "Download timed out without completing")
            assert completed_event is not None
            saved_path = Path(completed_event.payload["file_path"])
            self.assertTrue(saved_path.exists(), f"Expected file missing: {saved_path}")
            self.assertGreater(saved_path.stat().st_size, 10_000)


if __name__ == "__main__":
    unittest.main()
