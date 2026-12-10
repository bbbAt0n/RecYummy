"""Tests for Step 1 enhancements: headers, format extraction, progress, cancellation."""

import pytest
import yt_dlp

from video_downloader import downloader, errors, hls
from video_downloader.url_utils import _d


def test_default_headers_generic_url():
    headers = downloader.default_headers_for_url("https://example.com/stream.m3u8")
    assert "User-Agent" in headers
    assert "Mozilla" in headers["User-Agent"]
    assert "Referer" not in headers


def test_default_headers_protected_origin():
    dom = _d("cmVjdS5tZQ==")
    headers = downloader.default_headers_for_url(f"https://{dom}/video/123.m3u8")
    assert headers["Referer"] == f"https://{dom}/"
    assert headers["Origin"] == f"https://{dom}"


def test_default_headers_protected_cdn_domain():
    dom = _d("cmVjdS5tZQ==")
    cdn = _d("bWVkaWFmcm9udC5uZXQ=")
    headers = downloader.default_headers_for_url(f"https://f62.{cdn}/vod/index.m3u8")
    assert headers["Referer"] == f"https://{dom}/"
    assert headers["Origin"] == f"https://{dom}"


def test_default_headers_custom_override():
    dom = _d("cmVjdS5tZQ==")
    custom = {"Referer": "https://custom.site/", "X-Custom": "val123"}
    headers = downloader.default_headers_for_url(f"https://{dom}/video.m3u8", custom_headers=custom)
    assert headers["Referer"] == "https://custom.site/"
    assert headers["X-Custom"] == "val123"


def test_get_formats_success(monkeypatch):
    class _FakeYDL:
        def __init__(self, opts):
            self.opts = opts

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def extract_info(self, url, download=False):
            return {
                "formats": [
                    {
                        "format_id": "360p",
                        "width": 640,
                        "height": 360,
                        "resolution": "640x360",
                        "tbr": 800,
                        "ext": "mp4",
                    },
                    {
                        "format_id": "720p",
                        "width": 1280,
                        "height": 720,
                        "resolution": "1280x720",
                        "tbr": 2500,
                        "ext": "mp4",
                    },
                ]
            }

    monkeypatch.setattr(yt_dlp, "YoutubeDL", _FakeYDL)
    dl = downloader.Downloader()
    formats = dl.get_formats("https://example.com/master.m3u8")
    assert len(formats) == 2
    assert formats[0]["format_id"] == "360p"
    assert formats[0]["height"] == 360
    assert formats[0]["label"] == "360p"
    assert formats[1]["format_id"] == "720p"
    assert formats[1]["height"] == 720
    assert formats[1]["bandwidth"] == 2500000


def test_get_formats_error_raises_download_error(monkeypatch):
    class _FakeYDL:
        def __init__(self, opts):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def extract_info(self, url, download=False):
            raise yt_dlp.utils.YoutubeDLError("Network unreachable")

    monkeypatch.setattr(yt_dlp, "YoutubeDL", _FakeYDL)
    dl = downloader.Downloader()
    with pytest.raises(errors.DownloadError) as excinfo:
        dl.get_formats("https://example.com/master.m3u8")
    assert "Failed to fetch formats" in str(excinfo.value)


def test_download_cancellation(monkeypatch):
    class _FakeYDL:
        def __init__(self, opts):
            self.opts = opts

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def extract_info(self, url, download=True):
            for hook in self.opts.get("progress_hooks", []):
                hook({"status": "downloading", "downloaded_bytes": 100, "total_bytes": 1000})
            return {}

    monkeypatch.setattr(yt_dlp, "YoutubeDL", _FakeYDL)
    dl = downloader.Downloader()
    with pytest.raises(errors.DownloadCancelledError):
        dl.download(
            "https://example.com/master.m3u8",
            "/tmp/fake.mp4",
            cancel_check=lambda: True,
        )


def test_download_progress_callback(monkeypatch):
    captured_events = []

    class _FakeYDL:
        def __init__(self, opts):
            self.opts = opts

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def extract_info(self, url, download=True):
            for hook in self.opts.get("progress_hooks", []):
                hook({"status": "downloading", "downloaded_bytes": 500, "total_bytes": 1000, "speed": 1024, "eta": 5})
            return {"requested_downloads": [{"filepath": "/tmp/dummy.mp4"}]}

    monkeypatch.setattr(yt_dlp, "YoutubeDL", _FakeYDL)
    dl = downloader.Downloader()
    monkeypatch.setattr(dl, "_find_downloaded", lambda base, info: "/tmp/dummy.mp4")
    monkeypatch.setattr(dl, "_remux_to_mp4", lambda inp, out: None)

    dl.download(
        "https://example.com/master.m3u8",
        "/tmp/dummy.mp4",
        progress_callback=lambda p: captured_events.append(p),
    )

    assert len(captured_events) == 1
    ev = captured_events[0]
    assert ev["status"] == "downloading"
    assert ev["downloaded_bytes"] == 500
    assert ev["total_bytes"] == 1000
    assert ev["percent"] == 50.0
    assert ev["speed"] == 1024
    assert ev["eta"] == 5


def test_compute_cdn_check():
    qs = {
        "request_id": ["a4c15cfe49053379-AMS"],
        "uid": ["KPuaMpqoQndPuayKP"],
        "expires": ["1792283244"],
    }
    check = downloader.compute_cdn_check(qs)
    # request_id[:4] = 'a4c1', uid[2:6] = 'uaMp', expires[-4:] = '3244'
    assert check == "a4c1uaMp3244"


def test_compute_cdn_check_missing_fields():
    assert downloader.compute_cdn_check({}) is None
    assert downloader.compute_cdn_check({"uid": ["KPua"]}) is None


def test_patch_media_playlist():
    raw_m3u8 = """#EXTM3U
#EXT-X-VERSION:3
#EXTINF:2.0,
seg-1.ts?uid=KPuaMpqoQndPuayKP&request_id=a4c15cfe49053379-AMS&expires=1792283244
#EXTINF:2.0,
seg-2.ts?uid=KPuaMpqoQndPuayKP&request_id=a4c15cfe49053379-AMS&expires=1792283244&check=existing
#EXT-X-ENDLIST"""
    base_url = "https://cdn.example.com/vod/item/media.m3u8"
    patched, modified = downloader.patch_media_playlist(raw_m3u8, base_url)
    assert modified is True
    lines = [l for l in patched.splitlines() if not l.startswith("#")]
    assert len(lines) == 2
    assert lines[0].startswith("https://cdn.example.com/vod/item/seg-1.ts?")
    assert "&check=a4c1uaMp3244" in lines[0]
    # second segment already had check, should keep existing
    assert "check=existing" in lines[1]
    assert "a4c1uaMp3244" not in lines[1]


def test_select_quality_max_and_min():
    variants = [
        {"height": 240, "RESOLUTION": "136x240", "url": "https://cdn.net/240p.m3u8"},
        {"height": 720, "RESOLUTION": "408x720", "url": "https://cdn.net/720p.m3u8"},
        {"height": 960, "RESOLUTION": "540x960", "url": "https://cdn.net/max.m3u8"},
    ]
    assert hls.select_quality(variants, "max")["height"] == 960
    assert hls.select_quality(variants, "best")["height"] == 960
    assert hls.select_quality(variants, "min")["height"] == 240
    assert hls.select_quality(variants, "worst")["height"] == 240
    assert hls.select_quality(variants, "720p")["height"] == 720


def test_suggest_filename():
    from video_downloader.url_utils import suggest_filename

    # Signed VOD path
    u = "https://cdn.example.com/vod/creator_one/2026-10-17,19-21/index.m3u8?expires=123"
    assert suggest_filename(u, "max") == "creator_one_2026-10-17_19-21_max.mp4"
    assert suggest_filename(u, "720p") == "creator_one_2026-10-17_19-21_720p.mp4"
    assert suggest_filename(u) == "creator_one_2026-10-17_19-21.mp4"

    # Generic URLs
    u_gen = "https://example.com/master.m3u8"
    assert suggest_filename(u_gen, "720p") == "720p.mp4"
    assert suggest_filename(u_gen) == "video.mp4"


def test_normalize_url():
    from video_downloader.url_utils import normalize_url

    base = _d("c3RyaXBjaGF0")
    target = f"https://{base}.com"
    assert normalize_url(f"https://{base}girls.com/sweet_model") == f"{target}/sweet_model"
    assert normalize_url(f"http://www.{base}girls.com/model?lang=ru") == f"{target}/model?lang=ru"
    assert normalize_url(f"https://{base}.xxx/model") == f"{target}/model"
    assert normalize_url(f"https://{base}.io/model") == f"{target}/model"
    assert normalize_url(f"{base}girls.com/model") == f"{target}/model"
    assert normalize_url("https://youtube.com/watch?v=123") == "https://youtube.com/watch?v=123"
    assert normalize_url("") == ""


def test_suggest_filename_live_rooms():
    from video_downloader.url_utils import suggest_filename

    u_live1 = f"https://{_d('c3RyaXBjaGF0')}.com/sweet_model"
    fn = suggest_filename(u_live1, "1080p")
    assert fn.startswith("sweet_model_live_")
    assert fn.endswith("_1080p.mp4")

    u_live2 = f"https://{_d('Y2hhdHVyYmF0ZQ==')}.com/babe_123/"
    fn_chat = suggest_filename(u_live2)
    assert fn_chat.startswith("babe_123_live_")
    assert fn_chat.endswith(".mp4")


def test_get_info_live_detection(monkeypatch):
    from video_downloader import downloader

    class FakeYDL:
        def __init__(self, opts=None):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def extract_info(self, url, download=False):
            return {
                "id": "model_1",
                "title": "Model 1 Live",
                "is_live": True,
                "formats": [
                    {"format_id": "1080", "height": 1080, "resolution": "1920x1080", "ext": "mp4"},
                ],
            }

    base = _d("c3RyaXBjaGF0")
    monkeypatch.setattr(downloader.yt_dlp, "YoutubeDL", FakeYDL)
    dl = downloader.Downloader()
    info = dl.get_info(f"https://{base}girls.com/model_1")
    assert info["is_live"] is True
    assert info["title"] == "Model 1 Live"
    assert info["url"] == f"https://{base}.com/model_1"
    assert len(info["formats"]) == 1
    assert info["formats"][0]["format_id"] == "1080"


def test_sanitize_filename():
    from video_downloader.url_utils import sanitize_filename

    assert sanitize_filename("Dune: Part Two / 4K? * <Official> | Trailer") == "Dune_ Part Two _ 4K_ _ _Official_ _ Trailer"
    assert sanitize_filename("Моё любимое видео: 1080p") == "Моё любимое видео_ 1080p"
    assert sanitize_filename("   hello   ") == "hello"
    assert sanitize_filename("") == "video"


def test_join_hls_url_preserves_query_params():
    from video_downloader.hls import join_hls_url

    base = "https://cdn.example.com/vod/model/time/index.m3u8?request_id=req123&uid=uid456&expires=1799999999"
    rel = "max.m3u8"
    joined = join_hls_url(base, rel)
    assert joined.startswith("https://cdn.example.com/vod/model/time/max.m3u8?")
    assert "request_id=req123" in joined
    assert "uid=uid456" in joined
    assert "expires=1799999999" in joined

    # Merge relative query parameters
    rel_with_q = "240p.m3u8?custom=abc"
    joined_merged = join_hls_url(base, rel_with_q)
    assert "custom=abc" in joined_merged
    assert "request_id=req123" in joined_merged


def test_parse_master_playlist_preserves_query_params(monkeypatch):
    master_content = """#EXTM3U
#EXT-X-VERSION:3
#EXT-X-STREAM-INF:BANDWIDTH=1500000,RESOLUTION=1280x720
720p.m3u8
#EXT-X-STREAM-INF:BANDWIDTH=3000000,RESOLUTION=1920x1080
max.m3u8
"""
    monkeypatch.setattr(hls, "_fetch_text", lambda url, headers=None: master_content)
    base_url = "https://cdn.example.com/vod/model/2026/index.m3u8?request_id=a1b2c3d4&uid=u5v6w7x8&expires=1799999999"
    variants = hls.parse_master_playlist(base_url)

    assert len(variants) == 2
    for v in variants:
        assert "request_id=a1b2c3d4" in v["url"]
        assert "uid=u5v6w7x8" in v["url"]
        assert "expires=1799999999" in v["url"]
    assert "720p.m3u8" in variants[0]["url"]
    assert "max.m3u8" in variants[1]["url"]


def test_prepare_stream_detects_vod_and_patches_tokens(monkeypatch, tmp_path):
    master_content = """#EXTM3U
#EXT-X-VERSION:3
#EXT-X-STREAM-INF:BANDWIDTH=3000000,RESOLUTION=1920x1080
max.m3u8
"""
    media_content = """#EXTM3U
#EXT-X-VERSION:3
#EXTINF:2.0,
seg-0.ts
#EXTINF:2.0,
seg-1.ts
#EXT-X-ENDLIST
"""

    def mock_fetch(u, headers=None):
        if "index.m3u8" in u:
            return master_content
        return media_content

    monkeypatch.setattr(hls, "_fetch_text", mock_fetch)
    from video_downloader.downloader import Downloader
    dl = Downloader()

    base_url = "https://cdn.example.com/vod/model/2026/index.m3u8?request_id=a1b2c3d4&uid=u5v6w7x8&expires=1799999999"
    file_url, target_fmt, is_vod = dl._prepare_stream(base_url, "max", {}, str(tmp_path))

    assert is_vod is True
    assert target_fmt is None
    assert file_url.startswith("file:///")
    local_path = file_url[len("file:///"):]
    # On Windows replace leading slash if needed
    if local_path[1] == ":":
        pass
    elif local_path.startswith("/"):
        local_path = local_path[1:]

    with open(local_path, "r", encoding="utf-8") as f:
        patched = f.read()

    assert "seg-0.ts?request_id=a1b2c3d4" in patched
    assert "&check=a1b2v6w79999" in patched
    assert "#EXT-X-ENDLIST" in patched


def test_protected_cdn_caps_concurrent_fragments(monkeypatch, tmp_path):
    captured_opts = {}

    class FakeYDL:
        def __init__(self, opts=None):
            captured_opts.update(opts or {})

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def extract_info(self, url, download=True):
            return {"id": "123", "title": "test", "requested_downloads": []}

    monkeypatch.setattr(downloader.yt_dlp, "YoutubeDL", FakeYDL)
    monkeypatch.setattr(downloader.Downloader, "_find_downloaded", lambda self, base, info: "/tmp/fake.mp4")
    monkeypatch.setattr(downloader.Downloader, "_remux_to_mp4", lambda self, inp, outp: None)

    dl = downloader.Downloader()
    cdn = _d("bWVkaWFmcm9udC5uZXQ=")
    url = f"https://f62.{cdn}/vod/model/time/index.m3u8?request_id=123"
    # Unsafe 16 should be clamped to safe cap 4
    dl.download(url, str(tmp_path / "out.mp4"), concurrent_fragments=16)
    assert captured_opts.get("concurrent_fragment_downloads") == 4

    # Explicit 2 streams is respected
    dl.download(url, str(tmp_path / "out2.mp4"), concurrent_fragments=2)
    assert captured_opts.get("concurrent_fragment_downloads") == 2

    # Explicit 1 stream (safe sequential) is respected
    dl.download(url, str(tmp_path / "out3.mp4"), concurrent_fragments=1)
    assert captured_opts.get("concurrent_fragment_downloads") == 1





