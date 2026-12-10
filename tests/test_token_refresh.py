"""Tests for persistent caching, token expiry detection, and link renewal."""

import os
import tempfile
import pytest

from video_downloader.downloader import Downloader, is_token_expired_error
from video_downloader.errors import DownloadError, ExpiryError, TokenExpiredError
from video_downloader.url_utils import _d, extract_stream_slug, suggest_filename


def test_extract_stream_slug_signed_vod():
    url_hl = "https://cdn.example.com/hl/creator_two/2026-10-25,18-57/index.m3u8?request_id=abc&expires=1700000000"
    url_vod = "https://cdn.example.com/vod/creator_one/2026-10-17,19-21/index.m3u8?request_id=xyz&expires=1700000000"

    assert extract_stream_slug(url_hl) == "creator_two_2026-10-25_18-57"
    assert extract_stream_slug(url_vod) == "creator_one_2026-10-17_19-21"


def test_extract_stream_slug_youtube_and_live():
    yt_url = "https://www.youtube.com/watch?v=dQw4w9WgXcQ&t=10s"
    yt_short = "https://youtu.be/dQw4w9WgXcQ"
    cam_url = f"https://{_d('c3RyaXBjaGF0')}.com/anna_model"

    assert extract_stream_slug(yt_url) == "yt_dQw4w9WgXcQ"
    assert extract_stream_slug(yt_short) == "yt_dQw4w9WgXcQ"
    assert extract_stream_slug(cam_url) == "anna_model_live"


def test_suggest_filename_hl_and_vod():
    url_hl = "https://cdn.example.com/hl/creator_two/2026-10-25,18-57/index.m3u8?request_id=123"
    url_vod = "https://cdn.example.com/vod/model_name/2026-10-17,19-21/index.m3u8"

    assert suggest_filename(url_hl, "max") == "creator_two_2026-10-25_18-57_max.mp4"
    assert suggest_filename(url_vod, "720p") == "model_name_2026-10-17_19-21_720p.mp4"


def test_token_expired_error_hierarchy():
    err = TokenExpiredError("HTTP 410 Gone", percent=45.2)
    assert isinstance(err, ExpiryError)
    assert isinstance(err, DownloadError)
    assert err.percent == 45.2
    assert "410" in str(err)


def test_is_token_expired_error():
    assert is_token_expired_error(Exception("HTTP Error 410: Gone")) is True
    assert is_token_expired_error(Exception("Download failed: HTTP 410 (Gone. Giving up after 10 retries)")) is True
    assert is_token_expired_error(Exception("Ссылка устарела")) is True
    assert is_token_expired_error(Exception("Connection timed out")) is False
    assert is_token_expired_error(TokenExpiredError()) is True


def test_cache_dir_and_cached_data_helpers(tmp_path):
    out_file = str(tmp_path / "video.mp4")
    url = "https://cdn.example.com/hl/creator_two/2026-10-25,18-57/index.m3u8?token=1"
    cache_dir = Downloader.get_cache_dir(out_file, url, "best")

    expected_cache_dir = os.path.join(str(tmp_path), ".cache", "creator_two_2026-10-25_18-57_best")
    assert cache_dir == expected_cache_dir

    assert Downloader.has_cached_data(cache_dir) is False

    os.makedirs(cache_dir, exist_ok=True)
    part_file = os.path.join(cache_dir, "download.part")
    with open(part_file, "wb") as f:
        f.write(b"part_data")

    assert Downloader.has_cached_data(cache_dir) is True


def test_downloader_raises_token_expired_error_and_preserves_cache(monkeypatch, tmp_path):
    class _FakeHTTP410Error(Exception):
        pass

    import yt_dlp

    class _FakeYDL:
        def __init__(self, opts):
            self.opts = opts

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def extract_info(self, url, download=True):
            # Simulate writing partial fragment before hitting 410
            outtmpl = self.opts.get("outtmpl")
            part_path = f"{outtmpl}.part"
            with open(part_path, "wb") as f:
                f.write(b"fragment_0_bytes")

            for hook in self.opts.get("progress_hooks", []):
                hook({"status": "downloading", "percent": 12.5, "downloaded_bytes": 1024})

            raise yt_dlp.utils.DownloadError("ERROR: [hlsnative] HTTP Error 410: Gone")

    monkeypatch.setattr(yt_dlp, "YoutubeDL", _FakeYDL)

    dl = Downloader()
    url = "https://cdn.example.com/hl/creator_two/2026-10-25,18-57/index.m3u8?token=old"
    out_file = str(tmp_path / "creator_two_max.mp4")
    cache_dir = Downloader.get_cache_dir(out_file, url, "best")

    with pytest.raises(TokenExpiredError) as excinfo:
        dl.download(url, out_file)

    assert excinfo.value.percent == 12.5
    # Cache must NOT be wiped out!
    assert os.path.isdir(cache_dir)
    assert Downloader.has_cached_data(cache_dir) is True

