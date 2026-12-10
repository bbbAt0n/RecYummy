"""Regression tests for downloader error handling."""

import json
import subprocess

import pytest

import yt_dlp

from video_downloader import downloader, errors


def _patch_yt_dlp(monkeypatch, exc_to_raise):
    """Patch yt_dlp.YoutubeDL so extract_info() raises exc_to_raise."""
    class _FakeYDL:
        def __init__(self, opts):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def extract_info(self, url, download=False):
            raise exc_to_raise

    monkeypatch.setattr(yt_dlp, "YoutubeDL", _FakeYDL)


def test_download_yt_dlp_failure_raises_download_error(monkeypatch):
    signed = "https://example.com/video.m3u8?token=abc123&expires=1700000000"
    _patch_yt_dlp(monkeypatch, yt_dlp.utils.DownloadError("failed"))
    with pytest.raises(errors.DownloadError) as excinfo:
        downloader.Downloader().download(signed, "/tmp/out.mp4")
    assert isinstance(excinfo.value, errors.DownloadError)


def test_download_yt_dlp_failure_does_not_leak_signed_params(monkeypatch):
    signed = "https://example.com/video.m3u8?token=abc123&expires=1700000000"
    _patch_yt_dlp(monkeypatch, yt_dlp.utils.DownloadError("failed"))
    with pytest.raises(errors.DownloadError) as excinfo:
        downloader.Downloader().download(signed, "/tmp/out.mp4")
    msg = str(excinfo.value)
    assert "token=abc123" not in msg
    assert "expires=1700000000" not in msg
    assert "video.m3u8" in msg


def test_download_yt_dlp_http_error_detail(monkeypatch):
    class _FakeHTTPError(yt_dlp.utils.YoutubeDLError):
        pass

    exc = _FakeHTTPError()
    exc.status = 404
    signed = "https://example.com/video.m3u8?token=abc123"
    _patch_yt_dlp(monkeypatch, exc)
    with pytest.raises(errors.DownloadError) as excinfo:
        downloader.Downloader().download(signed, "/tmp/out.mp4")
    msg = str(excinfo.value)
    assert "HTTP 404" in msg
    assert "token=abc123" not in msg


def test_verify_mp4_missing_ffprobe(monkeypatch):
    def fake_run(cmd, *args, **kwargs):
        raise FileNotFoundError("ffprobe not found")

    monkeypatch.setattr(subprocess, "run", fake_run)
    with pytest.raises(errors.DownloadError) as excinfo:
        downloader.Downloader().verify_mp4("/tmp/some.mp4")
    msg = str(excinfo.value)
    assert "FFprobe" in msg
    assert "not found" in msg.lower() or "PATH" in msg


def test_verify_mp4_invalid_file(monkeypatch):
    def fake_run(cmd, *args, **kwargs):
        raise subprocess.CalledProcessError(1, cmd, stderr=b"ffprobe: invalid file")

    monkeypatch.setattr(subprocess, "run", fake_run)
    with pytest.raises(errors.DownloadError) as excinfo:
        downloader.Downloader().verify_mp4("/tmp/some.mp4")
    msg = str(excinfo.value)
    assert "FFprobe failed" in msg


def test_verify_mp4_no_video_stream(monkeypatch):
    fake_output = json.dumps(
        {
            "format": {"format_name": "mp4"},
            "streams": [{"codec_type": "audio", "codec_name": "aac"}],
        }
    ).encode()

    def fake_run(cmd, *args, **kwargs):
        if cmd[0] == "ffprobe":
            return subprocess.CompletedProcess(cmd, 0, stdout=fake_output, stderr=b"")
        return subprocess.run(cmd, *args, **kwargs)

    monkeypatch.setattr(subprocess, "run", fake_run)
    with pytest.raises(errors.DownloadError) as excinfo:
        downloader.Downloader().verify_mp4("/tmp/some.mp4")
    assert "no video or audio stream" in str(excinfo.value)


def test_verify_mp4_no_audio_stream(monkeypatch):
    fake_output = json.dumps(
        {
            "format": {"format_name": "mp4"},
            "streams": [{"codec_type": "video", "codec_name": "h264"}],
        }
    ).encode()

    def fake_run(cmd, *args, **kwargs):
        if cmd[0] == "ffprobe":
            return subprocess.CompletedProcess(cmd, 0, stdout=fake_output, stderr=b"")
        return subprocess.run(cmd, *args, **kwargs)

    monkeypatch.setattr(subprocess, "run", fake_run)
    with pytest.raises(errors.DownloadError) as excinfo:
        downloader.Downloader().verify_mp4("/tmp/some.mp4")
    assert "no video or audio stream" in str(excinfo.value)


def test_remux_command_includes_overwrite_and_noninteractive(monkeypatch):
    captured = {}

    def fake_run(cmd, *args, **kwargs):
        captured["cmd"] = cmd
        captured["kwargs"] = kwargs
        return subprocess.CompletedProcess(cmd, 0, stdout=b"", stderr=b"")

    monkeypatch.setattr(subprocess, "run", fake_run)
    downloader.Downloader()._remux_to_mp4("/tmp/input.ts", "/tmp/out.mp4")
    assert "-y" in captured["cmd"]
    assert captured["kwargs"].get("stdin") == subprocess.DEVNULL


def test_remux_missing_ffmpeg(monkeypatch):
    def fake_run(cmd, *args, **kwargs):
        raise FileNotFoundError("ffmpeg not found")

    monkeypatch.setattr(subprocess, "run", fake_run)
    with pytest.raises(errors.DownloadError) as excinfo:
        downloader.Downloader()._remux_to_mp4("/tmp/input.ts", "/tmp/out.mp4")
    msg = str(excinfo.value)
    assert "FFmpeg" in msg
    assert "not found" in msg.lower() or "PATH" in msg


def test_remux_stderr_does_not_leak_signed_params(monkeypatch):
    signed = "https://example.com/video.m3u8?token=abc123&expires=1700000000"

    def fake_run(cmd, *args, **kwargs):
        raise subprocess.CalledProcessError(
            1, cmd, stderr=f"ffmpeg: error at {signed}\n".encode()
        )

    monkeypatch.setattr(subprocess, "run", fake_run)
    with pytest.raises(errors.DownloadError) as excinfo:
        downloader.Downloader()._remux_to_mp4("/tmp/input.ts", "/tmp/out.mp4")
    msg = str(excinfo.value)
    assert "FFmpeg" in msg
    assert "exit code 1" in msg
    assert "token=abc123" not in msg
    assert "expires=1700000000" not in msg
    assert "video.m3u8" in msg


def test_verify_mp4_stderr_does_not_leak_signed_params(monkeypatch):
    signed = "https://example.com/video.m3u8?token=abc123&expires=1700000000"

    def fake_run(cmd, *args, **kwargs):
        raise subprocess.CalledProcessError(
            1, cmd, stderr=f"ffprobe: error at {signed}\n".encode()
        )

    monkeypatch.setattr(subprocess, "run", fake_run)
    with pytest.raises(errors.DownloadError) as excinfo:
        downloader.Downloader().verify_mp4("/tmp/some.mp4")
    msg = str(excinfo.value)
    assert "FFprobe" in msg
    assert "exit code 1" in msg
    assert "token=abc123" not in msg
    assert "expires=1700000000" not in msg
    assert "video.m3u8" in msg


def test_youtube_skips_spoofed_headers_and_applies_browser_cookies(monkeypatch):
    captured = {}

    class _FakeYDL:
        def __init__(self, opts):
            captured["opts"] = opts

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def extract_info(self, url, download=False):
            return {
                "id": "dQw4w9WgXcQ",
                "title": "Test Video",
                "formats": [
                    {"format_id": "137", "height": 1080, "vcodec": "avc1", "acodec": "none", "ext": "mp4"}
                ],
            }

    monkeypatch.setattr(yt_dlp, "YoutubeDL", _FakeYDL)
    info = downloader.Downloader().get_info(
        "https://youtu.be/dQw4w9WgXcQ",
        cookies_from_browser="firefox",
        lang="en",
    )
    assert info["title"] == "Test Video"
    assert "http_headers" not in captured["opts"]
    assert captured["opts"]["cookiesfrombrowser"] == ("firefox",)


def test_dpapi_cookie_error_localized():
    err = Exception("Failed to decrypt with DPAPI")
    assert "DPAPI" in downloader._exception_detail(err, lang="ru")
    assert "DPAPI" in downloader._exception_detail(err, lang="en")
    bot_err = Exception("Sign in to confirm you're not a bot")
    assert "Settings" in downloader._exception_detail(bot_err, lang="en")
    missing_db = Exception("could not find firefox cookies database")
    assert "not found" in downloader._exception_detail(missing_db, lang="en").lower()


def test_youtube_cookiefile_validation_and_readonly_copy(monkeypatch, tmp_path):
    # Incomplete cookies without LOGIN_INFO must raise an explicit diagnostic error
    bad_ck = tmp_path / "bad_cookies.txt"
    bad_ck.write_text(".youtube.com\tTRUE\t/\tTRUE\t0\t__Secure-3PAPISID\tabc\n", encoding="utf-8")
    with pytest.raises(errors.DownloadError) as excinfo:
        downloader.Downloader().get_info("https://youtu.be/dQw4w9WgXcQ", cookies=str(bad_ck), lang="en")
    assert "LOGIN_INFO" in str(excinfo.value)

    # Valid cookies must be copied to a temporary file so yt-dlp never modifies the user's file
    good_ck = tmp_path / "good_cookies.txt"
    original_content = (
        ".youtube.com\tTRUE\t/\tTRUE\t0\tLOGIN_INFO\tvalid_login\n"
        ".youtube.com\tTRUE\t/\tTRUE\t0\t__Secure-3PAPISID\tvalid_sid\n"
    )
    good_ck.write_text(original_content, encoding="utf-8")

    class _FakeYDL:
        def __init__(self, opts):
            self.ck = opts["cookiefile"]

        def __enter__(self):
            return self

        def __exit__(self, *args):
            # Simulate yt-dlp overwriting its cookiefile on exit
            with open(self.ck, "w", encoding="utf-8") as f:
                f.write("# overwritten by yt-dlp\n")
            return False

        def extract_info(self, url, download=False):
            return {
                "id": "dQw4w9WgXcQ",
                "title": "Test Video",
                "formats": [
                    {"format_id": "137", "height": 1080, "vcodec": "avc1", "acodec": "none", "ext": "mp4"}
                ],
            }

    monkeypatch.setattr(yt_dlp, "YoutubeDL", _FakeYDL)
    info = downloader.Downloader().get_info("https://youtu.be/dQw4w9WgXcQ", cookies=str(good_ck), lang="en")
    assert info["title"] == "Test Video"
    assert good_ck.read_text(encoding="utf-8") == original_content
