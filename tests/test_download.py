"""End-to-end tests for Phase 01: real HLS downloads."""

import os
import tempfile
import threading

import http.server
import pytest

from video_downloader import cli, downloader, errors, hls

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIXTURE_DIR = os.path.join(PROJECT_ROOT, "fixtures", "hls-vod")


class _Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        rel = self.path.lstrip("/")
        file_path = os.path.join(FIXTURE_DIR, rel)
        if not os.path.isfile(file_path):
            self.send_error(404, "Not Found")
            return
        with open(file_path, "rb") as f:
            data = f.read()
        self.send_response(200)
        self.send_header("Content-Type", "application/octet-stream")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


@pytest.fixture(scope="module")
def hls_server():
    """Serve the HLS fixture over HTTP on a random port."""
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    server.daemon_threads = True
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{port}/master.m3u8"
    finally:
        server.shutdown()
        thread.join()


def _verify(path: str, width: int, height: int) -> dict:
    info = downloader.Downloader().verify_mp4(path)
    assert info["width"] == width
    assert info["height"] == height
    assert info["video_codec"] == "h264"
    assert info["audio_codec"] == "aac"
    assert info["duration"] is not None
    assert info["duration"] > 5
    return info


def test_download_720p(hls_server) -> None:
    with tempfile.TemporaryDirectory() as outdir:
        rc = cli.main([hls_server, "720p", "-o", outdir])
        assert rc == 0
        out_path = os.path.join(outdir, "720p.mp4")
        assert os.path.exists(out_path)
        info = _verify(out_path, 1280, 720)
        assert "mp4" in info["format"]


def test_download_360p(hls_server) -> None:
    with tempfile.TemporaryDirectory() as outdir:
        rc = cli.main([hls_server, "360p", "-o", outdir])
        assert rc == 0
        out_path = os.path.join(outdir, "360p.mp4")
        assert os.path.exists(out_path)
        info = _verify(out_path, 640, 360)
        assert "mp4" in info["format"]


def test_download_twice_same_output_path(hls_server) -> None:
    with tempfile.TemporaryDirectory() as outdir:
        rc1 = cli.main([hls_server, "720p", "-o", outdir])
        assert rc1 == 0
        out_path = os.path.join(outdir, "720p.mp4")
        assert os.path.exists(out_path)
        rc2 = cli.main([hls_server, "720p", "-o", outdir])
        assert rc2 == 0
        assert os.path.exists(out_path)
        info = _verify(out_path, 1280, 720)
        assert "mp4" in info["format"]


def test_invalid_quality(hls_server) -> None:
    with tempfile.TemporaryDirectory() as outdir:
        rc = cli.main([hls_server, "1080p", "-o", outdir])
        assert rc == 1


def test_invalid_master_url(hls_server) -> None:
    rc = cli.main(["http://127.0.0.1:99999/master.m3u8"])
    assert rc == 1


def test_fetch_error_does_not_leak_signed_params(hls_server) -> None:
    signed = f"{hls_server}?token=abc123&expires=1700000000"
    with pytest.raises(errors.PlaylistError) as excinfo:
        hls.parse_master_playlist(signed)
    message = str(excinfo.value)
    assert "token=abc123" not in message
    assert "expires=1700000000" not in message
    assert "master.m3u8" in message


def test_fetch_uses_original_url_with_query(monkeypatch) -> None:
    signed = "https://example.com/master.m3u8?token=abc123&expires=1700000000"
    captured = {}

    class _Resp:
        def read(self):
            return (
                b"#EXTM3U\n"
                b"#EXT-X-STREAM-INF:BANDWIDTH=1000000,RESOLUTION=1280x720\n"
                b"https://example.com/720p.m3u8\n"
            )

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    def _fake_urlopen(url, timeout=15):
        captured["url"] = url
        return _Resp()

    monkeypatch.setattr(hls, "urlopen", _fake_urlopen)
    hls.parse_master_playlist(signed)
    assert captured["url"] == signed


def test_fetch_error_does_not_leak_exception_params(monkeypatch) -> None:
    signed = "https://example.com/master.m3u8?token=abc123&expires=1700000000"

    class _FakeNetError(Exception):
        pass

    def _fake_urlopen(url, timeout=15):
        raise _FakeNetError(f"connect failed for {signed}")

    monkeypatch.setattr(hls, "urlopen", _fake_urlopen)
    with pytest.raises(errors.PlaylistError) as excinfo:
        hls.parse_master_playlist(signed)
    message = str(excinfo.value)
    assert "token=abc123" not in message
    assert "expires=1700000000" not in message
    assert "master.m3u8" in message
