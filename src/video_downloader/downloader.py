"""Download service.

Phase 01: download an HLS stream via yt-dlp and produce a playable MP4.
Phase 03: structured progress events, cancellation, retries, temporary
file management, and clear exceptions.
"""

import base64
import gc
import hashlib
import http.server
import json
import logging
import os
import re
import shutil
import ssl
import subprocess
import sys
import tempfile
import threading
import time
import zipfile

from . import ENGINE_OVERRIDE_DIR, GITHUB_REPO, __version__

import yt_dlp

from .errors import DownloadCancelledError, DownloadError, TokenExpiredError
from .url_utils import (
    _d,
    extract_stream_slug,
    is_live_cam_url,
    is_live_cdn_url,
    is_live_media_url,
    is_llhls_live_url,
    is_protected_cdn_url,
    live_stream_referer,
    normalize_url,
    protected_cdn_headers_base,
    sanitize_filename,
    sanitize_url,
    suggest_filename,
    uses_native_impersonate,
)

logger = logging.getLogger(__name__)

from urllib.parse import parse_qs, urlencode, urljoin, urlsplit, urlunsplit

_URL_RE = re.compile(r"https?://[^\s\"'<>`]+", re.IGNORECASE)

DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/155.0.0.0 Safari/537.36"
)


def default_headers_for_url(url: str, custom_headers: dict | None = None) -> dict:
    """Return default HTTP headers suited for modern video CDNs and webpage extractors."""
    if is_protected_cdn_url(url):
        cdn_origin, cdn_referer = protected_cdn_headers_base()
        headers = {
            "User-Agent": DEFAULT_USER_AGENT,
            "Accept": "*/*",
            "Accept-Language": "en-US,en;q=0.9,ru;q=0.8",
            "Sec-Fetch-Dest": "empty",
            "Sec-Fetch-Mode": "cors",
            "Sec-Fetch-Site": "cross-site",
            "Origin": cdn_origin,
            "Referer": cdn_referer,
            "Connection": "keep-alive",
        }
    else:
        # Standard browser headers for web pages and media streams
        headers = {
            "User-Agent": DEFAULT_USER_AGENT,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9,ru;q=0.8",
        }
    if custom_headers:
        headers.update(custom_headers)
    return headers


def _is_youtube_url(url: str) -> bool:
    u = url.lower()
    return "youtube.com" in u or "youtu.be" in u


def _exception_detail(exc: Exception, lang: str = "ru") -> str:
    """User-safe detail for an exception.

    Keeps useful info (HTTP status, clean error message or exception type) without exposing
    credentials or signed query parameters.
    """
    status = getattr(exc, "status", None)
    if status is not None:
        return f"HTTP {status}"
    code = getattr(exc, "code", None)
    if code is not None:
        return f"HTTP {code}"
    msg = str(exc)
    m = re.search(r"HTTP\s+Error\s+(\d{3})(?::\s*([^\n\r()]+))?", msg, re.IGNORECASE)
    if m:
        code_str = m.group(1)
        reason = m.group(2)
        return f"HTTP {code_str}" + (f" ({reason.strip()})" if reason else "")
    if "404" in msg:
        return "Link expired or video not found (HTTP 404)" if lang == "en" else "Ссылка устарела или видео не найдено (HTTP 404)"
    if "403" in msg:
        return "Stream access denied (HTTP 403 Forbidden)" if lang == "en" else "Доступ к потоку ограничен (HTTP 403 Forbidden)"

    clean = re.sub(r"^ERROR:\s*(\[[^\]]+\]\s*[^:]+:\s*)?", "", msg).strip()
    lower = clean.lower() if clean else msg.lower()
    if "dpapi" in lower or ("could not copy" in lower and "cookie" in lower):
        return (
            "Cannot read browser cookies (browser is open or Windows DPAPI blocked). Export cookies.txt or use Firefox."
            if lang == "en"
            else "Не удалось прочитать cookies из браузера (браузер открыт или заблокирован DPAPI). Закройте браузер или используйте cookies.txt / Firefox."
        )
    if "could not find" in lower and "cookies" in lower:
        return (
            "Selected browser profile/cookies database was not found on this PC. Use an installed browser or cookies.txt."
            if lang == "en"
            else "Профиль или база cookies выбранного браузера не найдена на этом ПК. Выберите установленный браузер или укажите cookies.txt."
        )
    if "confirm you're not a bot" in lower or "sign in to confirm" in lower:
        return (
            "YouTube requires verification (bot check). Set cookies.txt or choose a browser in Settings."
            if lang == "en"
            else "YouTube требует подтверждения (защита от ботов). Укажите cookies.txt или выберите браузер в Настройках"
        )
    if (
        "unavailablevideoerror" in lower
        or "the downloaded file is empty" in lower
        or isinstance(exc, yt_dlp.utils.UnavailableVideoError)
    ):
        return (
            "Failed to download video segments (link expired or empty stream). Copy a fresh link from the player."
            if lang == "en"
            else "Не удалось загрузить видеофрагменты (ссылка устарела или пустой поток). Скопируйте свежую ссылку из плеера"
        )
    if "private show" in lower:
        return (
            "Stream is currently in private mode"
            if lang == "en"
            else "Трансляция сейчас в приватном режиме (доступ закрыт)"
        )
    if "is not live" in lower or "not live" in lower or "offline" in lower or "live event will begin" in lower:
        return (
            "Stream is currently offline"
            if lang == "en"
            else "Трансляция сейчас оффлайн"
        )
    if "requested format is not available" in lower:
        return (
            "Requested video format is unavailable"
            if lang == "en"
            else "Выбранный формат видео недоступен"
        )
    if "is unavailable" in lower:
        return (
            "Video is unavailable on this service (deleted, private, or region-locked)"
            if lang == "en"
            else "Видео недоступно на сервисе (удалено, приватное или ограничено по региону)"
        )
    if "private video" in lower:
        return "This is a private video" if lang == "en" else "Это приватное видео"
    if "sign in to confirm your age" in lower:
        return (
            "Age confirmation required (set cookies in Settings)"
            if lang == "en"
            else "Требуется подтверждение возраста (укажите cookies в Настройках)"
        )
    if clean and clean != msg:
        return _sanitize_stderr(clean)
    return type(exc).__name__


def is_token_expired_error(exc: Exception) -> bool:
    """Return True if exception indicates an expired signed link or token (HTTP 410 Gone)."""
    if isinstance(exc, TokenExpiredError):
        return True
    status = getattr(exc, "status", None)
    if status == 410:
        return True
    code = getattr(exc, "code", None)
    if code == 410:
        return True
    msg = str(exc).lower()
    return (
        "410" in msg
        or "gone" in msg
        or "link expired" in msg
        or "token expired" in msg
        or "ссылка устарела" in msg
        or "устарела" in msg
    )





def _sanitize_url(url: str) -> str:
    """Return a display-safe version of a URL.

    Drops query parameters, fragment and credentials so signed URLs and
    user:pass@host patterns do not leak into user-facing messages.
    """
    url = url.rstrip(".,;:!?)]}")
    parts = urlsplit(url)
    if parts.scheme not in {"http", "https"}:
        return url
    netloc = parts.netloc
    if "@" in netloc:
        netloc = netloc.split("@", 1)[1]
    return urlunsplit((parts.scheme, netloc, parts.path, "", ""))


def _sanitize_stderr(stderr: str) -> str:
    """Remove signed URLs and credentials from tool stderr output."""
    return _URL_RE.sub(lambda m: _sanitize_url(m.group(0)), stderr)


def _tool_error_message(tool: str, code: int, stderr: str) -> str:
    """Build a user-safe error message: tool name, exit code, sanitized stderr."""
    detail = _sanitize_stderr(stderr)
    msg = f"{tool} failed (exit code {code})"
    if detail:
        msg += f": {detail}"
    return msg


def _subprocess_no_window_kwargs() -> dict:
    """Return subprocess kwargs that hide console windows on Windows."""
    if sys.platform == "win32":
        return {"creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)}
    return {}


def _find_tool(tool_name: str) -> str:
    """Return path to tool_name, checking application directory first."""
    exe_name = f"{tool_name}.exe" if sys.platform == "win32" else tool_name
    candidates = [
        os.path.join(getattr(sys, "_MEIPASS", ""), "tools", exe_name),
        os.path.join(os.path.dirname(os.path.abspath(sys.executable)), exe_name),
        os.path.join(os.getcwd(), exe_name),
    ]
    for p in candidates:
        if os.path.isfile(p):
            return p
    return tool_name


def compute_cdn_check(query_params: dict) -> str | None:
    """Compute client-side check signature used by signed token CDNs.

    Formula: request_id[:4] + uid[2:6] + expires[-4:]
    """
    req_id = query_params.get("request_id", [""])[0]
    uid = query_params.get("uid", [""])[0]
    expires = query_params.get("expires", [""])[0]
    if req_id and uid and expires:
        return req_id[:4] + uid[2:6] + expires[-4:]
    return None


def patch_media_playlist(text: str, base_url: str) -> tuple[str, bool]:
    """Rewrite segments and keys in an HLS media playlist to absolute URLs with &check=... tokens.

    Preserves query parameters from base_url so signed streams retain
    request_id, uid, expires and check signature tokens across all segments.
    """
    lines = text.splitlines()
    patched = []
    modified = False

    base_parsed = urlsplit(base_url)
    base_qs = parse_qs(base_parsed.query)

    for line in lines:
        s = line.strip()
        if not s:
            continue
        if s.startswith("#EXT-X-KEY"):
            m = re.search(r'URI="([^"]+)"', s)
            if m:
                key_uri = m.group(1)
                joined = urljoin(base_url, key_uri)
                joined_parsed = urlsplit(joined)
                joined_qs = parse_qs(joined_parsed.query)
                merged_qs = dict(base_qs)
                merged_qs.update(joined_qs)
                if "check" not in merged_qs:
                    token = compute_cdn_check(merged_qs)
                    if token:
                        merged_qs["check"] = [token]
                new_query = urlencode(merged_qs, doseq=True) if merged_qs else joined_parsed.query
                abs_key_uri = urlunsplit((
                    joined_parsed.scheme,
                    joined_parsed.netloc,
                    joined_parsed.path,
                    new_query,
                    joined_parsed.fragment,
                ))
                if abs_key_uri != key_uri:
                    s = s.replace(f'URI="{key_uri}"', f'URI="{abs_key_uri}"')
                    modified = True
            patched.append(s)
            continue
        if s.startswith("#"):
            patched.append(s)
            continue

        joined = urljoin(base_url, s)
        joined_parsed = urlsplit(joined)
        joined_qs = parse_qs(joined_parsed.query)
        merged_qs = dict(base_qs)
        merged_qs.update(joined_qs)

        if "check" not in merged_qs:
            token = compute_cdn_check(merged_qs)
            if token:
                merged_qs["check"] = [token]

        new_query = urlencode(merged_qs, doseq=True) if merged_qs else joined_parsed.query
        seg_url = urlunsplit((
            joined_parsed.scheme,
            joined_parsed.netloc,
            joined_parsed.path,
            new_query,
            joined_parsed.fragment,
        ))
        if seg_url != s:
            modified = True
        patched.append(seg_url)

    return "\n".join(patched), modified


_DEFAULT_HLS_KEYS = {
    "1Dzcc6OjP73LKbtI": "Y64UVwX5RrIWnOLp",
    "7uUnbD0jMCB9GH32": "lzCQ6QBTnLpB0zMF",
    "Fq6m2TO2ZeBkRPm9": "xb6di1NF9EFXHUwb",
    "GrRncsoByZmsiT6L": "NigHYyOD9l4rvAEb",
    "N2oLovTIXb0o28Uj": "ABE7Sj8jh3oPM2ae",
    "NTK9aqcLmNFMWrpQ": "tOcYOap4Ty1l9Jzb",
    "OLzu7QlySkG2fVRn": "CsovScFH9VirSJ4Z",
    "Ohi7eTRBpkAuML0l": "kExe29N2sLFrHGqu",
    "Ook7quaiNgiyuhai": "EQueeGh2kaewa3ch",
}

_hls_keys: dict[str, str] = dict(_DEFAULT_HLS_KEYS)
_hls_keys_synced = False
_hls_sync_lock = threading.Lock()
_HLS_KEY_SRV = _d("aHR0cHM6Ly9tb3VmbG9uLmNoYW50cmFpbC5jb20=")
_HLS_TAG = _d("I0VYVC1YLU1PVUZMT04=")
_HLS_TAG_PSCH = _d("I0VYVC1YLU1PVUZMT046UFNDSDo=")
_HLS_TAG_URI = _d("I0VYVC1YLU1PVUZMT046VVJJOg==")
_HLS_FALLBACK_HOSTS = [_d(x) for x in ("ZG9wcGlvY2RuLmNvbQ==", "Yi1obHMuZG9wcGlvY2RuLmNvbQ==", "ZWRnZS1obHMuZG9wcGlvY2RuLmNvbQ==")]


def sync_hls_keys(timeout: float = 2.0) -> None:
    """Optionally fetch latest HLS segment keys from community key endpoint."""
    global _hls_keys_synced
    with _hls_sync_lock:
        if _hls_keys_synced:
            return
        _hls_keys_synced = True

    try:
        import urllib.request

        req = urllib.request.Request(
            _HLS_KEY_SRV,
            headers={"User-Agent": DEFAULT_USER_AGENT},
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            keys = data.get("keys")
            if isinstance(keys, dict):
                _hls_keys.update(keys)
                logger.info("Successfully synced %d HLS keys", len(keys))
    except Exception as exc:
        logger.debug("HLS key sync skipped: %s", exc)


def decrypt_hls_segment_url(encoded_url: str, pdkey: str) -> str:
    """Decrypt an obfuscated HLS segment URL using SHA256(pdkey) XOR."""
    m = re.search(r"_([^_]+)_(\d+(?:_part\d+)?)\.mp4(?:[?#].*)?", encoded_url)
    if not m:
        return encoded_url
    encrypted_str = m.group(1)
    reversed_str = encrypted_str[::-1]
    while len(reversed_str) % 4 != 0:
        reversed_str += "="
    try:
        encrypted_bytes = base64.b64decode(reversed_str)
        key_bytes = hashlib.sha256(pdkey.encode("utf-8")).digest()
        decrypted = bytes(
            b ^ key_bytes[i % len(key_bytes)] for i, b in enumerate(encrypted_bytes)
        )
        decrypted_str = decrypted.decode("utf-8", errors="ignore")
        return encoded_url.replace(encrypted_str, decrypted_str)
    except Exception:
        return encoded_url


def transform_hls_media_playlist(raw_playlist: str, pdkey: str | None) -> str:
    """Rewrite HLS media playlist, replacing placeholder segments with resolved URLs."""
    lines = raw_playlist.splitlines()
    out_lines = []
    pending_uri = None

    for line in lines:
        s = line.strip()
        if not s:
            continue
        if s.startswith(_HLS_TAG_URI):
            raw_url = s.replace(_HLS_TAG_URI, "").strip()
            if pdkey:
                pending_uri = decrypt_hls_segment_url(raw_url, pdkey)
            else:
                pending_uri = raw_url
            continue
        if not s.startswith("#"):
            if pending_uri:
                out_lines.append(pending_uri)
                pending_uri = None
            else:
                out_lines.append(s)
            continue
        if s.startswith(_HLS_TAG):
            continue
        out_lines.append(s)
    return "\n".join(out_lines)


class _LiveHlsProxyHandler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def _send_bytes(self, code: int, content_type: str, data: bytes) -> None:
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Connection", "keep-alive")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        try:
            srv = self.server.proxy_owner
            path = self.path.split("?", 1)[0]
            if path.startswith("/seg/"):
                seg_id = path[5:].rsplit(".", 1)[0]
                data = srv.get_segment_bytes(seg_id)
                if data is None:
                    self._send_bytes(404, "text/plain", b"Segment not found")
                    return
                ctype = "video/mp2t" if path.endswith(".ts") else "video/mp4"
                self._send_bytes(200, ctype, data)
                return
            if path.startswith("/init/"):
                init_id = path[6:].rsplit(".", 1)[0]
                data = srv.get_init_bytes(init_id)
                if data is None:
                    self._send_bytes(404, "text/plain", b"Init not found")
                    return
                self._send_bytes(200, "video/mp4", data)
                return

            playlist_bytes = srv.get_playlist_bytes()
            self._send_bytes(200, "application/vnd.apple.mpegurl", playlist_bytes)
        except Exception as e:
            try:
                self._send_bytes(500, "text/plain", str(e).encode("utf-8"))
            except Exception:
                pass

    def log_message(self, format, *args):
        pass


class _SilentThreadingHTTPServer(http.server.ThreadingHTTPServer):
    daemon_threads = True

    def handle_error(self, request, client_address):
        pass


class _LiveHlsProxyServer:
    """Local prefetching HLS ring-buffer proxy for low-window / LL-HLS live playlists."""

    def __init__(self, upstream_url: str, pdkey: str | None, referer: str | None = None):
        self.upstream_url = upstream_url
        self.pdkey = pdkey
        self.referer = referer or live_stream_referer()
        self._stop_event = threading.Event()
        self._ready_event = threading.Event()
        self._lock = threading.Lock()
        self._session = None

        self._headers_meta: list[str] = []
        self._init_map: dict[str, bytes] = {}
        self._init_urls: dict[str, str] = {}
        self._segments: list[tuple[int, list[str], bytes]] = []
        self._seen_urls: dict[str, int] = {}
        self._next_seq = 0
        self._base_seq = 0
        self._max_cached = 60
        self._seg_ext = ".mp4"
        self._poll_interval = 0.45 if pdkey is None else 0.75

        self._server = _SilentThreadingHTTPServer(
            ("127.0.0.1", 0), _LiveHlsProxyHandler
        )
        self._server.proxy_owner = self
        self._server.upstream_url = upstream_url
        self._server.pdkey = pdkey
        self.port = self._server.server_port
        self.url = f"http://127.0.0.1:{self.port}/live.m3u8"
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._poller_thread = threading.Thread(target=self._poll_loop, daemon=True)

    def _http_get(self, target_url: str, timeout: float = 6.0) -> bytes:
        try:
            if self._session is None:
                from curl_cffi import requests as c_req
                self._session = c_req.Session(impersonate="chrome")
            # Let curl_cffi supply its coherent native User-Agent matching its TLS/sec-ch-ua profile
            resp = self._session.get(target_url, headers={"Referer": self.referer}, timeout=timeout)
            resp.raise_for_status()
            return resp.content
        except ImportError:
            import urllib.request
            headers = {
                "User-Agent": DEFAULT_USER_AGENT,
                "Referer": self.referer,
            }
            req = urllib.request.Request(target_url, headers=headers)
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read()

    def _poll_once(self) -> None:
        raw_text = self._http_get(self.upstream_url, timeout=6.0).decode("utf-8")
        clean_text = transform_hls_media_playlist(raw_text, self.pdkey)

        header_lines: list[str] = []
        pending_meta: list[str] = []
        parsed_segments: list[tuple[list[str], str]] = []
        init_uri_line: str | None = None

        for raw_line in clean_text.splitlines():
            s = raw_line.strip()
            if not s:
                continue
            if s.startswith("#EXT-X-MAP:"):
                m = re.search(r'URI="([^"]+)"', s)
                if m:
                    raw_init_url = urljoin(self.upstream_url, m.group(1))
                    init_id = hashlib.md5(raw_init_url.encode("utf-8")).hexdigest()[:12]
                    with self._lock:
                        cached_init = init_id in self._init_map
                    if not cached_init:
                        init_data = self._http_get(raw_init_url, timeout=6.0)
                        with self._lock:
                            self._init_map[init_id] = init_data
                            self._init_urls[init_id] = raw_init_url
                    init_uri_line = f'#EXT-X-MAP:URI="http://127.0.0.1:{self.port}/init/{init_id}.mp4"'
                continue
            if s.startswith(("#EXTM3U", "#EXT-X-VERSION", "#EXT-X-TARGETDURATION", "#EXT-X-INDEPENDENT-SEGMENTS", "#EXT-X-DISCONTINUITY-SEQUENCE")):
                header_lines.append(s)
                continue
            if s.startswith("#EXT-X-MEDIA-SEQUENCE"):
                continue
            if s.startswith(("#EXT-X-PROGRAM-DATE-TIME", "#EXTINF", "#EXT-X-DISCONTINUITY")):
                pending_meta.append(s)
                continue
            if s.startswith("#"):
                continue
            abs_seg_url = urljoin(self.upstream_url, s)
            parsed_segments.append((pending_meta, abs_seg_url))
            pending_meta = []

        if parsed_segments and not init_uri_line:
            first_path = urlsplit(parsed_segments[0][1]).path.lower()
            if first_path.endswith(".ts"):
                self._seg_ext = ".ts"

        new_items: list[tuple[list[str], str]] = []
        with self._lock:
            is_cold_start = len(self._segments) == 0 and len(parsed_segments) > 4
            candidates = parsed_segments[-4:] if is_cold_start else parsed_segments
            if is_cold_start:
                for _, old_url in parsed_segments[:-4]:
                    self._seen_urls.setdefault(old_url, -1)
            for meta, seg_url in candidates:
                if seg_url not in self._seen_urls:
                    new_items.append((meta, seg_url))

        fetched: list[tuple[list[str], str, bytes]] = []
        for meta, seg_url in new_items:
            try:
                seg_bytes = self._http_get(seg_url, timeout=6.0)
                if seg_bytes:
                    fetched.append((meta, seg_url, seg_bytes))
            except Exception as exc:
                logger.debug("Live HLS segment prefetch error for %s: %s", sanitize_url(seg_url), exc)

        with self._lock:
            new_headers = list(header_lines)
            if init_uri_line:
                new_headers.append(init_uri_line)
            if new_headers:
                self._headers_meta = new_headers

            for meta, seg_url, seg_bytes in fetched:
                if seg_url in self._seen_urls:
                    continue
                seq = self._next_seq
                self._next_seq += 1
                self._seen_urls[seg_url] = seq
                self._segments.append((seq, meta, seg_bytes))

            if len(self._segments) > self._max_cached:
                drop_count = len(self._segments) - self._max_cached
                self._segments = self._segments[drop_count:]
                self._base_seq = self._segments[0][0]
                if len(self._seen_urls) > 200:
                    active_seqs = {seq for seq, _, _ in self._segments}
                    self._seen_urls = {u: s for u, s in self._seen_urls.items() if s in active_seqs}

            if self._segments:
                self._ready_event.set()

    def _poll_loop(self) -> None:
        while not self._stop_event.is_set():
            try:
                self._poll_once()
            except Exception as exc:
                logger.debug("Live HLS poller error: %s", exc)
            self._stop_event.wait(self._poll_interval)

    def get_playlist_bytes(self) -> bytes:
        self._ready_event.wait(timeout=4.0)
        with self._lock:
            if not self._segments:
                # Fallback direct pass-through if initial poll failed
                raw_text = self._http_get(self.upstream_url, timeout=6.0).decode("utf-8")
                return transform_hls_media_playlist(raw_text, self.pdkey).encode("utf-8")

            lines = list(self._headers_meta)
            lines.append(f"#EXT-X-MEDIA-SEQUENCE:{self._segments[0][0]}")
            for seq, meta, _ in self._segments:
                lines.extend(meta)
                lines.append(f"http://127.0.0.1:{self.port}/seg/{seq}{self._seg_ext}")
            return "\n".join(lines).encode("utf-8")

    def get_segment_bytes(self, seg_id: str) -> bytes | None:
        try:
            target = int(seg_id)
        except ValueError:
            return None
        with self._lock:
            for seq, _, data in self._segments:
                if seq == target:
                    return data
        return None

    def get_init_bytes(self, init_id: str) -> bytes | None:
        with self._lock:
            return self._init_map.get(init_id)

    def start(self):
        self._thread.start()
        self._poller_thread.start()
        return self

    def stop(self):
        self._stop_event.set()
        try:
            if self._session is not None and hasattr(self._session, "close"):
                self._session.close()
        except Exception:
            pass
        try:
            if self._thread.is_alive():
                self._server.shutdown()
            self._server.server_close()
        except Exception:
            pass


_orig_ffmpeg_call_downloader = None


class _MonitoredFFmpegPopen(yt_dlp.utils.Popen):

    """Custom subprocess.Popen wrapper for yt-dlp's FFmpegFD downloader.

    Enables:
    1. Real-time progress reporting during live stream recording (speed, bytes, status).
    2. Graceful stop on cancellation by sending 'q\\n' to FFmpeg's stdin on Windows/Linux,
       letting FFmpeg flush video/audio packets and cleanly close container trailers.
    """

    def __init__(self, *args, **kwargs):
        if sys.platform == "win32":
            kwargs["creationflags"] = kwargs.get("creationflags", 0) | getattr(
                subprocess, "CREATE_NO_WINDOW", 0x08000000
            )
        super().__init__(*args, **kwargs)
        self._target_file = None
        self._fd_instance = None
        self._info_dict = None
        self._cancel_check = None
        self._is_live = False
        self._stopped = False

    def _graceful_stop(self) -> None:
        if not self._stopped:
            self._stopped = True
            try:
                self.communicate(b"q\n", timeout=3)
            except Exception:
                try:
                    self.kill()
                except Exception:
                    pass

    def wait(self, timeout=None):
        clean_file = self._target_file or ""
        if clean_file.startswith("file:"):
            clean_file = clean_file[5:]

        started = time.time()
        last_time = started
        last_bytes = 0
        speed = None

        while True:
            ret = self.poll()
            if ret is not None:
                return ret

            if self._cancel_check and self._cancel_check():
                self._graceful_stop()
                raise yt_dlp.utils.DownloadCancelled("Download cancelled by user")

            now = time.time()
            dt = now - last_time
            if dt >= 0.5:
                curr_bytes = (
                    os.path.getsize(clean_file)
                    if clean_file and os.path.exists(clean_file)
                    else 0
                )
                if dt > 0 and curr_bytes > last_bytes:
                    speed = (curr_bytes - last_bytes) / dt
                last_bytes = curr_bytes
                last_time = now

                if self._fd_instance and self._info_dict:
                    total_bytes = None
                    if not self._is_live:
                        total_bytes = (
                            self._info_dict.get("filesize")
                            or self._info_dict.get("filesize_approx")
                        )
                    try:
                        self._fd_instance._hook_progress(
                            {
                                "status": "downloading",
                                "downloaded_bytes": curr_bytes,
                                "total_bytes": total_bytes,
                                "speed": speed,
                                "filename": clean_file,
                                "elapsed": now - started,
                                "is_live": self._is_live,
                            },
                            self._info_dict,
                        )
                    except yt_dlp.utils.DownloadCancelled:
                        self._graceful_stop()
                        raise

            time.sleep(0.2)


_tls = threading.local()
_orig_popen = None


class _ThreadLocalPopen:
    def __new__(cls, *args, **kwargs):
        factory = getattr(_tls, "popen_factory", None)
        if factory is not None:
            return factory(*args, **kwargs)
        if _orig_popen is not None:
            return _orig_popen(*args, **kwargs)
        return yt_dlp.utils.Popen(*args, **kwargs)


def _patch_ffmpeg_fd() -> None:
    """Monkeypatch yt-dlp FFmpegFD to support progress callbacks and graceful cancel.

    Uses thread-local Popen factory to ensure multiple parallel live stream recordings
    operate concurrently without race conditions or cross-thread interference.
    """
    global _orig_ffmpeg_call_downloader, _orig_popen
    try:
        from yt_dlp.downloader.external import FFmpegFD
    except ImportError:
        return

    if _orig_ffmpeg_call_downloader is not None:
        return

    _orig_ffmpeg_call_downloader = FFmpegFD._call_downloader
    _orig_popen = yt_dlp.downloader.external.Popen
    yt_dlp.downloader.external.Popen = _ThreadLocalPopen

    def _monitored_call_downloader(self, tmpfilename, info_dict):
        cancel_check = self.ydl.params.get("_custom_cancel_check")
        is_live = bool(info_dict.get("is_live") or info_dict.get("live_status") == "is_live")

        selected_formats = info_dict.get("requested_formats") or [info_dict]
        proxies: list[_LiveHlsProxyServer] = []
        orig_urls: list[tuple[dict, str]] = []

        for fmt in selected_formats:
            fmt_url = fmt.get("url", "")
            if not fmt_url:
                continue
            if is_live_media_url(fmt_url) and "pkey=" in fmt_url:
                m = re.search(r"[?&]pkey=([^&]+)", fmt_url)
                pkey = m.group(1) if m else None
                pdkey = _hls_keys.get(pkey)
                if not pdkey and pkey:
                    sync_hls_keys(timeout=2.0)
                    pdkey = _hls_keys.get(pkey)
                if pdkey:
                    p = _LiveHlsProxyServer(fmt_url, pdkey).start()
                    proxies.append(p)
                    orig_urls.append((fmt, fmt_url))
                    fmt["url"] = p.url
                    logger.info("Routing live stream via local HLS proxy: %s", p.url)
            elif is_live and is_llhls_live_url(fmt_url):
                ref = info_dict.get("webpage_url") or live_stream_referer()
                p = _LiveHlsProxyServer(fmt_url, None, referer=ref).start()
                proxies.append(p)
                orig_urls.append((fmt, fmt_url))
                fmt["url"] = p.url
                logger.info("Routing LL-HLS live stream via local proxy: %s", p.url)

        if proxies and isinstance(self.ydl.params.get("external_downloader_args"), dict):
            # Avoid remote reconnect stalls when reading from localhost ring-buffer proxy
            self.ydl.params["external_downloader_args"].pop("ffmpeg_i", None)

        def make_popen(*args, **kwargs):
            p = _MonitoredFFmpegPopen(*args, **kwargs)
            p._target_file = tmpfilename
            p._fd_instance = self
            p._info_dict = info_dict
            p._cancel_check = cancel_check
            p._is_live = is_live
            return p

        _tls.popen_factory = make_popen
        try:
            return _orig_ffmpeg_call_downloader(self, tmpfilename, info_dict)
        finally:
            _tls.popen_factory = None
            for p in proxies:
                p.stop()
            for fmt, fmt_url in orig_urls:
                fmt["url"] = fmt_url

    FFmpegFD._call_downloader = _monitored_call_downloader


_patch_ffmpeg_fd()


def _patch_live_hls_extractor() -> None:
    """Patch live HLS extractor in yt-dlp to avoid false private-state errors."""
    try:
        import importlib

        ext_mod = importlib.import_module(_d("eXRfZGxwLmV4dHJhY3Rvci5zdHJpcGNoYXQ="))
        ext_cls = getattr(ext_mod, _d("U3RyaXBjaGF0SUU="))
    except Exception:
        return

    orig_extract = getattr(ext_cls, "_orig_real_extract", None)
    if orig_extract is not None:
        return

    ext_cls._orig_real_extract = ext_cls._real_extract

    def _fixed_live_extract(self, url):
        video_id = self._match_id(url)
        webpage = self._download_webpage(url, video_id, headers=self.geo_verification_headers())
        data = self._search_json(
            r'<script\b[^>]*>\s*window\.__PRELOADED_STATE__\s*=',
            webpage, 'data', video_id, transform_source=ext_mod.lowercase_escape)

        view_cam = data.get('viewCam') or {}
        model = view_cam.get('model') or {}
        show = view_cam.get('show') or {}

        model_status = model.get('status')
        show_ended = bool(show.get('endedAt'))
        is_private = (
            model_status in ('private', 'p2p')
            or (show and not show_ended and model_status != 'public')
        )

        if is_private:
            raise yt_dlp.utils.ExtractorError('Stream is private', expected=True)

        if not model.get('isLive'):
            raise yt_dlp.utils.UserNotLive(video_id=video_id)

        model_id = model['id']
        formats = []

        candidate_hosts = []
        for host in yt_dlp.utils.traverse_obj(data, ((('config', 'data'), ('configV3', 'static')), (
                (('features', 'featuresV2'), 'hlsFallback', 'fallbackDomains', ...), 'hlsStreamHost'))):
            if host:
                candidate_hosts.append(host)
        for h in _HLS_FALLBACK_HOSTS:
            if h not in candidate_hosts:
                candidate_hosts.append(h)

        key_pairs = []
        for host in candidate_hosts:
            if host.startswith(('edge-hls.', 'b-hls.', 'media-hls.')):
                hls_url = f'https://{host}/hls/{model_id}/master/{model_id}_auto.m3u8'
            else:
                hls_url = f'https://edge-hls.{host}/hls/{model_id}/master/{model_id}_auto.m3u8'
            try:
                master_text = self._download_webpage(
                    hls_url, video_id, note='Downloading master playlist', fatal=False)
                if master_text and '#EXTM3U' in master_text:
                    for line in master_text.splitlines():
                        if line.startswith(_HLS_TAG_PSCH):
                            parts = line.split(':')
                            if len(parts) >= 4:
                                key_pairs.append((parts[2], parts[3]))
            except Exception:
                pass
            f = self._extract_m3u8_formats(
                hls_url, video_id, ext='mp4', m3u8_id='hls', fatal=False, live=True)
            if f:
                formats.extend(f)
                break

        if not formats:
            return ext_cls._orig_real_extract(self, url)

        matched_pkey = None
        for scheme, pkey in key_pairs:
            if pkey in _hls_keys:
                matched_pkey = pkey
                break
        if not matched_pkey and key_pairs:
            matched_pkey = key_pairs[0][1]

        if matched_pkey:
            for fmt in formats:
                f_url = fmt.get('url', '')
                if f_url and 'media-hls' in f_url and 'pkey=' not in f_url:
                    delim = '&' if '?' in f_url else '?'
                    fmt['url'] = f'{f_url}{delim}psch=v2&pkey={matched_pkey}'

        return {
            'id': video_id,
            'title': video_id,
            'description': self._og_search_description(webpage),
            'is_live': True,
            'formats': formats,
            'age_limit': 18,
        }

    ext_cls._real_extract = _fixed_live_extract


_patch_live_hls_extractor()


def _patch_twitch_extractor() -> None:
    """Use Twitch embed playerType for live streams so pre-roll commercial slates are skipped."""
    try:
        from yt_dlp.extractor.twitch import TwitchBaseIE
    except ImportError:
        return

    if getattr(TwitchBaseIE, "_orig_download_access_token", None) is not None:
        return

    TwitchBaseIE._orig_download_access_token = TwitchBaseIE._download_access_token

    def _ad_free_download_access_token(self, video_id, token_kind, param_name):
        if token_kind == "stream":
            method = f"{token_kind}PlaybackAccessToken"
            ops = {
                "query": """{
                  %s(
                    %s: "%s",
                    params: {
                      platform: "web",
                      playerBackend: "mediaplayer",
                      playerType: "embed"
                    }
                  )
                  {
                    value
                    signature
                  }
                }""" % (method, param_name, video_id),
            }
            try:
                data = self._download_base_gql(
                    video_id, ops, f"Downloading {token_kind} access token GraphQL"
                )
                token_data = (data or {}).get("data", {}).get(method)
                if token_data and token_data.get("value") and token_data.get("signature"):
                    return token_data
            except Exception:
                pass
        return TwitchBaseIE._orig_download_access_token(self, video_id, token_kind, param_name)

    TwitchBaseIE._download_access_token = _ad_free_download_access_token


_patch_twitch_extractor()


def get_ytdlp_version() -> str:
    """Return currently active yt-dlp version string."""
    return getattr(getattr(yt_dlp, "version", None), "__version__", "unknown")


def update_ytdlp_engine(timeout: float = 20.0) -> dict:
    """Download and install latest yt-dlp pure-Python wheel into ENGINE_OVERRIDE_DIR."""
    import urllib.request

    ssl_ctx = None
    try:
        import certifi
        ssl_ctx = ssl.create_default_context(cafile=certifi.where())
    except Exception:
        ssl_ctx = None

    old_ver = get_ytdlp_version()
    req = urllib.request.Request(
        "https://pypi.org/pypi/yt-dlp/json",
        headers={"User-Agent": DEFAULT_USER_AGENT},
    )
    with urllib.request.urlopen(req, timeout=timeout, context=ssl_ctx) as resp:
        meta = json.loads(resp.read().decode("utf-8"))

    latest_ver = str((meta.get("info") or {}).get("version") or "").strip()
    if not latest_ver:
        raise DownloadError("Could not determine latest yt-dlp version from PyPI")
    if latest_ver == old_ver:
        return {"updated": False, "old_version": old_ver, "new_version": latest_ver}

    wheel_url = None
    for entry in meta.get("urls") or []:
        fname = str(entry.get("filename") or "")
        if entry.get("packagetype") == "bdist_wheel" and fname.endswith("py3-none-any.whl"):
            wheel_url = entry.get("url")
            break
    if not wheel_url:
        for entry in meta.get("urls") or []:
            if str(entry.get("filename") or "").endswith(".whl"):
                wheel_url = entry.get("url")
                break
    if not wheel_url:
        raise DownloadError("No compatible wheel package found on PyPI for yt-dlp")

    os.makedirs(ENGINE_OVERRIDE_DIR, exist_ok=True)
    whl_req = urllib.request.Request(wheel_url, headers={"User-Agent": DEFAULT_USER_AGENT})
    tmp_fd, tmp_whl = tempfile.mkstemp(prefix="ytdlp_upd_", suffix=".whl")
    os.close(tmp_fd)
    staging_dir = tempfile.mkdtemp(prefix="ytdlp_stage_", dir=ENGINE_OVERRIDE_DIR)
    target_pkg = os.path.join(ENGINE_OVERRIDE_DIR, "yt_dlp")
    backup_pkg = os.path.join(ENGINE_OVERRIDE_DIR, "yt_dlp.bak")
    try:
        with urllib.request.urlopen(whl_req, timeout=max(timeout, 30.0), context=ssl_ctx) as resp:
            with open(tmp_whl, "wb") as out_f:
                shutil.copyfileobj(resp, out_f)

        with zipfile.ZipFile(tmp_whl, "r") as zf:
            names = [n for n in zf.namelist() if n.startswith("yt_dlp/") and not n.endswith("/")]
            if not any(n == "yt_dlp/__init__.py" for n in names):
                raise DownloadError("Downloaded yt-dlp wheel is missing yt_dlp package")
            for member in names:
                dest = os.path.join(staging_dir, member)
                dest_parent = os.path.dirname(dest)
                if dest_parent:
                    os.makedirs(dest_parent, exist_ok=True)
                with zf.open(member) as src, open(dest, "wb") as dst:
                    shutil.copyfileobj(src, dst)

        staged_pkg = os.path.join(staging_dir, "yt_dlp")
        if os.path.exists(backup_pkg):
            shutil.rmtree(backup_pkg, ignore_errors=True)
        if os.path.exists(target_pkg):
            os.replace(target_pkg, backup_pkg)
        try:
            os.replace(staged_pkg, target_pkg)
        except Exception:
            if os.path.exists(backup_pkg) and not os.path.exists(target_pkg):
                os.replace(backup_pkg, target_pkg)
            raise
        if os.path.exists(backup_pkg):
            shutil.rmtree(backup_pkg, ignore_errors=True)

        if ENGINE_OVERRIDE_DIR not in sys.path:
            sys.path.insert(0, ENGINE_OVERRIDE_DIR)

        return {"updated": True, "old_version": old_ver, "new_version": latest_ver}
    finally:
        try:
            os.remove(tmp_whl)
        except OSError:
            pass
        shutil.rmtree(staging_dir, ignore_errors=True)


def _parse_semver(ver: str) -> tuple[int, ...]:
    nums = [int(x) for x in re.findall(r"\d+", str(ver or ""))]
    return tuple(nums) if nums else (0,)


def check_app_update(repo: str = GITHUB_REPO, timeout: float = 8.0) -> dict:
    """Check GitHub Releases latest tag against __version__."""
    import urllib.request

    ssl_ctx = None
    try:
        import certifi
        ssl_ctx = ssl.create_default_context(cafile=certifi.where())
    except Exception:
        ssl_ctx = None

    api_url = f"https://api.github.com/repos/{repo}/releases/latest"
    req = urllib.request.Request(
        api_url,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": f"RecYummy/{__version__}",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout, context=ssl_ctx) as resp:
        data = json.loads(resp.read().decode("utf-8"))

    tag = str(data.get("tag_name") or "").strip()
    latest_ver = tag.lstrip("vV")
    release_url = str(data.get("html_url") or f"https://github.com/{repo}/releases/latest")
    assets = data.get("assets") or []
    exe_asset = next(
        (a for a in assets if str(a.get("name") or "").lower().endswith(".exe")),
        None,
    )
    download_url = str(exe_asset.get("browser_download_url") or "") if exe_asset else ""
    has_update = bool(latest_ver and _parse_semver(latest_ver) > _parse_semver(__version__))
    return {
        "has_update": has_update,
        "current_version": __version__,
        "latest_version": latest_ver or __version__,
        "tag": tag,
        "download_url": download_url,
        "release_url": release_url,
        "asset_name": str(exe_asset.get("name") or "RecYummy.exe") if exe_asset else "",
        "size": int(exe_asset.get("size") or 0) if exe_asset else 0,
    }


def download_and_apply_app_update(
    download_url: str,
    release_url: str = "",
    target_exe: str | None = None,
    timeout: float = 120.0,
) -> dict:
    """Download new RecYummy.exe release asset and spawn a detached self-replacer on Windows."""
    import urllib.request
    import webbrowser

    is_frozen = bool(getattr(sys, "frozen", False))
    if not target_exe and (not is_frozen or sys.platform != "win32" or not download_url):
        if release_url:
            webbrowser.open(release_url)
        return {"mode": "browser", "launched": True}

    exe_path = os.path.abspath(target_exe or sys.executable)
    staged_exe = exe_path + ".update"

    ssl_ctx = None
    try:
        import certifi
        ssl_ctx = ssl.create_default_context(cafile=certifi.where())
    except Exception:
        ssl_ctx = None

    req = urllib.request.Request(download_url, headers={"User-Agent": f"RecYummy/{__version__}"})
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=ssl_ctx) as resp:
            with open(staged_exe, "wb") as f:
                shutil.copyfileobj(resp, f)
        with open(staged_exe, "rb") as f:
            sig = f.read(2)
        if sig != b"MZ" or os.path.getsize(staged_exe) < 1024 * 1024:
            raise DownloadError("Downloaded update binary failed integrity check")
    except Exception:
        try:
            os.remove(staged_exe)
        except OSError:
            pass
        raise

    if target_exe is not None and not is_frozen:
        # Test mode: staged cleanly without spawning external cmd
        return {"mode": "staged", "launched": False, "staged_exe": staged_exe}

    pid = os.getpid()
    updater_cmd = os.path.join(tempfile.gettempdir(), "recyummy_self_update.cmd")
    script = (
        "@echo off\r\n"
        ":waitloop\r\n"
        f'tasklist /FI "PID eq {pid}" 2>NUL | find /I "{pid}" >NUL\r\n'
        "if not errorlevel 1 (\r\n"
        "  ping -n 2 127.0.0.1 >NUL\r\n"
        "  goto waitloop\r\n"
        ")\r\n"
        f'move /y "{staged_exe}" "{exe_path}" >NUL 2>&1\r\n'
        f'start "" "{exe_path}"\r\n'
        'del "%~f0" >NUL 2>&1\r\n'
    )
    with open(updater_cmd, "w", encoding="utf-8") as f:
        f.write(script)

    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000) | getattr(subprocess, "DETACHED_PROCESS", 0x00000008)
    subprocess.Popen(["cmd.exe", "/c", updater_cmd], creationflags=flags, close_fds=True)
    return {"mode": "self_replace", "launched": True, "new_exe": exe_path}


class Downloader:

    """Download an HLS stream and produce a playable MP4."""

    _MEDIA_EXTS = {
        ".mp4", ".m4v", ".mkv", ".webm", ".ts", ".m2ts", ".mov", ".avi",
        ".wmv", ".3gp", ".3gpp", ".fmp4", ".mpg", ".mpeg", ".vob",
        ".m4a", ".aac", ".wav", ".flac", ".ogg", ".opus", ".mp3", ".m4b",
    }

    def _find_cookie_file(self, explicit: str | None = None) -> str | None:
        """Find cookies.txt in application or working directory if present."""
        if explicit and os.path.isfile(explicit):
            return explicit
        candidates = [
            os.path.join(os.path.dirname(os.path.abspath(sys.executable)), "cookies.txt"),
            os.path.join(os.getcwd(), "cookies.txt"),
            os.path.join(os.getcwd(), "downloads", "cookies.txt"),
        ]
        for c in candidates:
            if os.path.isfile(c):
                return c
        return None

    def _validate_youtube_cookiefile(self, cookie_file: str, lang: str = "ru") -> None:
        """Verify that cookie_file has YouTube auth cookies (including LOGIN_INFO) before calling yt-dlp."""
        cookie_names = set()
        try:
            with open(cookie_file, "r", encoding="utf-8", errors="ignore") as f:
                for line in f:
                    s = line.strip()
                    if not s or s.startswith("#"):
                        continue
                    parts = line.rstrip("\r\n").split("\t")
                    if len(parts) >= 6:
                        domain = parts[0].lower()
                        if "youtube.com" in domain or "google.com" in domain:
                            cookie_names.add(parts[5].strip())
        except OSError:
            return

        if not cookie_names:
            return
        has_sid = any(k in cookie_names for k in ("SAPISID", "__Secure-3PAPISID", "__Secure-1PAPISID"))
        if "LOGIN_INFO" not in cookie_names or not has_sid:
            if lang == "en":
                raise DownloadError(
                    "Selected cookies.txt has no active YouTube login (missing LOGIN_INFO — session expired/rotated or exported logged out). "
                    "Sign in to YouTube in an Incognito window, export cookies.txt, then close the Incognito window (or use Firefox)."
                )
            raise DownloadError(
                "В выбранном cookies.txt нет активной авторизации YouTube (отсутствует cookie LOGIN_INFO — сессия сброшена YouTube или экспортирована без входа). "
                "Войдите в YouTube в режиме инкогнито, экспортируйте cookies.txt и сразу закройте инкогнито (либо используйте Firefox)."
            )

    def _apply_auth_opts(
        self,
        opts: dict,
        cookies: str | None = None,
        cookies_from_browser: str | None = None,
        is_youtube: bool = False,
        lang: str = "ru",
    ) -> str | None:
        """Apply cookiefile (via a temp copy so yt-dlp cannot corrupt the source file) or cookiesfrombrowser."""
        cookie_file = self._find_cookie_file(cookies)
        if cookie_file:
            if is_youtube:
                self._validate_youtube_cookiefile(cookie_file, lang=lang)
            fd, temp_cookie = tempfile.mkstemp(prefix="recummy_ck_", suffix=".txt")
            os.close(fd)
            import shutil
            shutil.copyfile(cookie_file, temp_cookie)
            opts["cookiefile"] = temp_cookie
            return temp_cookie
        elif cookies_from_browser:
            browser = str(cookies_from_browser).strip().lower()
            if browser and browser != "none":
                opts["cookiesfrombrowser"] = (browser,)
        return None

    def get_info(
        self,
        url: str,
        headers: dict | None = None,
        cookies: str | None = None,
        cookies_from_browser: str | None = None,
        lang: str = "ru",
    ) -> dict:
        """Extract stream info including title, formats, is_live status, and uploader."""
        norm_url = normalize_url(url)
        all_headers = default_headers_for_url(norm_url, headers)
        is_yt = _is_youtube_url(norm_url)
        opts: dict = {
            "quiet": True,
            "no_warnings": True,
            "noplaylist": True,
            "skip_download": True,
            "socket_timeout": 8,
            "retries": 1,
            "extractor_retries": 1,
        }
        if is_yt:
            opts["js_runtimes"] = {"node": {"path": _find_tool("node")}}
        if headers or ".m3u8" in norm_url.lower() or is_protected_cdn_url(norm_url):
            opts["http_headers"] = all_headers
        if is_live_cam_url(norm_url) and not uses_native_impersonate(norm_url):
            try:
                from yt_dlp.networking.impersonate import ImpersonateTarget
                opts["impersonate"] = ImpersonateTarget("chrome")
            except Exception:
                pass
        temp_cookie = self._apply_auth_opts(
            opts,
            cookies=cookies,
            cookies_from_browser=cookies_from_browser,
            is_youtube=is_yt,
            lang=lang,
        )
        try:
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(norm_url, download=False)
        except (yt_dlp.utils.YoutubeDLError, PermissionError, OSError) as exc:
            url_lower = norm_url.lower()
            if ".m3u8" in url_lower or is_protected_cdn_url(url_lower):
                try:
                    from .hls import parse_master_playlist
                    variants = parse_master_playlist(norm_url, headers=all_headers)
                    formats = []
                    for v in variants:
                        h = v.get("height")
                        res = v.get("RESOLUTION")
                        bw = int(v.get("BANDWIDTH", 0)) if v.get("BANDWIDTH") else None
                        fmt_id = f"{h}p" if h else (res or "hls")
                        label = f"{h}p" if h else (res or "hls")
                        formats.append({
                            "format_id": fmt_id,
                            "url": v["url"],
                            "resolution": res,
                            "height": h,
                            "bandwidth": bw,
                            "ext": "mp4",
                            "note": "",
                            "label": label,
                        })
                    return {
                        "id": "hls_stream",
                        "title": suggest_filename(norm_url)[:-4] if suggest_filename(norm_url) else "video",
                        "uploader": "",
                        "is_live": False,
                        "formats": formats,
                        "url": norm_url,
                    }
                except Exception:
                    pass
            raise DownloadError(
                f"Failed to fetch formats for {sanitize_url(url)}: {_exception_detail(exc, lang=lang)}"
            ) from exc
        finally:
            if temp_cookie and os.path.isfile(temp_cookie):
                try:
                    os.remove(temp_cookie)
                except OSError:
                    pass

        formats = []
        raw_formats = info.get("formats") or [info]
        has_any_video = any(
            f.get("vcodec") not in {None, "none"} and f.get("protocol") != "mhtml" and f.get("ext") != "mhtml"
            for f in raw_formats
        )
        seen_height_indices = {}
        for f in raw_formats:
            if f.get("protocol") == "mhtml" or f.get("ext") == "mhtml":
                continue
            vcodec = str(f.get("vcodec") or "")
            acodec = str(f.get("acodec") or "")
            if vcodec == "none" and acodec == "none":
                continue
            if has_any_video and vcodec == "none":
                continue

            fmt_id = str(f.get("format_id", ""))
            height = f.get("height")
            width = f.get("width")
            res = f.get("resolution")
            if not res and width and height:
                res = f"{width}x{height}"
            tbr = f.get("tbr") or f.get("vbr")
            bandwidth = int(tbr * 1000) if tbr else None
            ext = f.get("ext", "mp4")
            note = f.get("format_note", "")
            label = f"{height}p" if height else (res or fmt_id or "unknown")
            if note and note != label and not note.startswith(str(height or "")):
                label += f" ({note})"

            vcodec_l = vcodec.lower()
            is_h264 = "avc1" in vcodec_l or "h264" in vcodec_l
            entry = {
                "format_id": fmt_id,
                "url": f.get("url") or norm_url,
                "resolution": res,
                "height": height,
                "bandwidth": bandwidth,
                "ext": ext,
                "note": note,
                "label": label,
                "vcodec": vcodec,
                "acodec": acodec,
            }
            if height:
                if height not in seen_height_indices:
                    seen_height_indices[height] = len(formats)
                    formats.append(entry)
                else:
                    existing_vc = str(formats[seen_height_indices[height]].get("vcodec", "")).lower()
                    if is_h264 and ("avc1" not in existing_vc and "h264" not in existing_vc):
                        formats[seen_height_indices[height]] = entry
            else:
                formats.append(entry)

        is_live = bool(info.get("is_live") or info.get("live_status") == "is_live")
        return {
            "id": info.get("id", ""),
            "title": info.get("title", ""),
            "uploader": info.get("uploader", ""),
            "extractor": info.get("extractor_key") or info.get("extractor") or "",
            "webpage_url": info.get("webpage_url") or norm_url,
            "duration": info.get("duration"),
            "thumbnail": info.get("thumbnail"),
            "is_live": is_live,
            "formats": formats,
            "url": norm_url,
        }

    def get_formats(self, url: str, headers: dict | None = None) -> list[dict]:
        """Extract available formats/qualities for url using yt-dlp."""
        return self.get_info(url, headers=headers)["formats"]

    def _prepare_stream(
        self,
        url: str,
        format_id: str | None,
        headers: dict,
        tmpdir: str,
    ) -> tuple[str, str | None, bool]:
        """Prepare stream URL, format, and VOD status for download.

        If url is an HLS playlist whose segments need client-side token signature
        (&check=...), downloads the selected media playlist, patches segment URLs
        to absolute URLs with tokens, saves to a local .m3u8 in tmpdir, and
        returns (file_url, None, is_vod).

        Otherwise returns (url, format_id, is_vod).
        """
        url_lower = url.lower()
        is_candidate = is_protected_cdn_url(url_lower) or ".m3u8" in url_lower
        if not is_candidate:
            return url, format_id, False

        try:
            from .hls import _fetch_text, parse_master_playlist, select_quality
            text = _fetch_text(url, headers=headers)
        except Exception as exc:
            if is_token_expired_error(exc):
                raise TokenExpiredError(
                    "Срок действия ссылки истек (HTTP 410 Gone). Скопируйте свежую ссылку из плеера"
                ) from exc
            return url, format_id, False

        if not text or "#EXTM3U" not in text:
            return url, format_id, False

        chosen_media_url = url
        media_text = text

        if "#EXT-X-STREAM-INF" in text:
            try:
                variants = parse_master_playlist(url, headers=headers)
                quality_req = (
                    format_id
                    if format_id and format_id not in {"best", "worst"}
                    else (format_id or "best")
                )
                try:
                    selected_variant = select_quality(variants, quality_req)
                except Exception:
                    selected_variant = select_quality(variants, "best")
                chosen_media_url = selected_variant["url"]
                media_text = _fetch_text(chosen_media_url, headers=headers)
            except Exception as e:
                if is_token_expired_error(e):
                    raise TokenExpiredError(
                        "Срок действия ссылки истек (HTTP 410 Gone). Скопируйте свежую ссылку из плеера"
                    ) from e
                logger.warning("Failed to resolve variants for master playlist %s: %s", sanitize_url(url), e)
                return url, format_id, False

        is_vod = ("#EXT-X-ENDLIST" in text) or ("#EXT-X-ENDLIST" in media_text)

        patched_text, modified = patch_media_playlist(media_text, chosen_media_url)
        if not modified:
            if chosen_media_url == url:
                return url, format_id, is_vod
            return chosen_media_url, None, is_vod

        pl_path = os.path.join(tmpdir, "stream.m3u8")
        with open(pl_path, "w", encoding="utf-8") as f:
            f.write(patched_text)

        file_url = "file:///" + os.path.abspath(pl_path).replace("\\", "/")
        return file_url, None, is_vod

    @staticmethod
    def get_cache_dir(output_path: str, url: str, format_id: str | None = None) -> str:
        """Return the persistent cache directory for this download."""
        out_dir = os.path.dirname(output_path)
        stream_slug = extract_stream_slug(url)
        clean_format = (format_id or "best").replace("+", "_").replace("/", "_")
        cache_slug = f"{stream_slug}_{clean_format}"
        return os.path.join(out_dir, ".cache", cache_slug)

    @staticmethod
    def has_cached_data(cache_dir: str) -> bool:
        """Return True if cache_dir exists and contains downloaded media fragments."""
        if not cache_dir or not os.path.isdir(cache_dir):
            return False
        for root, _, files in os.walk(cache_dir):
            for f in files:
                if f.endswith(".part") or f.endswith(".ytdl"):
                    fp = os.path.join(root, f)
                    try:
                        if os.path.getsize(fp) > 0:
                            return True
                    except OSError:
                        pass
        return False

    def remux_partial(self, cache_dir_or_file: str, output_path: str) -> str:
        """Remux existing partial download from a cache dir or file into a playable MP4."""
        if os.path.isfile(cache_dir_or_file):
            partial_media = cache_dir_or_file
        else:
            partial_media = self._find_partial_media_file(cache_dir_or_file)
        if not partial_media:
            raise DownloadError("Не найден скачанный фрагмент или файл для сохранения")

        out_dir = os.path.dirname(output_path)
        if out_dir:
            os.makedirs(out_dir, exist_ok=True)

        self._remux_to_mp4(partial_media, output_path)
        return output_path

    def download(
        self,
        url: str,
        output_path: str,
        format_id: str | None = None,
        headers: dict | None = None,
        cookies: str | None = None,
        cookies_from_browser: str | None = None,
        lang: str = "ru",
        progress_callback: object | None = None,
        cancel_check: object | None = None,
        save_on_cancel: bool | None = None,
        concurrent_fragments: int = 16,
        cache_dir: str | None = None,
        audio_only: bool = False,
        audio_bitrate: str = "192k",
        prefer_extracted_title: bool = False,
        live_from_start: bool = False,
    ) -> str:
        """Download the HLS stream or video at url and save a playable MP4 (or MP3 if audio_only).

        Supports format selection, custom HTTP headers, progress reporting,
        cancellation, high-speed multi-threaded fragment downloads, audio-only MP3 extraction,
        and saving live stream recordings on stop.
        Returns the path to the produced media file.
        """
        norm_url = normalize_url(url)
        out_dir = os.path.dirname(output_path)
        if out_dir:
            os.makedirs(out_dir, exist_ok=True)

        all_headers = default_headers_for_url(norm_url, headers)
        stream_is_live = False
        is_stream_vod = False
        last_percent: float | None = None
        extracted_title: str | None = None

        def _yt_hook(d: dict) -> None:
            nonlocal stream_is_live, last_percent, extracted_title
            info_dict = d.get("info_dict") or {}
            if not extracted_title and info_dict.get("title"):
                extracted_title = str(info_dict.get("title"))
            if is_stream_vod:
                stream_is_live = False
            else:
                if "is_live" in d:
                    stream_is_live = bool(d.get("is_live"))
                elif info_dict.get("is_live") is not None:
                    stream_is_live = bool(info_dict.get("is_live"))
                elif info_dict.get("live_status"):
                    stream_is_live = (info_dict.get("live_status") == "is_live")
                else:
                    stream_is_live = False

            if cancel_check and cancel_check():
                raise yt_dlp.utils.DownloadCancelled("Download cancelled by user")
            status = d.get("status")
            downloaded = d.get("downloaded_bytes") or 0
            total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
            percent = d.get("percent")
            if percent is None and total:
                percent = (downloaded / total * 100.0)
            if percent is None and d.get("fragment_count"):
                frag_idx = d.get("fragment_index") or 0
                frag_total = d.get("fragment_count") or 1
                percent = (frag_idx / frag_total) * 100.0
            if percent is not None:
                last_percent = percent

            if progress_callback:
                progress_callback({
                    "status": status,
                    "downloaded_bytes": downloaded,
                    "total_bytes": total,
                    "percent": percent,
                    "speed": d.get("speed"),
                    "eta": d.get("eta"),
                    "filename": d.get("filename"),
                    "title": extracted_title,
                    "is_live": stream_is_live,
                    "raw": d,
                })

        url_lower = norm_url.lower()
        is_protected_cdn = is_protected_cdn_url(url_lower)
        is_live_candidate = (
            is_live_cam_url(url_lower)
            or is_live_cdn_url(url_lower)
            or bool(save_on_cancel)
        )
        is_hls_candidate = is_protected_cdn or (".m3u8" in url_lower)

        is_persistent = False
        tmpdir_obj = None
        if cache_dir:
            work_dir = cache_dir
            os.makedirs(work_dir, exist_ok=True)
            is_persistent = True
        elif (is_hls_candidate or is_live_candidate) and out_dir:
            cache_fmt = f"mp3_{audio_bitrate}" if audio_only else format_id
            work_dir = self.get_cache_dir(output_path, norm_url, cache_fmt)
            os.makedirs(work_dir, exist_ok=True)
            is_persistent = True
        else:
            tmpdir_obj = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
            work_dir = tmpdir_obj.name
            is_persistent = False

        temp_cookie: str | None = None
        try:
            base = os.path.join(work_dir, "download")
            target_url, target_format, is_stream_vod = self._prepare_stream(
                norm_url, format_id, all_headers, work_dir
            )
            if audio_only:
                if target_format in {"worst", "min"}:
                    format_spec = "worstaudio/worst"
                elif target_format and target_format not in {"best", "max", "mp3", "audio"}:
                    format_spec = f"{target_format}/bestaudio/best"
                else:
                    format_spec = "bestaudio/best"
            elif not target_format or target_format in {"best", "max"}:
                format_spec = (
                    "bestvideo[vcodec^=avc1]+bestaudio[acodec^=mp4a]/"
                    "bestvideo[vcodec^=h264]+bestaudio[acodec^=mp4a]/"
                    "bestvideo[vcodec^=avc1]+bestaudio/"
                    "bestvideo[vcodec^=h264]+bestaudio/"
                    "best[vcodec^=avc1]/best[vcodec^=h264]/"
                    "bestvideo[ext=mp4]+bestaudio[ext=m4a]/"
                    "bestvideo+bestaudio[acodec^=mp4a]/"
                    "bestvideo+bestaudio/best"
                )
            elif target_format in {"worst", "min"}:
                format_spec = "worstvideo+worstaudio/worst"
            else:
                format_spec = (
                    f"{target_format}+bestaudio[acodec^=mp4a]/"
                    f"{target_format}+bestaudio/"
                    f"{target_format}"
                )

            effective_fragments = concurrent_fragments or 16
            if is_protected_cdn:
                # Token-protected HLS CDNs may throttle or drop connections
                # when too many concurrent requests are made on the same session/IP.
                # Respect user choice (1..4 streams), default to 2 (safe & 2x faster than 1).
                # Cap at 4 to prevent CDN IP-blocking.
                user_req = concurrent_fragments or 2
                effective_fragments = max(1, min(user_req, 4))
                logger.info(
                    "Using %d concurrent fragment stream(s) for %s",
                    effective_fragments,
                    sanitize_url(norm_url),
                )

            ffmpeg_tool = _find_tool("ffmpeg")
            ffmpeg_dir = os.path.dirname(os.path.abspath(ffmpeg_tool)) if os.path.isfile(ffmpeg_tool) else None

            is_live_cdn = is_live_cdn_url(norm_url)
            is_yt = _is_youtube_url(norm_url)
            opts = {
                "outtmpl": base,
                "quiet": True,
                "noplaylist": True,
                "retries": 10,
                "fragment_retries": 5,
                "skip_unavailable_fragments": False,
                "socket_timeout": 15,
                "concurrent_fragment_downloads": effective_fragments,
                "buffersize": 1048576,
                "http_chunk_size": 10485760,
                "enable_file_urls": True,
                "format": format_spec,
                "progress_hooks": [_yt_hook],
                "_custom_cancel_check": cancel_check,
            }
            if is_yt:
                opts["js_runtimes"] = {"node": {"path": _find_tool("node")}}
            if live_from_start and not is_live_cam_url(norm_url):
                opts["live_from_start"] = True
            if is_live_cdn:
                opts["external_downloader_args"] = {
                    "ffmpeg_i": [
                        "-http_persistent", "1",
                        "-multiple_requests", "1",
                        "-reconnect", "1",
                        "-reconnect_streamed", "1",
                        "-reconnect_delay_max", "2",
                    ],
                }
            if headers or is_hls_candidate:
                opts["http_headers"] = all_headers
            if is_live_cam_url(norm_url) and not uses_native_impersonate(norm_url):
                try:
                    from yt_dlp.networking.impersonate import ImpersonateTarget
                    opts["impersonate"] = ImpersonateTarget("chrome")
                except Exception:
                    pass
            if not audio_only:
                opts["merge_output_format"] = "mp4"
            if ffmpeg_dir:
                opts["ffmpeg_location"] = ffmpeg_dir

            temp_cookie = self._apply_auth_opts(
                opts,
                cookies=cookies,
                cookies_from_browser=cookies_from_browser,
                is_youtube=_is_youtube_url(norm_url),
                lang=lang,
            )

            try:
                with yt_dlp.YoutubeDL(opts) as ydl:
                    info = ydl.extract_info(target_url, download=True)
            except (yt_dlp.utils.DownloadCancelled, yt_dlp.utils.YoutubeDLError, PermissionError, OSError) as exc:
                cancelled_by_user = isinstance(
                    exc, yt_dlp.utils.DownloadCancelled
                ) or (cancel_check and cancel_check())
                if not cancelled_by_user:
                    if is_token_expired_error(exc):
                        raise TokenExpiredError(
                            f"Срок действия ссылки истек (HTTP 410 Gone). Обновите ссылку для продолжения скачивания",
                            percent=last_percent,
                        ) from exc
                    if save_on_cancel or stream_is_live:
                        gc.collect()
                        time.sleep(0.3)
                        partial_media = self._find_partial_media_file(work_dir)
                        if partial_media:
                            try:
                                if audio_only:
                                    self._convert_to_mp3(partial_media, output_path, bitrate=audio_bitrate)
                                else:
                                    self._remux_to_mp4(partial_media, output_path)
                                if is_persistent:
                                    shutil.rmtree(work_dir, ignore_errors=True)
                                return output_path
                            except Exception as salvage_err:
                                logger.warning(
                                    "Failed to salvage partial live recording %s: %s",
                                    partial_media,
                                    salvage_err,
                                )
                    raise DownloadError(
                        f"Download failed for {sanitize_url(url)}: {_exception_detail(exc, lang=lang)}"
                    ) from exc

                should_save = (
                    save_on_cancel if save_on_cancel is not None else stream_is_live
                )
                if should_save:
                    gc.collect()
                    time.sleep(0.3)
                    partial_media = self._find_partial_media_file(work_dir)
                    if partial_media:
                        try:
                            out_base = os.path.basename(output_path).lower()
                            placeholder_mp3 = {
                                "audio.mp3", "video.mp3", "best.mp3", "max.mp3", "worst.mp3",
                                ".mp3", "mp3.mp3", "128k.mp3", "192k.mp3", "320k.mp3",
                            }
                            placeholder_mp4 = {"video.mp4", "best.mp4", "max.mp4", "worst.mp4", ".mp4"}
                            if extracted_title and (
                                prefer_extracted_title
                                or (audio_only and out_base in placeholder_mp3)
                                or (not audio_only and out_base in placeholder_mp4)
                            ):
                                ext_str = "mp3" if audio_only else "mp4"
                                output_path = os.path.join(out_dir, f"{sanitize_filename(extracted_title)}.{ext_str}")
                            if audio_only:
                                self._convert_to_mp3(partial_media, output_path, bitrate=audio_bitrate)
                            else:
                                self._remux_to_mp4(partial_media, output_path)
                            if is_persistent:
                                shutil.rmtree(work_dir, ignore_errors=True)
                            return output_path
                        except Exception as remux_err:
                            logger.warning(
                                "Failed to remux partial media file %s: %s",
                                partial_media,
                                remux_err,
                            )
                raise DownloadCancelledError("Download cancelled by user") from exc

            downloaded = self._find_downloaded(work_dir, info)
            if downloaded is None:
                raise DownloadError("yt-dlp did not produce a file")

            out_base = os.path.basename(output_path).lower()
            resolved_title = (info.get("title") if isinstance(info, dict) else None) or extracted_title
            if audio_only:
                if resolved_title and (
                    prefer_extracted_title
                    or out_base in {
                        "audio.mp3", "video.mp3", "best.mp3", "max.mp3", "worst.mp3",
                        ".mp3", "mp3.mp3", "128k.mp3", "192k.mp3", "320k.mp3",
                    }
                ):
                    clean_title = sanitize_filename(resolved_title)
                    output_path = os.path.join(out_dir, f"{clean_title}.mp3")
                self._convert_to_mp3(downloaded, output_path, bitrate=audio_bitrate)
            else:
                if resolved_title and (
                    prefer_extracted_title
                    or out_base in {"video.mp4", "best.mp4", "max.mp4", "worst.mp4", ".mp4"}
                ):
                    clean_title = sanitize_filename(resolved_title)
                    output_path = os.path.join(out_dir, f"{clean_title}.mp4")
                self._remux_to_mp4(downloaded, output_path)

            if is_persistent:
                shutil.rmtree(work_dir, ignore_errors=True)
                try:
                    cache_parent = os.path.dirname(work_dir)
                    if os.path.isdir(cache_parent) and not os.listdir(cache_parent):
                        os.rmdir(cache_parent)
                except OSError:
                    pass

            return output_path
        finally:
            if temp_cookie and os.path.isfile(temp_cookie):
                try:
                    os.remove(temp_cookie)
                except OSError:
                    pass
            if tmpdir_obj is not None:
                try:
                    tmpdir_obj.cleanup()
                except Exception:
                    pass

    def _is_media_file(self, fp: str) -> bool:
        """Return True if fp is a media file (ext in _MEDIA_EXTS or no ext)."""
        ext = os.path.splitext(fp)[1].lower()
        return ext in self._MEDIA_EXTS or not ext

    def _is_within(self, path: str, base: str) -> bool:
        """Return True if path is within base after resolving symlinks."""
        path_real = os.path.realpath(path)
        base_real = os.path.realpath(base)
        return path_real.startswith(base_real + os.sep)

    def _find_downloaded(self, base: str, info: dict) -> str | None:
        """Return the path of the final media file produced by yt-dlp.

        Prefer the filepath reported by yt-dlp (info['requested_downloads']).
        Fall back to scanning the directory for a single media file.
        Raise DownloadError if the result is missing or ambiguous.
        """
        candidates = set()
        for entry in info.get("requested_downloads") or []:
            fp = entry.get("filepath")
            if not fp or not os.path.isfile(fp):
                continue
            resolved = os.path.realpath(fp)
            if not self._is_within(resolved, base):
                continue
            if not self._is_media_file(resolved):
                continue
            candidates.add(resolved)
        if len(candidates) == 1:
            return candidates.pop()
        if len(candidates) > 1:
            names = sorted(os.path.basename(c) for c in candidates)
            raise DownloadError(f"Multiple media files reported by yt-dlp: {', '.join(names)}")
        return self._find_media_file(base)

    def _find_media_file(self, base: str) -> str:
        """Scan base for a single media file, excluding temp/metadata/subtitle files.

        Raise DownloadError if the result is missing or ambiguous.
        """
        base_real = os.path.realpath(base)
        if not os.path.isdir(base_real):
            raise DownloadError("Download directory not found")

        media_files = []
        no_ext_files = []
        for name in os.listdir(base_real):
            fp = os.path.join(base_real, name)
            if not os.path.isfile(fp):
                continue
            resolved = os.path.realpath(fp)
            if not self._is_within(resolved, base_real):
                continue
            if not self._is_media_file(resolved):
                continue
            ext = os.path.splitext(name)[1].lower()
            if ext in self._MEDIA_EXTS:
                media_files.append(resolved)
            elif not ext:
                no_ext_files.append(resolved)

        if media_files:
            if len(media_files) == 1:
                return media_files[0]
            names = sorted(os.path.basename(c) for c in media_files)
            raise DownloadError(f"Multiple media files found: {', '.join(names)}")
        if no_ext_files:
            if len(no_ext_files) == 1:
                return no_ext_files[0]
            names = sorted(os.path.basename(c) for c in no_ext_files)
            raise DownloadError(f"Multiple files without extension: {', '.join(names)}")
        raise DownloadError("No media file found")

    def _find_partial_media_file(self, base: str) -> str | None:
        """Find the largest usable partial media file in base directory."""
        base_real = os.path.realpath(base)
        if not os.path.isdir(base_real):
            return None
        candidates = []
        for root, _, files in os.walk(base_real):
            for name in files:
                if (
                    "-Frag" in name
                    or name.endswith(".ytdl")
                    or name.endswith(".m3u8")
                    or name.endswith(".json")
                ):
                    continue
                fp = os.path.join(root, name)
                try:
                    size = os.path.getsize(fp)
                    if size > 10240:
                        candidates.append((size, fp))
                except OSError:
                    continue
        if not candidates:
            return None
        candidates.sort(key=lambda x: x[0], reverse=True)
        return candidates[0][1]

    def _inspect_media_streams(self, path: str) -> tuple[str | None, str | None, int | None, int | None]:
        """Return (video_codec, audio_codec, width, height) of media file using ffprobe."""
        cmd = [
            _find_tool("ffprobe"), "-v", "error",
            "-print_format", "json",
            "-show_streams", path,
        ]
        try:
            res = subprocess.run(
                cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                **_subprocess_no_window_kwargs(),
            )
            data = json.loads(res.stdout)
            streams = data.get("streams", [])
            v = next((s for s in streams if s.get("codec_type") == "video"), None)
            a = next((s for s in streams if s.get("codec_type") == "audio"), None)
            v_codec = v.get("codec_name") if v else None
            a_codec = a.get("codec_name") if a else None
            w = int(v["width"]) if v and v.get("width") else None
            h = int(v["height"]) if v and v.get("height") else None
            return v_codec, a_codec, w, h
        except Exception as e:
            logger.debug("Could not probe streams for %s: %s", path, e)
            return None, None, None, None

    def _inspect_media_codecs(self, path: str) -> tuple[str | None, str | None]:
        """Return (video_codec, audio_codec) of media file using ffprobe."""
        v_codec, a_codec, _, _ = self._inspect_media_streams(path)
        return v_codec, a_codec

    def concat_media_parts(self, parts: list[str], output_path: str) -> str:
        """Concatenate one or more recorded MP4 segments into output_path cleanly.

        Uses FFmpeg stream-copy concat demuxer (zero re-encoding, minimal CPU/RAM)
        when codecs and dimensions match; falls back to normalizing filtergraph concat
        if resolution or codecs changed between reconnects.
        """
        valid = [os.path.abspath(p) for p in parts if p and os.path.isfile(p) and os.path.getsize(p) > 0]
        if not valid:
            raise DownloadError("No recorded segments found to finalize")
        if len(valid) == 1:
            if os.path.abspath(valid[0]) != os.path.abspath(output_path):
                self._remux_to_mp4(valid[0], output_path)
            return output_path

        out_dir = os.path.dirname(output_path)
        if out_dir:
            os.makedirs(out_dir, exist_ok=True)

        metas = [self._inspect_media_streams(p) for p in valid]
        first = metas[0]
        all_h264_compatible = all(
            vc == "h264" and ac in {"aac", "mp3", None} and (w, h) == (first[2], first[3]) and ac == first[1]
            for vc, ac, w, h in metas
        )

        list_fd, list_path = tempfile.mkstemp(prefix="recummy_concat_", suffix=".txt", dir=out_dir or None)
        os.close(list_fd)
        try:
            with open(list_path, "w", encoding="utf-8") as f:
                for p in valid:
                    norm_p = p.replace("\\", "/")
                    safe_p = norm_p.replace("'", "'\\''")
                    f.write(f"file '{safe_p}'\n")

            if all_h264_compatible:
                cmd = [
                    _find_tool("ffmpeg"), "-hide_banner", "-loglevel", "error",
                    "-y",
                    "-f", "concat", "-safe", "0",
                    "-i", list_path,
                    "-c", "copy",
                    "-movflags", "+faststart",
                    output_path,
                ]
            else:
                target_w = first[2] or 1280
                target_h = first[3] or 720
                has_audio = all(m[1] is not None for m in metas)
                inputs: list[str] = []
                filter_parts: list[str] = []
                concat_refs: list[str] = []
                for idx, p in enumerate(valid):
                    inputs.extend(["-i", p])
                    filter_parts.append(
                        f"[{idx}:v]scale={target_w}:{target_h}:force_original_aspect_ratio=decrease,"
                        f"pad={target_w}:{target_h}:(ow-iw)/2:(oh-ih)/2,setsar=1[v{idx}]"
                    )
                    if has_audio:
                        concat_refs.append(f"[v{idx}][{idx}:a]")
                    else:
                        concat_refs.append(f"[v{idx}]")
                v_cnt = len(valid)
                if has_audio:
                    filter_str = ";".join(filter_parts) + f";{''.join(concat_refs)}concat=n={v_cnt}:v=1:a=1[outv][outa]"
                    map_args = ["-map", "[outv]", "-map", "[outa]", "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k"]
                else:
                    filter_str = ";".join(filter_parts) + f";{''.join(concat_refs)}concat=n={v_cnt}:v=1:a=0[outv]"
                    map_args = ["-map", "[outv]", "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p"]
                cmd = [
                    _find_tool("ffmpeg"), "-hide_banner", "-loglevel", "error",
                    "-y",
                    *inputs,
                    "-filter_complex", filter_str,
                    *map_args,
                    "-movflags", "+faststart",
                    output_path,
                ]
            subprocess.run(
                cmd, check=True, stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                **_subprocess_no_window_kwargs(),
            )
            return output_path
        except subprocess.CalledProcessError as exc:
            stderr = exc.stderr.decode(errors="replace").strip()
            raise DownloadError(_tool_error_message("FFmpeg concat", exc.returncode, stderr)) from exc
        except FileNotFoundError:
            raise DownloadError("FFmpeg is not installed or not found on PATH") from None
        finally:
            try:
                os.remove(list_path)
            except OSError:
                pass

    def fix_mp4_compatibility(self, file_path: str) -> str:
        """Ensure an existing MP4 file has universal H.264 video and AAC audio.

        If audio is Opus/Vorbis or video is VP9/AV1, converts them to standard AAC / H.264
        so that Adobe After Effects, Premiere Pro, and Windows Media Player open it with full audio.
        Returns the path to the fixed file.
        """
        if not os.path.isfile(file_path):
            raise DownloadError(f"Файл не найден: {file_path}")

        v_codec, a_codec = self._inspect_media_codecs(file_path)
        needs_audio_fix = a_codec not in {"aac", "mp3"} and a_codec is not None
        needs_video_fix = v_codec not in {"h264"} and v_codec is not None

        if not needs_audio_fix and not needs_video_fix:
            return file_path

        dir_name = os.path.dirname(file_path)
        base_name, ext = os.path.splitext(os.path.basename(file_path))
        temp_out = os.path.join(dir_name, f"{base_name}_temp_fixed{ext}")

        self._remux_to_mp4(file_path, temp_out)

        backup_path = os.path.join(dir_name, f"{base_name}_orig{ext}")
        try:
            if os.path.exists(backup_path):
                os.remove(backup_path)
            os.replace(file_path, backup_path)
            os.replace(temp_out, file_path)
            os.remove(backup_path)
        except Exception:
            if os.path.exists(temp_out):
                return temp_out

        return file_path

    def _remux_to_mp4(self, input_path: str, output_path: str) -> None:
        """Remux or transcode input to a universally compatible MP4 container.

        Ensures universal compatibility with Adobe After Effects, Premiere Pro,
        Windows Media Player, and mobile devices:
        - Video: H.264 (stream copy if already h264; libx264 transcode if hevc/vp9/av1/other)
        - Audio: AAC (stream copy if already aac/mp3; transcode to AAC 192k if opus/vorbis/other)
        """
        v_codec, a_codec = self._inspect_media_codecs(input_path)

        # Video encoding strategy
        if v_codec == "h264":
            v_args = ["-c:v", "copy"]
        elif v_codec is not None:
            # Non-standard or unsupported video codec for Windows Media Player / editors (HEVC, VP9, AV1, etc.)
            v_args = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p"]
        else:
            v_args = []

        # Audio encoding strategy
        if a_codec in {"aac", "mp3"}:
            a_args = ["-c:a", "copy"]
        elif a_codec is not None:
            # Opus / Vorbis / FLAC in MP4 breaks Windows Media Player and After Effects -> convert to AAC
            a_args = ["-c:a", "aac", "-b:a", "192k"]
        else:
            a_args = []

        if not v_args and not a_args:
            codec_args = ["-c", "copy"]
        else:
            codec_args = v_args + a_args

        fflags = ["-fflags", "+genpts"] if v_codec != "h264" else []
        cmd = [
            _find_tool("ffmpeg"), "-hide_banner", "-loglevel", "error",
            "-y",
            *fflags,
            "-avoid_negative_ts", "make_zero",
            "-i", input_path,
            *codec_args,
            "-movflags", "+faststart",
            output_path,
        ]
        try:
            subprocess.run(
                cmd, check=True, stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                **_subprocess_no_window_kwargs(),
            )
        except subprocess.CalledProcessError as exc:
            stderr = exc.stderr.decode(errors="replace").strip()
            raise DownloadError(
                _tool_error_message("FFmpeg remux", exc.returncode, stderr)
            ) from exc
        except FileNotFoundError:
            raise DownloadError("FFmpeg is not installed or not found on PATH") from None


    def _convert_to_mp3(self, input_path: str, output_path: str, bitrate: str = "192k") -> None:
        """Extract or transcode audio from input_path to an MP3 file at output_path."""
        v_codec, a_codec = self._inspect_media_codecs(input_path)
        if v_codec is not None and a_codec is None:
            raise DownloadError("В выбранном потоке отсутствует аудиодорожка")

        if a_codec == "mp3" and v_codec is None:
            audio_args = ["-c:a", "copy"]
        else:
            audio_args = ["-vn", "-c:a", "libmp3lame", "-b:a", bitrate or "192k", "-id3v2_version", "3"]

        cmd = [
            _find_tool("ffmpeg"), "-hide_banner", "-loglevel", "error",
            "-y",
            "-i", input_path,
            *audio_args,
            output_path,
        ]
        try:
            subprocess.run(
                cmd, check=True, stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                **_subprocess_no_window_kwargs(),
            )
        except subprocess.CalledProcessError as exc:
            stderr = exc.stderr.decode(errors="replace").strip()
            raise DownloadError(
                _tool_error_message("FFmpeg MP3", exc.returncode, stderr)
            ) from exc
        except FileNotFoundError:
            raise DownloadError("FFmpeg is not installed or not found on PATH") from None

    def _probe_media(self, path: str) -> dict:
        """Run ffprobe on path and return parsed JSON format/streams dict."""
        cmd = [
            _find_tool("ffprobe"), "-v", "error",
            "-print_format", "json",
            "-show_format", "-show_streams", path,
        ]
        try:
            result = subprocess.run(
                cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                **_subprocess_no_window_kwargs(),
            )
        except subprocess.CalledProcessError as exc:
            stderr = exc.stderr.decode(errors="replace").strip()
            raise DownloadError(
                _tool_error_message("FFprobe", exc.returncode, stderr)
            ) from exc
        except FileNotFoundError:
            raise DownloadError("FFprobe is not installed or not found on PATH") from None
        try:
            return json.loads(result.stdout)
        except json.JSONDecodeError as exc:
            raise DownloadError(
                "Invalid output file: ffprobe output was not valid JSON"
            ) from exc

    def verify_mp4(self, path: str) -> dict:
        """Run ffprobe on path and return a dict of format/stream info.

        Raises DownloadError if the file is not a valid MP4 with both
        video and audio streams.
        """
        data = self._probe_media(path)
        fmt = data.get("format", {})
        streams = data.get("streams", [])
        video = next((s for s in streams if s.get("codec_type") == "video"), None)
        audio = next((s for s in streams if s.get("codec_type") == "audio"), None)
        if video is None or audio is None:
            raise DownloadError("Output has no video or audio stream")
        duration = fmt.get("duration")
        if duration is not None:
            try:
                duration = float(duration)
            except (TypeError, ValueError):
                duration = None
        return {
            "format": fmt.get("format_name"),
            "duration": duration,
            "width": video.get("width"),
            "height": video.get("height"),
            "video_codec": video.get("codec_name"),
            "audio_codec": audio.get("codec_name"),
        }

    def verify_mp3(self, path: str) -> dict:
        """Run ffprobe on path and verify it contains a valid audio stream."""
        data = self._probe_media(path)
        fmt = data.get("format", {})
        streams = data.get("streams", [])
        audio = next((s for s in streams if s.get("codec_type") == "audio"), None)
        if audio is None:
            raise DownloadError("Output has no audio stream")
        duration = fmt.get("duration")
        if duration is not None:
            try:
                duration = float(duration)
            except (TypeError, ValueError):
                duration = None
        return {
            "format": fmt.get("format_name"),
            "duration": duration,
            "audio_codec": audio.get("codec_name"),
            "bit_rate": audio.get("bit_rate") or fmt.get("bit_rate"),
        }
