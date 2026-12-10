"""Tests for audio-only MP3 download, conversion, and verification."""

import json
import os
import subprocess

import pytest
import yt_dlp

from video_downloader import errors
from video_downloader.downloader import Downloader
from video_downloader.url_utils import suggest_filename


def test_suggest_filename_mp3():
    u_vod = "https://cdn.example.com/vod/creator_one/2026-10-17,19-21/index.m3u8?expires=123"
    assert suggest_filename(u_vod, ext="mp3") == "creator_one_2026-10-17_19-21.mp3"
    assert suggest_filename("https://example.com/video", "192k", ext="mp3") == "192k.mp3"
    assert suggest_filename("https://example.com/video", ext="mp3") == "audio.mp3"


def test_convert_to_mp3_transcodes_audio(monkeypatch):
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
    dl._convert_to_mp3("in.webm", "out.mp3", bitrate="320k")

    assert "-vn" in captured_cmd
    assert "-c:a" in captured_cmd
    assert captured_cmd[captured_cmd.index("-c:a") + 1] == "libmp3lame"
    assert "-b:a" in captured_cmd
    assert captured_cmd[captured_cmd.index("-b:a") + 1] == "320k"


def test_convert_to_mp3_copies_audio_only_mp3(monkeypatch):
    dl = Downloader()
    fake_probe = {"streams": [{"codec_type": "audio", "codec_name": "mp3"}]}
    captured_cmd = []

    def fake_run(cmd, *args, **kwargs):
        if "ffprobe" in cmd[0]:
            return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps(fake_probe).encode(), stderr=b"")
        captured_cmd.extend(cmd)
        return subprocess.CompletedProcess(cmd, 0, stdout=b"", stderr=b"")

    monkeypatch.setattr(subprocess, "run", fake_run)
    dl._convert_to_mp3("in.mp3", "out.mp3")

    assert captured_cmd[captured_cmd.index("-c:a") + 1] == "copy"


def test_convert_to_mp3_raises_without_audio_stream(monkeypatch):
    dl = Downloader()
    fake_probe = {"streams": [{"codec_type": "video", "codec_name": "h264"}]}

    def fake_run(cmd, *args, **kwargs):
        return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps(fake_probe).encode(), stderr=b"")

    monkeypatch.setattr(subprocess, "run", fake_run)
    with pytest.raises(errors.DownloadError):
        dl._convert_to_mp3("silent.mp4", "out.mp3")


def test_download_audio_only_uses_bestaudio_and_renames(monkeypatch, tmp_path):
    captured_opts = {}
    converted = []

    class _FakeYDL:
        def __init__(self, opts):
            captured_opts.update(opts)

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def extract_info(self, url, download=True):
            return {"id": "abc", "title": "My Cool Track: Live", "requested_downloads": []}

    monkeypatch.setattr(yt_dlp, "YoutubeDL", _FakeYDL)
    dl = Downloader()
    monkeypatch.setattr(dl, "_find_downloaded", lambda base, info: str(tmp_path / "audio.webm"))
    monkeypatch.setattr(
        dl,
        "_convert_to_mp3",
        lambda inp, out, bitrate="192k": converted.append((inp, out, bitrate)),
    )

    out_placeholder = str(tmp_path / "192k.mp3")
    result = dl.download(
        "https://www.youtube.com/watch?v=abc123",
        out_placeholder,
        audio_only=True,
        audio_bitrate="320k",
    )

    assert captured_opts["format"] == "bestaudio/best"
    assert "merge_output_format" not in captured_opts
    expected_out = os.path.join(str(tmp_path), "My Cool Track_ Live.mp3")
    assert result == expected_out
    assert converted == [(str(tmp_path / "audio.webm"), expected_out, "320k")]


def test_verify_mp3(monkeypatch):
    dl = Downloader()
    fake_probe = {
        "format": {"format_name": "mp3", "duration": "123.5", "bit_rate": "192000"},
        "streams": [{"codec_type": "audio", "codec_name": "mp3", "bit_rate": "192000"}],
    }
    monkeypatch.setattr(
        subprocess,
        "run",
        lambda cmd, *a, **kw: subprocess.CompletedProcess(cmd, 0, stdout=json.dumps(fake_probe).encode(), stderr=b""),
    )
    info = dl.verify_mp3("track.mp3")
    assert info["format"] == "mp3"
    assert info["audio_codec"] == "mp3"
    assert info["duration"] == 123.5

    no_audio_probe = {"format": {"format_name": "mp4"}, "streams": [{"codec_type": "video", "codec_name": "h264"}]}
    monkeypatch.setattr(
        subprocess,
        "run",
        lambda cmd, *a, **kw: subprocess.CompletedProcess(cmd, 0, stdout=json.dumps(no_audio_probe).encode(), stderr=b""),
    )
    with pytest.raises(errors.DownloadError):
        dl.verify_mp3("bad.mp3")
