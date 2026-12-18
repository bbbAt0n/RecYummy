"""URL helpers, source detection, and safe filename generation."""

from __future__ import annotations

import base64
import datetime
import hashlib
import re
from urllib.parse import parse_qs, urlsplit, urlunsplit

_DISPLAY_SCHEMES = {"http", "https"}


def _d(val: str) -> str:
    return base64.b64decode(val.encode("ascii")).decode("utf-8")


_PROTECTED_CDN_HOSTS = tuple(_d(x) for x in ("cmVjdS5tZQ==", "bWVkaWFmcm9udC5uZXQ="))
_LIVE_CAM_HOSTS = tuple(
    _d(x) for x in ("c3RyaXBjaGF0", "Y2hhdHVyYmF0ZQ==", "Ym9uZ2FjYW1z", "Y2Ftc29kYQ==", "Y2FtNA==")
)
_LIVE_CDN_HOSTS = tuple(
    _d(x)
    for x in (
        "c3RyaXBjaGF0",
        "ZG9wcGlvY2Ru",
        "Y2hhdHVyYmF0ZQ==",
        "Ym9uZ2FjYW1z",
        "Y2Ftc29kYQ==",
        "Y2FtNA==",
        "bW1jZG4=",
    )
)
_LIVE_MEDIA_HOSTS = tuple(_d(x) for x in ("ZG9wcGlvY2Ru", "c3RyaXBjaGF0"))
_LLHLS_HOSTS = tuple(_d(x) for x in ("bW1jZG4=",))
_NATIVE_IMPERSONATE_HOSTS = tuple(_d(x) for x in ("Y2hhdHVyYmF0ZQ==",))
_MIRROR_PREFIX = _d("c3RyaXBjaGF0")
_MIRROR_TARGET = _d("aHR0cHM6Ly9zdHJpcGNoYXQuY29t")
_PROTECTED_ORIGIN = _d("aHR0cHM6Ly9yZWN1Lm1l")
_PROTECTED_REFERER = _d("aHR0cHM6Ly9yZWN1Lm1lLw==")
_LIVE_REFERER = _d("aHR0cHM6Ly9zdHJpcGNoYXQuY29tLw==")


def is_protected_cdn_url(url: str) -> bool:
    u = url.lower()
    return any(h in u for h in _PROTECTED_CDN_HOSTS)


def is_live_cam_url(url: str) -> bool:
    u = url.lower()
    return any(h in u for h in _LIVE_CAM_HOSTS)


def is_live_cdn_url(url: str) -> bool:
    u = url.lower()
    return any(h in u for h in _LIVE_CDN_HOSTS)


def is_live_media_url(url: str) -> bool:
    u = url.lower()
    return any(h in u for h in _LIVE_MEDIA_HOSTS)


def is_llhls_live_url(url: str) -> bool:
    """Return True if url points to a low-latency / sliding-window live HLS playlist."""
    u = url.lower()
    return any(h in u for h in _LLHLS_HOSTS) or ("llhls" in u)


def uses_native_impersonate(url: str) -> bool:
    """Return True when yt-dlp's extractor already manages impersonation per request."""
    u = url.lower()
    return any(h in u for h in _NATIVE_IMPERSONATE_HOSTS)


def protected_cdn_headers_base() -> tuple[str, str]:
    return _PROTECTED_ORIGIN, _PROTECTED_REFERER


def live_stream_referer() -> str:
    return _LIVE_REFERER


def sanitize_url(url: str) -> str:
    """Return a display-safe version of an HTTP(S) URL.

    Preserves scheme, hostname (including port) and path; drops query
    parameters and fragment. Non-HTTP(S) URLs (e.g. local file paths)
    are returned unchanged.
    """
    parts = urlsplit(url)
    if parts.scheme not in _DISPLAY_SCHEMES:
        return url
    return urlunsplit((parts.scheme, parts.netloc, parts.path, "", ""))


def normalize_url(url: str) -> str:
    """Normalize stream mirror URLs and redirects to canonical supported URLs."""
    cleaned = url.strip()
    if not cleaned:
        return cleaned

    pattern = rf"^(https?://)?(?:www\.)?{re.escape(_MIRROR_PREFIX)}[a-z0-9\-_]*\.(?:com|org|net|cc|to|io|xxx|pro|online)(.*)$"
    m = re.match(pattern, cleaned, re.IGNORECASE)
    if m:
        path_and_query = m.group(2) or "/"
        return f"{_MIRROR_TARGET}{path_and_query}"

    return cleaned


def detect_source_name(url: str, extractor: str = "") -> str:
    """Detect human-readable platform/source label from URL and optional yt-dlp extractor."""
    u = (url or "").strip().lower()
    if "twitch.tv" in u:
        if "/clip/" in u or "clips.twitch.tv" in u:
            return "Twitch Clip"
        if "/videos/" in u:
            return "Twitch VOD"
        return "Twitch Live"
    if "youtube.com" in u or "youtu.be" in u:
        return "YouTube"
    if "tiktok.com" in u:
        return "TikTok"
    if "x.com/" in u or u.endswith("x.com") or "twitter.com" in u or "t.co/" in u:
        return "X (Twitter)"
    if "instagram.com" in u:
        return "Instagram"
    if "vk.com" in u or "vkvideo.ru" in u or "vk.ru" in u:
        return "VK"
    if "kick.com" in u:
        return "Kick"
    if "reddit.com" in u or "redd.it" in u:
        return "Reddit"
    if "facebook.com" in u or "fb.watch" in u:
        return "Facebook"
    if "rutube.ru" in u:
        return "Rutube"
    if "dailymotion.com" in u or "dai.ly" in u:
        return "Dailymotion"
    if "bilibili.com" in u or "b23.tv" in u:
        return "Bilibili"
    if "soundcloud.com" in u:
        return "SoundCloud"
    if "vimeo.com" in u:
        return "Vimeo"
    if "t.me/" in u or "telegram.me" in u:
        return "Telegram"
    if is_live_cam_url(u):
        return "Live Stream (HLS)"
    if is_protected_cdn_url(u):
        return "Protected Stream (Token HLS)"

    if extractor:
        ext_l = extractor.lower()
        if any(h in ext_l for h in _LIVE_CAM_HOSTS):
            return "Live Stream (HLS)"
        if "youtube" in ext_l:
            return "YouTube"
        if "twitch" in ext_l:
            return "Twitch"
        if "twitter" in ext_l:
            return "X (Twitter)"
        if "tiktok" in ext_l:
            return "TikTok"
        if "instagram" in ext_l:
            return "Instagram"
        if "vk" in ext_l:
            return "VK"
        if "kick" in ext_l:
            return "Kick"
        if "reddit" in ext_l:
            return "Reddit"
        if "vimeo" in ext_l:
            return "Vimeo"
        if "soundcloud" in ext_l:
            return "SoundCloud"
        if "generic" not in ext_l and "html5" not in ext_l:
            clean_ext = re.sub(r"(?:Tab|Watch|User|Channel|Clip|Vod|Stream|IE)$", "", extractor, flags=re.IGNORECASE)
            clean_ext = clean_ext.split(":")[0].strip()
            if clean_ext:
                return clean_ext

    if ".m3u8" in u:
        return "HLS Stream"
    return "Direct Link (HLS / MP4)"


def _clean_token(val: str) -> str:
    return re.sub(r"[^\w\-.]+", "_", val.strip()).strip("._")


def _format_suggested_name(base: str, quality_label: str, clean_ext: str) -> str:
    if quality_label:
        q = _clean_token(quality_label)
        if q:
            return f"{base}_{q}.{clean_ext}"
    return f"{base}.{clean_ext}"


def suggest_filename(url: str, quality_label: str = "", ext: str = "mp4") -> str:
    """Generate a clean, informative filename based on URL path and quality."""
    clean_ext = (ext or "mp4").lstrip(".").lower() or "mp4"
    norm_url = normalize_url(url)
    parts = urlsplit(norm_url)
    path = parts.path

    # Signed VOD/highlight paths: /(vod|hl)/<author>/<datetime>/...
    m = re.search(r"/(?:vod|hl)/([^/]+)/([^/]+)", path)
    if m:
        author = _clean_token(m.group(1))
        dt = _clean_token(m.group(2).replace(",", "_"))
        return _format_suggested_name(f"{author}_{dt}", quality_label, clean_ext)

    domain = parts.netloc.lower()

    # Live broadcast rooms
    if is_live_cam_url(domain):
        segments = [s for s in path.strip("/").split("/") if s and s != "fullvideo"]
        model = segments[0] if segments else "live_stream"
        model_clean = _clean_token(model)
        now_str = datetime.datetime.now().strftime("%Y-%m-%d_%H-%M")
        return _format_suggested_name(f"{model_clean}_live_{now_str}", quality_label, clean_ext)

    # Twitch live / VOD / clip
    if "twitch.tv" in domain:
        segs = [s for s in path.strip("/").split("/") if s]
        if segs:
            if segs[0] == "videos" and len(segs) >= 2:
                return _format_suggested_name(f"twitch_vod_{_clean_token(segs[1])}", quality_label, clean_ext)
            if "clip" in segs or "clips.twitch.tv" in domain:
                return _format_suggested_name(f"twitch_clip_{_clean_token(segs[-1])}", quality_label, clean_ext)
            channel = _clean_token(segs[0]) or "twitch"
            now_str = datetime.datetime.now().strftime("%Y-%m-%d_%H-%M")
            return _format_suggested_name(f"{channel}_live_{now_str}", quality_label, clean_ext)

    # YouTube
    if "youtube.com" in domain or "youtu.be" in domain:
        qs = parse_qs(parts.query)
        vid = qs.get("v", [""])[0]
        if not vid:
            segs = [s for s in path.strip("/").split("/") if s]
            if "youtu.be" in domain and segs:
                vid = segs[0]
            elif len(segs) >= 2 and segs[0] in ("shorts", "live", "embed"):
                vid = segs[1]
        if vid:
            return _format_suggested_name(f"youtube_{_clean_token(vid)}", quality_label, clean_ext)

    # TikTok
    if "tiktok.com" in domain:
        segs = [s for s in path.strip("/").split("/") if s]
        if len(segs) >= 3 and segs[1] == "video":
            user = _clean_token(segs[0].lstrip("@"))
            return _format_suggested_name(f"tiktok_{user}_{_clean_token(segs[2])}", quality_label, clean_ext)

    # X / Twitter
    if "x.com" in domain or "twitter.com" in domain:
        segs = [s for s in path.strip("/").split("/") if s]
        if len(segs) >= 3 and segs[1] == "status":
            user = _clean_token(segs[0])
            return _format_suggested_name(f"x_{user}_{_clean_token(segs[2])}", quality_label, clean_ext)

    # Instagram
    if "instagram.com" in domain:
        segs = [s for s in path.strip("/").split("/") if s]
        if len(segs) >= 2 and segs[0] in ("reel", "reels", "p", "tv"):
            return _format_suggested_name(f"instagram_{_clean_token(segs[1])}", quality_label, clean_ext)

    # VK
    if "vk.com" in domain or "vkvideo.ru" in domain or "vk.ru" in domain:
        segs = [s for s in path.strip("/").split("/") if s]
        if segs:
            return _format_suggested_name(f"vk_{_clean_token(segs[-1])}", quality_label, clean_ext)

    if quality_label:
        q = _clean_token(quality_label)
        return f"{q}.{clean_ext}"
    default_stem = "audio" if clean_ext == "mp3" else "video"
    return f"{default_stem}.{clean_ext}"


def sanitize_filename(name: str) -> str:
    """Return a filesystem-safe filename string without invalid characters."""
    clean = re.sub(r'[\\/*?:"<>|]', "_", name).strip()
    clean = re.sub(r"\s+", " ", clean).strip(" ._")
    if len(clean) > 120:
        clean = clean[:120].strip(" ._")
    return clean or "video"


def extract_stream_slug(url: str) -> str:
    """Extract a stable identifier (slug) for a stream/video across link/token renewals."""
    norm_url = normalize_url(url)
    parts = urlsplit(norm_url)
    path = parts.path

    # 1. Signed VOD/highlight path: /(vod|hl)/<author>/<datetime>/...
    m = re.search(r"/(?:vod|hl)/([^/]+)/([^/]+)", path)
    if m:
        author = re.sub(r"[^\w\-.]+", "_", m.group(1).strip()).strip("._")
        dt = re.sub(r"[^\w\-.]+", "_", m.group(2).replace(",", "_").strip()).strip("._")
        return f"{author}_{dt}"

    domain = parts.netloc.lower()

    # 2. YouTube
    if "youtube.com" in domain or "youtu.be" in domain:
        qs = parse_qs(parts.query)
        v = qs.get("v", [""])[0]
        if v:
            return f"yt_{v}"
        if "youtu.be" in domain:
            seg = parts.path.strip("/").split("/")[0]
            if seg:
                return f"yt_{seg}"

    # 3. Live broadcast rooms
    if is_live_cam_url(domain):
        segments = [s for s in path.strip("/").split("/") if s and s != "fullvideo"]
        model = segments[0] if segments else "live"
        model_clean = re.sub(r"[^\w\-.]+", "_", model).strip("._")
        return f"{model_clean}_live"

    # 4. Twitch
    if "twitch.tv" in domain:
        segs = [s for s in path.strip("/").split("/") if s]
        if segs:
            return re.sub(r"[^\w\-.]+", "_", segs[-1] if segs[0] == "videos" else segs[0]).strip("._") or "twitch"

    # 5. Fallback based on path
    clean_path = re.sub(r"[^\w\-]+", "_", path.strip("/")).strip("_")
    if clean_path:
        return clean_path[:60]
    return hashlib.sha256(norm_url.encode()).hexdigest()[:16]
