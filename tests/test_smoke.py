"""Smoke tests for Phase 01: HLS parsing and quality selection."""

import os

import pytest

import video_downloader
from video_downloader import errors, hls, url_utils

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIXTURE_DIR = os.path.join(PROJECT_ROOT, "fixtures", "hls-vod")
MASTER = os.path.join(FIXTURE_DIR, "master.m3u8")


def test_package_version() -> None:
    assert video_downloader.__version__ == "0.1.0"


def test_module_cli_help() -> None:
    import subprocess
    import sys

    res = subprocess.run(
        [sys.executable, "-m", "video_downloader", "--help"],
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert res.returncode == 0
    assert "video_downloader" in res.stdout


def test_errors_hierarchy() -> None:
    assert issubclass(errors.PlaylistError, errors.VideoDownloaderError)
    assert issubclass(errors.DownloadError, errors.VideoDownloaderError)
    assert issubclass(errors.QualityNotFoundError, errors.VideoDownloaderError)
    assert issubclass(errors.ExpiryError, errors.VideoDownloaderError)
    assert issubclass(errors.DownloadCancelledError, errors.VideoDownloaderError)



def test_parse_master_playlist() -> None:
    variants = hls.parse_master_playlist(MASTER)
    assert len(variants) == 2
    heights = {v["height"] for v in variants}
    assert heights == {360, 720}
    # Each variant has a valid media playlist URL, resolution and bandwidth.
    for v in variants:
        assert v["url"].endswith(".m3u8")
        assert v["RESOLUTION"] is not None
        assert v["height"] is not None
        assert int(v["BANDWIDTH"]) > 0


def test_select_quality_by_height() -> None:
    variants = hls.parse_master_playlist(MASTER)
    assert hls.select_quality(variants, "720p")["height"] == 720
    assert hls.select_quality(variants, "360p")["height"] == 360
    assert hls.select_quality(variants, "720")["height"] == 720


def test_select_quality_best_worst() -> None:
    variants = hls.parse_master_playlist(MASTER)
    assert hls.select_quality(variants, "best")["height"] == 720
    assert hls.select_quality(variants, "worst")["height"] == 360


def test_select_quality_by_index() -> None:
    variants = hls.parse_master_playlist(MASTER)
    assert hls.select_quality(variants, "0") is variants[0]
    assert hls.select_quality(variants, "1") is variants[1]


def test_select_quality_invalid() -> None:
    variants = hls.parse_master_playlist(MASTER)
    with pytest.raises(errors.QualityNotFoundError):
        hls.select_quality(variants, "1080p")
    with pytest.raises(errors.QualityNotFoundError):
        hls.select_quality(variants, "999")
    with pytest.raises(errors.QualityNotFoundError):
        hls.select_quality(variants, "")


def test_parse_master_playlist_malformed() -> None:
    with pytest.raises(errors.PlaylistError):
        hls.parse_master_playlist(os.path.join(FIXTURE_DIR, "does-not-exist.m3u8"))


def test_parse_master_playlist_no_streams() -> None:
    # A playlist with no STREAM-INF entries should raise PlaylistError.
    import tempfile

    with tempfile.NamedTemporaryFile("w", suffix=".m3u8", delete=False) as f:
        f.write("#EXTM3U\n#EXT-X-VERSION:3\n#EXT-X-ENDLIST\n")
        path = f.name
    try:
        with pytest.raises(errors.PlaylistError):
            hls.parse_master_playlist(path)
    finally:
        os.unlink(path)


def _bandwidth_variants(bandwidths):
    """Build same-height variants with the given (string) bandwidths."""
    return [
        {
            "url": f"media/stream-{i}.m3u8",
            "RESOLUTION": "1280x720",
            "height": 720,
            "BANDWIDTH": str(bw),
            "CODECS": "avc1.42E01E",
        }
        for i, bw in enumerate(bandwidths)
    ]


def test_best_selects_highest_bandwidth_numeric() -> None:
    variants = _bandwidth_variants([900000, 1200000, 2500000])
    selected = hls.select_quality(variants, "best")
    assert int(selected["BANDWIDTH"]) == 2500000


def test_worst_selects_lowest_bandwidth_numeric() -> None:
    variants = _bandwidth_variants([900000, 1200000, 2500000])
    selected = hls.select_quality(variants, "worst")
    assert int(selected["BANDWIDTH"]) == 900000


def test_sanitize_url_drops_query_and_fragment() -> None:
    url = "https://example.com/video/master.m3u8?token=abc123&expires=1700000000#sec"
    assert url_utils.sanitize_url(url) == "https://example.com/video/master.m3u8"


def test_sanitize_url_preserves_scheme_hostname_port_and_path() -> None:
    url = "https://cdn.example.com:8443/path/to/playlist.m3u8?token=abc123&expires=1700000000"
    assert url_utils.sanitize_url(url) == "https://cdn.example.com:8443/path/to/playlist.m3u8"


def test_sanitize_url_no_query_unchanged() -> None:
    url = "https://example.com/video/master.m3u8"
    assert url_utils.sanitize_url(url) == url


def test_sanitize_url_local_path_unchanged() -> None:
    path = "/home/user/fixtures/master.m3u8"
    assert url_utils.sanitize_url(path) == path
