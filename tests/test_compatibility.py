"""Tests for MP4 codec compatibility (H.264 and AAC) for After Effects and Windows Media Player."""

import json
import os
import subprocess
import pytest

from video_downloader.downloader import Downloader
from video_downloader.gui import DownloadTask, VideoDownloaderApp


def test_inspect_media_codecs(monkeypatch):
    dl = Downloader()
    fake_probe = {
        "streams": [
            {"codec_type": "video", "codec_name": "h264"},
            {"codec_type": "audio", "codec_name": "opus"},
        ]
    }

    def fake_run(cmd, *args, **kwargs):
        return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps(fake_probe).encode(), stderr=b"")

    monkeypatch.setattr(subprocess, "run", fake_run)
    v, a = dl._inspect_media_codecs("dummy.mp4")
    assert v == "h264"
    assert a == "opus"


def test_remux_transcodes_opus_to_aac(monkeypatch):
    dl = Downloader()
    fake_probe = {
        "streams": [
            {"codec_type": "video", "codec_name": "h264"},
            {"codec_type": "audio", "codec_name": "opus"},
        ]
    }
    captured_cmd = []

    def fake_run(cmd, *args, **kwargs):
        if "ffprobe" in cmd[0]:
            return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps(fake_probe).encode(), stderr=b"")
        captured_cmd.extend(cmd)
        return subprocess.CompletedProcess(cmd, 0, stdout=b"", stderr=b"")

    monkeypatch.setattr(subprocess, "run", fake_run)
    dl._remux_to_mp4("in.webm", "out.mp4")

    # Video should be copied since it's h264
    assert "-c:v" in captured_cmd
    idx_v = captured_cmd.index("-c:v")
    assert captured_cmd[idx_v + 1] == "copy"

    # Audio should be converted to AAC since it's opus
    assert "-c:a" in captured_cmd
    idx_a = captured_cmd.index("-c:a")
    assert captured_cmd[idx_a + 1] == "aac"


def test_remux_transcodes_vp9_to_h264(monkeypatch):
    dl = Downloader()
    fake_probe = {
        "streams": [
            {"codec_type": "video", "codec_name": "vp9"},
            {"codec_type": "audio", "codec_name": "aac"},
        ]
    }
    captured_cmd = []

    def fake_run(cmd, *args, **kwargs):
        if "ffprobe" in cmd[0]:
            return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps(fake_probe).encode(), stderr=b"")
        captured_cmd.extend(cmd)
        return subprocess.CompletedProcess(cmd, 0, stdout=b"", stderr=b"")

    monkeypatch.setattr(subprocess, "run", fake_run)
    dl._remux_to_mp4("in.webm", "out.mp4")

    # Video should be converted to libx264 since it's vp9
    assert "-c:v" in captured_cmd
    idx_v = captured_cmd.index("-c:v")
    assert captured_cmd[idx_v + 1] == "libx264"

    # Audio should be copied since it's already aac
    assert "-c:a" in captured_cmd
    idx_a = captured_cmd.index("-c:a")
    assert captured_cmd[idx_a + 1] == "copy"


def test_remux_copies_standard_h264_aac(monkeypatch):
    dl = Downloader()
    fake_probe = {
        "streams": [
            {"codec_type": "video", "codec_name": "h264"},
            {"codec_type": "audio", "codec_name": "aac"},
        ]
    }
    captured_cmd = []

    def fake_run(cmd, *args, **kwargs):
        if "ffprobe" in cmd[0]:
            return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps(fake_probe).encode(), stderr=b"")
        captured_cmd.extend(cmd)
        return subprocess.CompletedProcess(cmd, 0, stdout=b"", stderr=b"")

    monkeypatch.setattr(subprocess, "run", fake_run)
    dl._remux_to_mp4("in.mp4", "out.mp4")

    assert "-c:v" in captured_cmd
    idx_v = captured_cmd.index("-c:v")
    assert captured_cmd[idx_v + 1] == "copy"

    assert "-c:a" in captured_cmd
    idx_a = captured_cmd.index("-c:a")
    assert captured_cmd[idx_a + 1] == "copy"


def test_fix_mp4_compatibility(tmp_path, monkeypatch):
    dl = Downloader()
    test_file = tmp_path / "video.mp4"
    test_file.write_bytes(b"dummy")

    fake_probe = {
        "streams": [
            {"codec_type": "video", "codec_name": "h264"},
            {"codec_type": "audio", "codec_name": "opus"},
        ]
    }

    def fake_run(cmd, *args, **kwargs):
        if "ffprobe" in cmd[0]:
            return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps(fake_probe).encode(), stderr=b"")
        # Simulate creating the output file in remux
        out_f = cmd[-1]
        with open(out_f, "wb") as f:
            f.write(b"fixed_data")
        return subprocess.CompletedProcess(cmd, 0, stdout=b"", stderr=b"")

    monkeypatch.setattr(subprocess, "run", fake_run)
    res = dl.fix_mp4_compatibility(str(test_file))

    assert res == str(test_file)
    assert os.path.isfile(test_file)
    assert test_file.read_bytes() == b"fixed_data"


def test_get_info_deduplicates_and_prefers_h264(monkeypatch):
    class _FakeYDL:
        def __init__(self, opts):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def extract_info(self, url, download=False):
            return {
                "id": "123",
                "title": "Sample",
                "formats": [
                    {"format_id": "sb0", "vcodec": "none", "acodec": "none", "ext": "mhtml"},
                    {"format_id": "251", "vcodec": "none", "acodec": "opus", "height": None},
                    {"format_id": "140", "vcodec": "none", "acodec": "mp4a.40.2", "height": None},
                    {"format_id": "248", "vcodec": "vp9", "acodec": "none", "height": 1080},
                    {"format_id": "137", "vcodec": "avc1.640028", "acodec": "none", "height": 1080},
                    {"format_id": "399", "vcodec": "av01", "acodec": "none", "height": 1080},
                    {"format_id": "136", "vcodec": "avc1.4d401f", "acodec": "none", "height": 720},
                ],
            }

    import yt_dlp
    monkeypatch.setattr(yt_dlp, "YoutubeDL", _FakeYDL)

    dl = Downloader()
    info = dl.get_info("https://youtube.com/watch?v=123")
    fmts = info["formats"]

    # Storyboards and audio-only must be filtered out
    assert not any(f["format_id"] in {"sb0", "251", "140"} for f in fmts)

    # 1080p must pick H.264 format 137
    fmt_1080 = next(f for f in fmts if f["height"] == 1080)
    assert fmt_1080["format_id"] == "137"
    assert "avc1" in fmt_1080["vcodec"]

    # 720p must be present
    fmt_720 = next(f for f in fmts if f["height"] == 720)
    assert fmt_720["format_id"] == "136"


def test_remux_transcodes_hevc_to_h264_and_hides_console(monkeypatch):
    import sys

    dl = Downloader()
    fake_probe = {
        "streams": [
            {"codec_type": "video", "codec_name": "hevc"},
            {"codec_type": "audio", "codec_name": "aac"},
        ]
    }
    captured_cmd = []
    captured_kwargs = []

    def fake_run(cmd, *args, **kwargs):
        captured_kwargs.append(kwargs)
        if "ffprobe" in cmd[0]:
            return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps(fake_probe).encode(), stderr=b"")
        captured_cmd.extend(cmd)
        return subprocess.CompletedProcess(cmd, 0, stdout=b"", stderr=b"")

    monkeypatch.setattr(subprocess, "run", fake_run)
    dl._remux_to_mp4("tiktok_hevc.mp4", "out.mp4")

    assert "-c:v" in captured_cmd
    idx_v = captured_cmd.index("-c:v")
    assert captured_cmd[idx_v + 1] == "libx264"
    assert "-c:a" in captured_cmd
    idx_a = captured_cmd.index("-c:a")
    assert captured_cmd[idx_a + 1] == "copy"
    if sys.platform == "win32":
        assert all(kw.get("creationflags") == subprocess.CREATE_NO_WINDOW for kw in captured_kwargs)
