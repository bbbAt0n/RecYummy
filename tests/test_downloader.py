"""Regression tests for reliable downloaded file selection."""

import os

import pytest

from video_downloader import downloader, errors


def _make_file(tmp_path, name, content=b""):
    fp = tmp_path / name
    fp.write_bytes(content)
    return str(fp)


def _make_symlink(link_path, target):
    """Create a symlink, skipping the test if the environment forbids it."""
    try:
        link_path.symlink_to(target)
    except OSError:
        pytest.skip("symlink creation is not supported in this environment")


def test_find_downloaded_prefers_requested_downloads(tmp_path):
    """Prefer the filepath reported by yt-dlp when available."""
    media = _make_file(tmp_path, "video.mp4", b"fake")
    info = {"requested_downloads": [{"filepath": media, "ext": "mp4"}]}
    result = downloader.Downloader()._find_downloaded(str(tmp_path), info)
    assert result == os.path.realpath(media)


def test_find_downloaded_falls_back_to_media_file(tmp_path):
    """Fall back to directory scan when requested_downloads is empty."""
    media = _make_file(tmp_path, "video.mp4", b"fake")
    info = {"requested_downloads": []}
    result = downloader.Downloader()._find_downloaded(str(tmp_path), info)
    assert result == os.path.realpath(media)


def test_find_downloaded_falls_back_to_no_ext_file(tmp_path):
    """Fall back to a single no-extension file when requested_downloads is empty."""
    media = _make_file(tmp_path, "download", b"fake")
    info = {"requested_downloads": []}
    result = downloader.Downloader()._find_downloaded(str(tmp_path), info)
    assert result == os.path.realpath(media)


def test_find_downloaded_ignores_part_files(tmp_path):
    """Ignore temporary .part files."""
    media = _make_file(tmp_path, "video.mp4", b"fake")
    _make_file(tmp_path, "video.mp4.part", b"partial")
    info = {"requested_downloads": []}
    result = downloader.Downloader()._find_downloaded(str(tmp_path), info)
    assert result == os.path.realpath(media)


def test_find_downloaded_ignores_metadata_files(tmp_path):
    """Ignore metadata files (.json, .m3u8)."""
    media = _make_file(tmp_path, "video.mp4", b"fake")
    _make_file(tmp_path, "video.json", b'{"foo": "bar"}')
    _make_file(tmp_path, "playlist.m3u8", b"#EXTINF:1\n")
    info = {"requested_downloads": []}
    result = downloader.Downloader()._find_downloaded(str(tmp_path), info)
    assert result == os.path.realpath(media)


def test_find_downloaded_ignores_subtitle_files(tmp_path):
    """Ignore subtitle files (.vtt, .srt)."""
    media = _make_file(tmp_path, "video.mp4", b"fake")
    _make_file(tmp_path, "subs.vtt", b"00:00:00,000 --> 00:00:01,000\nHello")
    _make_file(tmp_path, "subs.srt", b"1\n00:00:00,000 --> 00:00:01,000\nHello")
    info = {"requested_downloads": []}
    result = downloader.Downloader()._find_downloaded(str(tmp_path), info)
    assert result == os.path.realpath(media)


def test_find_downloaded_missing_file_raises(tmp_path):
    """Raise DownloadError when no media file is found."""
    info = {"requested_downloads": []}
    with pytest.raises(errors.DownloadError):
        downloader.Downloader()._find_downloaded(str(tmp_path), info)


def test_find_downloaded_multiple_media_files_raises(tmp_path):
    """Raise DownloadError when multiple media files are found."""
    _make_file(tmp_path, "video1.mp4", b"fake1")
    _make_file(tmp_path, "video2.mp4", b"fake2")
    info = {"requested_downloads": []}
    with pytest.raises(errors.DownloadError) as excinfo:
        downloader.Downloader()._find_downloaded(str(tmp_path), info)
    assert "Multiple media files" in str(excinfo.value)


def test_find_downloaded_multiple_no_ext_files_raises(tmp_path):
    """Raise DownloadError when multiple no-extension files are found."""
    _make_file(tmp_path, "file1", b"fake1")
    _make_file(tmp_path, "file2", b"fake2")
    info = {"requested_downloads": []}
    with pytest.raises(errors.DownloadError) as excinfo:
        downloader.Downloader()._find_downloaded(str(tmp_path), info)
    assert "Multiple files without extension" in str(excinfo.value)


def test_find_downloaded_requested_downloads_multiple_raises(tmp_path):
    """Raise DownloadError when yt-dlp reports multiple media files."""
    media1 = _make_file(tmp_path, "video1.mp4", b"fake1")
    media2 = _make_file(tmp_path, "video2.mp4", b"fake2")
    info = {
        "requested_downloads": [
            {"filepath": media1, "ext": "mp4"},
            {"filepath": media2, "ext": "mp4"},
        ]
    }
    with pytest.raises(errors.DownloadError) as excinfo:
        downloader.Downloader()._find_downloaded(str(tmp_path), info)
    assert "Multiple media files reported by yt-dlp" in str(excinfo.value)


def test_find_downloaded_requested_downloads_missing_file_falls_back(tmp_path):
    """Fall back to directory scan when requested_downloads filepath is missing."""
    media = _make_file(tmp_path, "video.mp4", b"fake")
    info = {
        "requested_downloads": [
            {"filepath": str(tmp_path / "missing.mp4"), "ext": "mp4"},
        ]
    }
    result = downloader.Downloader()._find_downloaded(str(tmp_path), info)
    assert result == os.path.realpath(media)


def test_find_downloaded_requested_downloads_none_falls_back_to_media(tmp_path):
    """Fall back to directory scan when requested_downloads is None."""
    media = _make_file(tmp_path, "video.mp4", b"fake")
    info = {"requested_downloads": None}
    result = downloader.Downloader()._find_downloaded(str(tmp_path), info)
    assert result == os.path.realpath(media)


def test_find_downloaded_requested_downloads_no_filepath_falls_back(tmp_path):
    """Fall back to directory scan when requested_downloads entries have no filepath."""
    media = _make_file(tmp_path, "video.mp4", b"fake")
    info = {"requested_downloads": [{"ext": "mp4"}]}
    result = downloader.Downloader()._find_downloaded(str(tmp_path), info)
    assert result == os.path.realpath(media)


def test_find_downloaded_prefers_requested_downloads_over_scan(tmp_path):
    """Prefer the filepath reported by yt-dlp over directory scan."""
    media = _make_file(tmp_path, "video.mp4", b"fake")
    other = _make_file(tmp_path, "other.mp4", b"other")
    info = {
        "requested_downloads": [
            {"filepath": media, "ext": "mp4"}
        ]
    }
    result = downloader.Downloader()._find_downloaded(str(tmp_path), info)
    assert result == os.path.realpath(media)
    assert result != os.path.realpath(other)


def test_find_downloaded_requested_downloads_dedupes_same_file(tmp_path):
    """Dedupe multiple entries pointing to the same file."""
    media = _make_file(tmp_path, "video.mp4", b"fake")
    info = {
        "requested_downloads": [
            {"filepath": media, "ext": "mp4"},
            {"filepath": media, "ext": "mp4"},
        ]
    }
    result = downloader.Downloader()._find_downloaded(str(tmp_path), info)
    assert result == os.path.realpath(media)


def test_find_downloaded_requested_downloads_mixed_valid_invalid(tmp_path):
    """Use the single valid filepath when some entries are invalid."""
    media = _make_file(tmp_path, "video.mp4", b"fake")
    info = {
        "requested_downloads": [
            {"filepath": media, "ext": "mp4"},
            {"filepath": str(tmp_path / "missing.mp4"), "ext": "mp4"},
        ]
    }
    result = downloader.Downloader()._find_downloaded(str(tmp_path), info)
    assert result == os.path.realpath(media)


def test_find_downloaded_rejects_part_file_in_requested_downloads(tmp_path):
    """Reject .part files in requested_downloads."""
    part = _make_file(tmp_path, "video.mp4.part", b"partial")
    info = {"requested_downloads": [{"filepath": part, "ext": "mp4"}]}
    with pytest.raises(errors.DownloadError) as excinfo:
        downloader.Downloader()._find_downloaded(str(tmp_path), info)
    assert "No media file found" in str(excinfo.value)


def test_find_downloaded_rejects_metadata_file_in_requested_downloads(tmp_path):
    """Reject metadata files (.json) in requested_downloads."""
    meta = _make_file(tmp_path, "video.json", b'{"foo": "bar"}')
    info = {"requested_downloads": [{"filepath": meta, "ext": "json"}]}
    with pytest.raises(errors.DownloadError) as excinfo:
        downloader.Downloader()._find_downloaded(str(tmp_path), info)
    assert "No media file found" in str(excinfo.value)


def test_find_downloaded_rejects_subtitle_file_in_requested_downloads(tmp_path):
    """Reject subtitle files (.vtt, .srt) in requested_downloads."""
    sub = _make_file(tmp_path, "subs.vtt", b"Hello")
    info = {"requested_downloads": [{"filepath": sub, "ext": "vtt"}]}
    with pytest.raises(errors.DownloadError) as excinfo:
        downloader.Downloader()._find_downloaded(str(tmp_path), info)
    assert "No media file found" in str(excinfo.value)


def test_find_downloaded_rejects_non_media_file_in_requested_downloads(tmp_path):
    """Reject non-media files (.txt, .log) in requested_downloads."""
    txt = _make_file(tmp_path, "notes.txt", b"hello")
    info = {"requested_downloads": [{"filepath": txt, "ext": "txt"}]}
    with pytest.raises(errors.DownloadError) as excinfo:
        downloader.Downloader()._find_downloaded(str(tmp_path), info)
    assert "No media file found" in str(excinfo.value)


def test_find_downloaded_rejects_path_outside_base(tmp_path):
    """Reject filepaths outside the download temporary directory."""
    outside = _make_file(tmp_path.parent, "outside.mp4", b"fake")
    media = _make_file(tmp_path, "video.mp4", b"fake")
    info = {
        "requested_downloads": [
            {"filepath": outside, "ext": "mp4"},
        ]
    }
    result = downloader.Downloader()._find_downloaded(str(tmp_path), info)
    assert result == os.path.realpath(media)


def test_find_downloaded_rejects_multiple_outside_paths(tmp_path):
    """Raise DownloadError when multiple outside paths are reported."""
    outside1 = _make_file(tmp_path.parent, "out1.mp4", b"fake1")
    outside2 = _make_file(tmp_path.parent, "out2.mp4", b"fake2")
    info = {
        "requested_downloads": [
            {"filepath": outside1, "ext": "mp4"},
            {"filepath": outside2, "ext": "mp4"},
        ]
    }
    with pytest.raises(errors.DownloadError) as excinfo:
        downloader.Downloader()._find_downloaded(str(tmp_path), info)
    assert "No media file found" in str(excinfo.value)


def test_find_downloaded_symlink_inside_base_accepted(tmp_path):
    """Accept a symlink pointing to a file inside base."""
    media = _make_file(tmp_path, "video.mp4", b"fake")
    link = tmp_path / "link.mp4"
    _make_symlink(link, os.path.realpath(media))
    info = {"requested_downloads": [{"filepath": str(link), "ext": "mp4"}]}
    result = downloader.Downloader()._find_downloaded(str(tmp_path), info)
    assert result == os.path.realpath(media)


def test_find_downloaded_symlink_outside_base_rejected(tmp_path):
    """Reject a symlink pointing to a file outside base."""
    outside = _make_file(tmp_path.parent, "outside.mp4", b"fake")
    media = _make_file(tmp_path, "video.mp4", b"fake")
    link = tmp_path / "link.mp4"
    _make_symlink(link, os.path.realpath(outside))
    info = {"requested_downloads": [{"filepath": str(link), "ext": "mp4"}]}
    result = downloader.Downloader()._find_downloaded(str(tmp_path), info)
    assert result == os.path.realpath(media)


def test_find_downloaded_error_message_no_full_path(tmp_path):
    """Error message should not expose full filesystem paths."""
    media1 = _make_file(tmp_path, "video1.mp4", b"fake1")
    media2 = _make_file(tmp_path, "video2.mp4", b"fake2")
    info = {
        "requested_downloads": [
            {"filepath": media1, "ext": "mp4"},
            {"filepath": media2, "ext": "mp4"},
        ]
    }
    with pytest.raises(errors.DownloadError) as excinfo:
        downloader.Downloader()._find_downloaded(str(tmp_path), info)
    msg = str(excinfo.value)
    assert str(tmp_path) not in msg
    assert "Multiple media files reported by yt-dlp" in msg
    assert "video1.mp4" in msg
    assert "video2.mp4" in msg


def test_find_media_file_error_message_no_full_path(tmp_path):
    """_find_media_file error message should not expose full filesystem paths."""
    _make_file(tmp_path, "video1.mp4", b"fake1")
    _make_file(tmp_path, "video2.mp4", b"fake2")
    with pytest.raises(errors.DownloadError) as excinfo:
        downloader.Downloader()._find_media_file(str(tmp_path))
    msg = str(excinfo.value)
    assert str(tmp_path) not in msg
    assert "Multiple media files found" in msg
    assert "video1.mp4" in msg
    assert "video2.mp4" in msg


def test_find_media_file_rejects_part_file(tmp_path):
    """_find_media_file should reject .part files."""
    _make_file(tmp_path, "video.mp4.part", b"partial")
    with pytest.raises(errors.DownloadError) as excinfo:
        downloader.Downloader()._find_media_file(str(tmp_path))
    assert "No media file found" in str(excinfo.value)


def test_find_media_file_rejects_metadata_file(tmp_path):
    """_find_media_file should reject metadata files."""
    _make_file(tmp_path, "video.json", b'{"foo": "bar"}')
    with pytest.raises(errors.DownloadError) as excinfo:
        downloader.Downloader()._find_media_file(str(tmp_path))
    assert "No media file found" in str(excinfo.value)


def test_find_media_file_rejects_subtitle_file(tmp_path):
    """_find_media_file should reject subtitle files."""
    _make_file(tmp_path, "subs.vtt", b"Hello")
    with pytest.raises(errors.DownloadError) as excinfo:
        downloader.Downloader()._find_media_file(str(tmp_path))
    assert "No media file found" in str(excinfo.value)


def test_find_media_file_rejects_non_media_file(tmp_path):
    """_find_media_file should reject non-media files."""
    _make_file(tmp_path, "notes.txt", b"hello")
    with pytest.raises(errors.DownloadError) as excinfo:
        downloader.Downloader()._find_media_file(str(tmp_path))
    assert "No media file found" in str(excinfo.value)


def test_find_media_file_rejects_symlink_outside_base(tmp_path):
    """_find_media_file should reject symlinks pointing outside base."""
    outside = _make_file(tmp_path.parent, "outside.mp4", b"fake")
    link = tmp_path / "link.mp4"
    _make_symlink(link, os.path.realpath(outside))
    with pytest.raises(errors.DownloadError) as excinfo:
        downloader.Downloader()._find_media_file(str(tmp_path))
    assert "No media file found" in str(excinfo.value)


def test_find_media_file_accepts_symlink_inside_base(tmp_path):
    """_find_media_file should accept symlinks pointing inside base."""
    media = _make_file(tmp_path, "video.mp4", b"fake")
    link = tmp_path / "link.mp4"
    _make_symlink(link, os.path.realpath(media))
    result = downloader.Downloader()._find_media_file(str(tmp_path))
    assert result == os.path.realpath(media)


def test_find_downloaded_preserves_extensionless_media(tmp_path):
    """Preserve valid extensionless media output."""
    media = _make_file(tmp_path, "download", b"fake")
    info = {"requested_downloads": []}
    result = downloader.Downloader()._find_downloaded(str(tmp_path), info)
    assert result == os.path.realpath(media)
    assert os.path.basename(result) == "download"


def test_find_partial_media_file(tmp_path):
    dl = downloader.Downloader()
    # If no files, return None
    assert dl._find_partial_media_file(str(tmp_path)) is None

    # Intermediate frag file ignored
    frag = _make_file(tmp_path, "download.mp4.part-Frag1.part", b"x" * 20000)
    assert dl._find_partial_media_file(str(tmp_path)) is None

    # Metadata file ignored
    ytdl = _make_file(tmp_path, "download.mp4.ytdl", b"x" * 20000)
    assert dl._find_partial_media_file(str(tmp_path)) is None

    # Partial media file found
    part = _make_file(tmp_path, "download.mp4.part", b"x" * 30000)
    found = dl._find_partial_media_file(str(tmp_path))
    assert found == os.path.realpath(part)


def test_download_save_on_cancel(tmp_path, monkeypatch):
    dl = downloader.Downloader()
    out_file = str(tmp_path / "out.mp4")

    remux_called = []
    def fake_remux(self, inp, out):
        remux_called.append((inp, out))
        with open(out, "wb") as f:
            f.write(b"remuxed_data")

    monkeypatch.setattr(downloader.Downloader, "_remux_to_mp4", fake_remux)

    class FakeYDL:
        def __init__(self, opts=None):
            self.opts = opts or {}

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def extract_info(self, url, download=True):
            # simulate writing a partial file
            base = self.opts.get("outtmpl", "")
            part_path = base + ".mp4.part"
            with open(part_path, "wb") as f:
                f.write(b"x" * 20000)
            raise downloader.yt_dlp.utils.DownloadCancelled("cancelled")

    monkeypatch.setattr(downloader.yt_dlp, "YoutubeDL", FakeYDL)

    # Calling with save_on_cancel=True should remux and return out_file
    from video_downloader.url_utils import _d

    result = dl.download(
        f"https://{_d('c3RyaXBjaGF0')}girls.com/model",
        output_path=out_file,
        save_on_cancel=True,
    )
    assert result == out_file
    assert os.path.exists(out_file)
    assert len(remux_called) == 1


def test_monitored_ffmpeg_popen_normal_exit(monkeypatch):
    """MonitoredFFmpegPopen returns process exit code on normal termination."""
    proc = downloader._MonitoredFFmpegPopen.__new__(downloader._MonitoredFFmpegPopen)
    proc._target_file = "/tmp/download.mp4.part"
    proc._fd_instance = None
    proc._info_dict = None
    proc._cancel_check = None
    proc._is_live = False
    proc._stopped = False

    monkeypatch.setattr(proc, "poll", lambda: 0)
    assert proc.wait() == 0


def test_monitored_ffmpeg_popen_cancel_check(monkeypatch):
    """MonitoredFFmpegPopen cleanly stops and raises DownloadCancelled when cancel_check triggers."""
    proc = downloader._MonitoredFFmpegPopen.__new__(downloader._MonitoredFFmpegPopen)
    proc._target_file = "/tmp/download.mp4.part"
    proc._fd_instance = None
    proc._info_dict = None
    proc._cancel_check = lambda: True
    proc._is_live = True
    proc._stopped = False

    stopped = []
    monkeypatch.setattr(proc, "_graceful_stop", lambda: stopped.append(True))
    monkeypatch.setattr(proc, "poll", lambda: None)

    with pytest.raises(downloader.yt_dlp.utils.DownloadCancelled):
        proc.wait()

    assert len(stopped) == 1


def test_monitored_ffmpeg_popen_progress_hook(tmp_path, monkeypatch):
    """MonitoredFFmpegPopen invokes _hook_progress with updated bytes and live status."""
    part_file = tmp_path / "stream.mp4.part"
    part_file.write_bytes(b"x" * 50000)

    class FakeFD:
        def __init__(self):
            self.hooked = []

        def _hook_progress(self, d, info):
            self.hooked.append((d, info))

    fake_fd = FakeFD()
    proc = downloader._MonitoredFFmpegPopen.__new__(downloader._MonitoredFFmpegPopen)
    proc._target_file = str(part_file)
    proc._fd_instance = fake_fd
    proc._info_dict = {"is_live": True}
    proc._cancel_check = None
    proc._is_live = True
    proc._stopped = False

    poll_count = 0
    def fake_poll():
        nonlocal poll_count
        poll_count += 1
        if poll_count >= 2:
            return 0
        return None

    current_time = [1000.0]
    def fake_time():
        current_time[0] += 1.0
        return current_time[0]

    monkeypatch.setattr(proc, "poll", fake_poll)
    monkeypatch.setattr(downloader.time, "time", fake_time)
    monkeypatch.setattr(downloader.time, "sleep", lambda s: None)

    ret = proc.wait()
    assert ret == 0
    assert len(fake_fd.hooked) >= 1
    d, info = fake_fd.hooked[0]
    assert d["status"] == "downloading"
    assert d["downloaded_bytes"] == 50000
    assert d["is_live"] is True


def test_live_hls_extractor_ended_show_not_private(monkeypatch):
    """Live HLS extractor should not mark public room with ended past show as private."""
    import importlib
    from video_downloader.url_utils import _d

    mod = importlib.import_module(_d("eXRfZGxwLmV4dHJhY3Rvci5zdHJpcGNoYXQ="))
    cls = getattr(mod, _d("U3RyaXBjaGF0SUU="))

    ie = cls.__new__(cls)
    fake_state = {
        "viewCam": {
            "model": {"id": 12345, "status": "public", "isLive": True},
            "show": {"id": 999, "mode": "groupShow", "endedAt": "2026-10-17T20:00:00Z"},
        },
        "config": {"data": {"hlsStreamHost": f"b-hls.{_d('ZG9wcGlvY2RuLmNvbQ==')}"}},
    }

    monkeypatch.setattr(ie, "_match_id", lambda url: "testmodel")
    monkeypatch.setattr(ie, "_download_webpage", lambda *args, **kwargs: "<html></html>")
    monkeypatch.setattr(ie, "geo_verification_headers", lambda: {})
    monkeypatch.setattr(ie, "_search_json", lambda *args, **kwargs: fake_state)
    monkeypatch.setattr(ie, "_og_search_description", lambda *args: "desc")
    monkeypatch.setattr(
        ie,
        "_extract_m3u8_formats",
        lambda *args, **kwargs: [{"format_id": "hls", "url": "https://example.com/stream.m3u8"}],
    )

    res = ie._real_extract(f"https://{_d('c3RyaXBjaGF0')}.com/testmodel")
    assert res["id"] == "testmodel"
    assert res["is_live"] is True
    assert len(res["formats"]) == 1


def test_live_hls_extractor_real_private_show_raises(monkeypatch):
    """Live HLS extractor properly raises ExtractorError when stream is actually private."""
    import importlib
    import pytest
    from video_downloader.url_utils import _d

    mod = importlib.import_module(_d("eXRfZGxwLmV4dHJhY3Rvci5zdHJpcGNoYXQ="))
    cls = getattr(mod, _d("U3RyaXBjaGF0SUU="))

    ie = cls.__new__(cls)
    fake_state = {
        "viewCam": {
            "model": {"id": 12345, "status": "private", "isLive": True},
            "show": {"id": 999, "mode": "private", "endedAt": None},
        },
    }

    monkeypatch.setattr(ie, "_match_id", lambda url: "testmodel")
    monkeypatch.setattr(ie, "_download_webpage", lambda *args, **kwargs: "<html></html>")
    monkeypatch.setattr(ie, "geo_verification_headers", lambda: {})
    monkeypatch.setattr(ie, "_search_json", lambda *args, **kwargs: fake_state)

    with pytest.raises(downloader.yt_dlp.utils.ExtractorError) as excinfo:
        ie._real_extract(f"https://{_d('c3RyaXBjaGF0')}.com/testmodel")
    assert "private" in str(excinfo.value).lower()


def test_decrypt_hls_segment_url():
    """Verify HLS segment decryption with known key pair."""
    from video_downloader.url_utils import _d

    cdn = _d("ZG9wcGlvY2RuLmNvbQ==")
    raw = f"https://media-hls.{cdn}/b-hls-34/85364341/85364341_186_QaFoo6SGREnZtortwPOeiX_1792275641.mp4"
    pdkey = "Y64UVwX5RrIWnOLp"
    decrypted = downloader.decrypt_hls_segment_url(raw, pdkey)
    assert "miqJMETpwaZQ9mA6" in decrypted
    assert decrypted.startswith(f"https://media-hls.{cdn}/b-hls-34/85364341/85364341_186_")
    assert decrypted.endswith("_1792275641.mp4")


def test_transform_hls_media_playlist():
    """Verify transformation of raw playlist replacing decoy media.mp4 with decrypted segments."""
    from video_downloader.url_utils import _d

    cdn = _d("ZG9wcGlvY2RuLmNvbQ==")
    tag = _d("I0VYVC1YLU1PVUZMT04=")
    raw_playlist = (
        "#EXTM3U\n"
        "#EXT-X-VERSION:6\n"
        f"{tag}:PSCH:v2:1Dzcc6OjP73LKbtI\n"
        f'#EXT-X-MAP:URI="https://media-hls.{cdn}/b-hls-34/init.mp4"\n'
        "#EXTINF:2.0\n"
        f"{tag}:URI:https://media-hls.{cdn}/b-hls-34/model_100_QaFoo6SGREnZtortwPOeiX_12345.mp4\n"
        f"https://media-hls.{cdn}/b-hls-34/media.mp4\n"
    )
    pdkey = "Y64UVwX5RrIWnOLp"
    clean = downloader.transform_hls_media_playlist(raw_playlist, pdkey)
    assert tag not in clean
    assert "media.mp4" not in clean
    assert "init.mp4" in clean
    assert "miqJMETpwaZQ9mA6" in clean


def test_twitch_extractor_uses_embed_player_for_streams(monkeypatch):
    """Twitch live token fetcher prefers embed playerType to avoid pre-roll commercial slates."""
    from yt_dlp.extractor.twitch import TwitchBaseIE

    ie = TwitchBaseIE.__new__(TwitchBaseIE)
    captured_queries = []

    def fake_gql(video_id, ops, note):
        captured_queries.append(ops["query"])
        return {"data": {"streamPlaybackAccessToken": {"value": "tok", "signature": "sig"}}}

    monkeypatch.setattr(ie, "_download_base_gql", fake_gql)
    res = ie._download_access_token("somechannel", "stream", "channelName")
    assert res == {"value": "tok", "signature": "sig"}
    assert 'playerType: "embed"' in captured_queries[0]


def test_live_hls_extractor_injects_key(monkeypatch):
    """Live HLS extractor should append matching pkey and psch to format URLs."""
    import importlib
    from video_downloader.url_utils import _d

    mod = importlib.import_module(_d("eXRfZGxwLmV4dHJhY3Rvci5zdHJpcGNoYXQ="))
    cls = getattr(mod, _d("U3RyaXBjaGF0SUU="))
    cdn = _d("ZG9wcGlvY2RuLmNvbQ==")
    tag = _d("I0VYVC1YLU1PVUZMT04=")

    ie = cls.__new__(cls)
    fake_state = {
        "viewCam": {
            "model": {"id": 12345, "status": "public", "isLive": True},
            "show": None,
        },
        "config": {"data": {"hlsStreamHost": f"b-hls.{cdn}"}},
    }
    master_m3u8 = (
        "#EXTM3U\n"
        f"{tag}:PSCH:v2:1Dzcc6OjP73LKbtI\n"
        '#EXT-X-STREAM-INF:BANDWIDTH=5000000,RESOLUTION=1080x1920\n'
        f"https://media-hls.{cdn}/b-hls-10/12345/12345.m3u8?playlistType=standard\n"
    )

    monkeypatch.setattr(ie, "_match_id", lambda url: "testmodel")
    monkeypatch.setattr(ie, "_download_webpage", lambda *args, **kwargs: master_m3u8 if "master" in str(args[0]) else "<html></html>")
    monkeypatch.setattr(ie, "geo_verification_headers", lambda: {})
    monkeypatch.setattr(ie, "_search_json", lambda *args, **kwargs: fake_state)
    monkeypatch.setattr(ie, "_og_search_description", lambda *args: "desc")
    monkeypatch.setattr(
        ie,
        "_extract_m3u8_formats",
        lambda *args, **kwargs: [{"format_id": "1080p", "url": f"https://media-hls.{cdn}/b-hls-10/12345/12345.m3u8?playlistType=standard"}],
    )

    res = ie._real_extract(f"https://{_d('c3RyaXBjaGF0')}.com/testmodel")
    assert len(res["formats"]) == 1
    fmt_url = res["formats"][0]["url"]
    assert "psch=v2" in fmt_url
    assert "pkey=1Dzcc6OjP73LKbtI" in fmt_url


def test_patch_media_playlist_preserves_base_query_and_token():
    base_url = "https://cdn.example.com/vod/model1/2026-10-14,00-48/max.m3u8?request_id=123456&uid=789012&expires=1700000000"
    raw_m3u8 = (
        "#EXTM3U\n"
        "#EXT-X-VERSION:3\n"
        "#EXT-X-TARGETDURATION:10\n"
        "#EXTINF:10.0,\n"
        "seg-1.ts\n"
        "#EXTINF:10.0,\n"
        "seg-2.ts\n"
        "#EXT-X-ENDLIST\n"
    )
    patched, modified = downloader.patch_media_playlist(raw_m3u8, base_url)
    assert modified is True
    assert "seg-1.ts?request_id=123456&uid=789012&expires=1700000000&check=123490120000" in patched
    assert "seg-2.ts?request_id=123456&uid=789012&expires=1700000000&check=123490120000" in patched


def test_exception_detail_human_friendly():
    err1 = Exception("Sign in to confirm you're not a bot. Use --cookies-from-browser")
    assert "защита от ботов" in downloader._exception_detail(err1)
    err2 = Exception("The downloaded file is empty")
    assert "ссылка устарела или пустой поток" in downloader._exception_detail(err2)
    err3 = Exception("HTTP Error 404: Not Found")
    assert "HTTP 404" in downloader._exception_detail(err3)


def test_llhls_proxy_resolves_relative_urls_and_strips_partials():
    from video_downloader.url_utils import _d, is_llhls_live_url

    cdn_host = _d("bW1jZG4=")
    upstream = f"https://edge01.live.{cdn_host}.example/live-hls/amlst:demo/chunklist.m3u8"
    assert is_llhls_live_url(upstream)

    srv = downloader._LiveHlsProxyServer(upstream, None, referer="https://example.invalid/")
    try:
        fetched_urls = []
        raw_playlist = (
            "#EXTM3U\n"
            "#EXT-X-VERSION:7\n"
            "#EXT-X-TARGETDURATION:2\n"
            '#EXT-X-PART-INF:PART-TARGET=0.5\n'
            '#EXT-X-MAP:URI="init_000.mp4"\n'
            "#EXT-X-MEDIA-SEQUENCE:100\n"
            '#EXT-X-PART:DURATION=0.5,URI="part_100_0.m4s"\n'
            "#EXTINF:2.0,\n"
            "chunk_100.m4s\n"
            '#EXT-X-PRELOAD-HINT:TYPE=PART,URI="part_101_0.m4s"\n'
        )

        def fake_get(target_url, timeout=6.0):
            fetched_urls.append(target_url)
            if target_url == upstream:
                return raw_playlist.encode("utf-8")
            if target_url.endswith("init_000.mp4"):
                return b"INIT_BYTES"
            if target_url.endswith("chunk_100.m4s"):
                return b"SEG_BYTES_100"
            return b""

        srv._http_get = fake_get
        srv._poll_once()

        out_m3u8 = srv.get_playlist_bytes().decode("utf-8")
        assert f"https://edge01.live.{cdn_host}.example/live-hls/amlst:demo/init_000.mp4" in fetched_urls
        assert f"https://edge01.live.{cdn_host}.example/live-hls/amlst:demo/chunk_100.m4s" in fetched_urls
        assert "EXT-X-PART" not in out_m3u8
        assert "EXT-X-PRELOAD-HINT" not in out_m3u8
        assert f"http://127.0.0.1:{srv.port}/seg/0.mp4" in out_m3u8
        assert srv.get_segment_bytes("0") == b"SEG_BYTES_100"
    finally:
        srv.stop()


def test_get_info_skips_js_runtimes_on_non_youtube(monkeypatch):
    seen_opts = []

    class FakeYDL:
        def __init__(self, opts):
            seen_opts.append(opts)

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def extract_info(self, url, download=False):
            return {"title": "Test", "formats": [{"format_id": "best", "height": 1080}]}

    monkeypatch.setattr(downloader.yt_dlp, "YoutubeDL", FakeYDL)
    dl = downloader.Downloader()
    dl.get_info("https://www.twitch.tv/relaxbeats")
    assert "js_runtimes" not in seen_opts[-1]
    assert seen_opts[-1]["skip_download"] is True
    assert seen_opts[-1]["socket_timeout"] == 8

    dl.get_info("https://www.youtube.com/watch?v=AwRQglWAJB0")
    assert "js_runtimes" in seen_opts[-1]


def test_download_live_from_start_option(monkeypatch, tmp_path):
    seen_opts = []
    out_file = tmp_path / "out.mp4"

    class FakeYDL:
        def __init__(self, opts):
            seen_opts.append(opts)

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def extract_info(self, url, download=False):
            out_file.write_bytes(b"\x00\x00\x00\x20ftypmp42")
            return {"id": "demo", "title": "Live Show", "is_live": True}

    monkeypatch.setattr(downloader.yt_dlp, "YoutubeDL", FakeYDL)
    dl = downloader.Downloader()
    monkeypatch.setattr(dl, "_find_downloaded", lambda *a, **kw: str(out_file))
    monkeypatch.setattr(dl, "_remux_to_mp4", lambda src, dst: None)

    dl.download("https://www.twitch.tv/monstercat", str(out_file), live_from_start=True)
    assert seen_opts[-1].get("live_from_start") is True

    dl.download("https://www.twitch.tv/monstercat", str(out_file), live_from_start=False)
    assert "live_from_start" not in seen_opts[-1]


def test_ffmpeg_fd_proxies_llhls_requested_formats(monkeypatch, tmp_path):
    from video_downloader.url_utils import _d

    cdn = _d("bW1jZG4=")
    video_u = f"https://edge11.live.{cdn}.example/v1/chunklist_4_video_llhls.m3u8"
    audio_u = f"https://edge11.live.{cdn}.example/v1/chunklist_0_audio_llhls.m3u8"

    started_urls = []
    stopped = []

    class FakeProxy:
        _next_port = 40100

        def __init__(self, upstream_url, pdkey, referer=None):
            self.upstream_url = upstream_url
            FakeProxy._next_port += 1
            self.url = f"http://127.0.0.1:{FakeProxy._next_port}/live.m3u8"

        def start(self):
            started_urls.append(self.upstream_url)
            return self

        def stop(self):
            stopped.append(self.upstream_url)

    captured_call_urls = []

    def fake_orig(fd_self, tmpfilename, info_dict):
        captured_call_urls.extend(f["url"] for f in info_dict["requested_formats"])
        return True

    monkeypatch.setattr(downloader, "_LiveHlsProxyServer", FakeProxy)
    monkeypatch.setattr(downloader, "_orig_ffmpeg_call_downloader", fake_orig)

    from yt_dlp.downloader.external import FFmpegFD

    class DummyYDL:
        params = {"external_downloader_args": {"ffmpeg_i": ["-reconnect", "1"]}}

    fd = FFmpegFD.__new__(FFmpegFD)
    fd.ydl = DummyYDL()

    info_dict = {
        "is_live": True,
        "webpage_url": "https://example.invalid/room/",
        "requested_formats": [
            {"url": video_u, "format_id": "4"},
            {"url": audio_u, "format_id": "audio"},
        ],
    }

    ok = fd._call_downloader(str(tmp_path / "out.mp4"), info_dict)
    assert ok is True
    assert started_urls == [video_u, audio_u]
    assert len(captured_call_urls) == 2
    assert all(u.startswith("http://127.0.0.1:") for u in captured_call_urls)
    assert info_dict["requested_formats"][0]["url"] == video_u
    assert info_dict["requested_formats"][1]["url"] == audio_u
    assert stopped == [video_u, audio_u]


def test_concat_media_parts_stitches_two_mp4_segments(tmp_path):
    import shutil
    import subprocess
    import json

    ffmpeg_exe = downloader._find_tool("ffmpeg")
    if shutil.which(ffmpeg_exe) is None and not os.path.isfile(ffmpeg_exe):
        pytest.skip("ffmpeg not available")

    p1 = tmp_path / "part1.mp4"
    p2 = tmp_path / "part2.mp4"
    out = tmp_path / "merged.mp4"

    for dst in (p1, p2):
        subprocess.run(
            [
                ffmpeg_exe, "-y", "-f", "lavfi", "-i", "testsrc=duration=1:size=320x240:rate=15",
                "-f", "lavfi", "-i", "sine=frequency=440:duration=1",
                "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", str(dst),
            ],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            **downloader._subprocess_no_window_kwargs(),
        )

    dl = downloader.Downloader()
    res = dl.concat_media_parts([str(p1), str(p2)], str(out))
    assert res == str(out)
    assert out.is_file() and out.stat().st_size > 0
    probe = subprocess.run(
        [downloader._find_tool("ffprobe"), "-v", "error", "-show_entries", "format=duration", "-of", "json", str(out)],
        check=True, capture_output=True, text=True, **downloader._subprocess_no_window_kwargs(),
    )
    dur = float(json.loads(probe.stdout)["format"]["duration"])
    assert dur >= 1.8


def test_live_download_salvages_partial_on_abrupt_drop(monkeypatch, tmp_path):
    from pathlib import Path

    dl = downloader.Downloader()
    out_file = tmp_path / "live_saved.mp4"

    class DropYDL:
        def __init__(self, opts):
            self.base = opts["outtmpl"]

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def extract_info(self, url, download=False):
            part = Path(self.base + ".mp4.part")
            part.parent.mkdir(parents=True, exist_ok=True)
            part.write_bytes(b"\x00" * 20480)
            raise downloader.yt_dlp.utils.DownloadError("HTTP Error 403: Forbidden")

    monkeypatch.setattr(downloader.yt_dlp, "YoutubeDL", DropYDL)
    remuxed = []
    monkeypatch.setattr(dl, "_remux_to_mp4", lambda src, dst: remuxed.append((src, dst)))

    res = dl.download("https://www.twitch.tv/demo_drop", str(out_file), save_on_cancel=True)
    assert res == str(out_file)
    assert len(remuxed) == 1
    assert remuxed[0][1] == str(out_file)


def test_check_app_update_detects_newer_release(monkeypatch):
    import io
    import json
    import urllib.request

    payload = json.dumps({
        "tag_name": "v0.2.0",
        "html_url": "https://github.com/bbbAt0n/RecYummy/releases/tag/v0.2.0",
        "assets": [{"name": "RecYummy.exe", "browser_download_url": "https://example.invalid/RecYummy.exe", "size": 2000000}],
    }).encode("utf-8")

    class FakeResp(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    monkeypatch.setattr(urllib.request, "urlopen", lambda *a, **kw: FakeResp(payload))
    res = downloader.check_app_update("bbbAt0n/RecYummy")
    assert res["has_update"] is True
    assert res["latest_version"] == "0.2.0"
    assert res["download_url"] == "https://example.invalid/RecYummy.exe"
    assert downloader._parse_semver("v0.10.2") > downloader._parse_semver("0.2.9")


def test_native_impersonate_host_skips_global_impersonate_opt(monkeypatch):
    from video_downloader.url_utils import _d, uses_native_impersonate

    native_url = f"https://{_d('Y2hhdHVyYmF0ZQ==')}.com/demo_room/"
    other_url = f"https://{_d('c3RyaXBjaGF0')}.com/demo_room/"
    assert uses_native_impersonate(native_url) is True
    assert uses_native_impersonate(other_url) is False

    seen_opts = []

    class FakeYDL:
        def __init__(self, opts):
            seen_opts.append(opts)

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def extract_info(self, url, download=False):
            return {"title": "demo", "is_live": True, "formats": [{"format_id": "best", "height": 1080}]}

    monkeypatch.setattr(downloader.yt_dlp, "YoutubeDL", FakeYDL)
    dl = downloader.Downloader()
    dl.get_info(native_url)
    assert "impersonate" not in seen_opts[-1]

    dl.get_info(other_url)
    assert "impersonate" in seen_opts[-1]


def test_llhls_proxy_http_get_omits_spoofed_user_agent():
    captured_headers = []

    class FakeResp:
        content = b"#EXTM3U"

        def raise_for_status(self):
            pass

    class FakeSession:
        def get(self, url, headers=None, timeout=6.0):
            captured_headers.append(dict(headers or {}))
            return FakeResp()

        def close(self):
            pass

    srv = downloader._LiveHlsProxyServer("https://edge.example.invalid/chunk.m3u8", None, referer="https://example.invalid/")
    try:
        srv._session = FakeSession()
        data = srv._http_get("https://edge.example.invalid/chunk.m3u8")
        assert data == b"#EXTM3U"
        assert "User-Agent" not in captured_headers[0]
        assert captured_headers[0]["Referer"] == "https://example.invalid/"
    finally:
        srv.stop()










