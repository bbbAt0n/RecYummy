"""HLS playlist parsing.

Phase 01: parse a master .m3u8 playlist, discover quality variants, and
select a quality.
"""

import os
import re
from urllib.parse import parse_qs, urlencode, urljoin, urlsplit, urlunsplit
from urllib.request import Request, urlopen

from .errors import PlaylistError, QualityNotFoundError
from .url_utils import is_protected_cdn_url, protected_cdn_headers_base, sanitize_url

_ATTR_RE = re.compile(r"([A-Z][A-Z0-9-]*)=(\"[^\"]*\"|[^,]*)")


def _exception_detail(exc: Exception) -> str:
    """User-safe detail for an exception.

    Keeps useful info (HTTP status or exception type) without exposing
    credentials or signed query parameters.
    """
    code = getattr(exc, "code", None)
    if code is not None:
        return f"HTTP {code}"
    return type(exc).__name__


def _fetch_text(url: str, headers: dict | None = None) -> str:
    """Fetch the text of a playlist from a URL or a local file path."""
    if url.startswith("http://") or url.startswith("https://"):
        req_headers = {}
        if is_protected_cdn_url(url):
            cdn_origin, cdn_referer = protected_cdn_headers_base()
            req_headers = {
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/155.0.0.0 Safari/537.36",
                "Accept": "*/*",
                "Accept-Language": "en-US,en;q=0.9,ru;q=0.8",
                "Sec-Fetch-Dest": "empty",
                "Sec-Fetch-Mode": "cors",
                "Sec-Fetch-Site": "cross-site",
                "Origin": cdn_origin,
                "Referer": cdn_referer,
            }
        if headers:
            req_headers.update(headers)
        try:
            target = Request(url, headers=req_headers) if req_headers else url
            with urlopen(target, timeout=15) as response:
                return response.read().decode("utf-8", errors="replace")
        except Exception as exc:
            raise PlaylistError(f"Could not fetch playlist from {sanitize_url(url)}: {_exception_detail(exc)}") from exc
    try:
        with open(url, "r", encoding="utf-8") as f:
            return f.read()
    except Exception as exc:
        raise PlaylistError(f"Could not read playlist from {sanitize_url(url)}: {_exception_detail(exc)}") from exc



def _parse_attributes(tag: str) -> dict:
    """Parse a comma-separated attribute list into a dict."""
    attrs = {}
    for key, value in _ATTR_RE.findall(tag):
        attrs[key] = value.strip().strip('"')
    return attrs


def _height_from_resolution(resolution: str | None) -> int | None:
    """Return the height from a 'WxH' resolution string, or None."""
    if not resolution:
        return None
    parts = resolution.split("x")
    if len(parts) == 2:
        try:
            return int(parts[1])
        except ValueError:
            return None
    return None


def join_hls_url(base_url: str, relative_url: str) -> str:
    """Join base_url and relative_url, preserving and merging query parameters from base_url.

    Ensures that signed query tokens (such as request_id, uid, expires)
    are retained on child playlist URLs resolved from a master playlist.
    """
    joined = urljoin(base_url, relative_url)
    base_parsed = urlsplit(base_url)
    if not base_parsed.query:
        return joined
    joined_parsed = urlsplit(joined)
    # If joined URL points to a different host, do not force base query params
    if joined_parsed.netloc and base_parsed.netloc and joined_parsed.netloc != base_parsed.netloc:
        return joined
    base_qs = parse_qs(base_parsed.query)
    joined_qs = parse_qs(joined_parsed.query)
    merged_qs = dict(base_qs)
    merged_qs.update(joined_qs)
    new_query = urlencode(merged_qs, doseq=True) if merged_qs else joined_parsed.query
    return urlunsplit((
        joined_parsed.scheme,
        joined_parsed.netloc,
        joined_parsed.path,
        new_query,
        joined_parsed.fragment,
    ))


def parse_master_playlist(url: str, headers: dict | None = None) -> list[dict]:
    """Parse a master playlist and return a list of quality variants.

    Each variant is a dict with keys:
    - url: media playlist URL
    - resolution: 'WxH' string or None
    - height: int or None
    - bandwidth: int or None
    - codecs: str or None
    - media_type: str or None
    """
    text = _fetch_text(url, headers=headers)
    variants = []
    attrs = {}
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line.startswith("#EXT-X-STREAM-INF"):
            attrs = _parse_attributes(line[len("#EXT-X-STREAM-INF"):])
        elif line.startswith("#"):
            continue
        elif attrs:
            attrs["url"] = join_hls_url(url, line)
            attrs["height"] = _height_from_resolution(attrs.get("RESOLUTION"))
            variants.append(attrs)
            attrs = {}
    if not variants:
        raise PlaylistError(f"Master playlist at {sanitize_url(url)} contains no media streams")
    return variants


def _describe(v: dict) -> str:
    """Human-readable label for a variant."""
    height = v.get("height")
    res = v.get("RESOLUTION")
    if height is not None:
        return f"{height}p"
    if res:
        return res
    return "unknown"


def _bandwidth(v: dict) -> int:
    """Return the variant's BANDWIDTH as an int, or 0 if absent/invalid."""
    raw = v.get("BANDWIDTH")
    try:
        return int(raw)
    except (TypeError, ValueError):
        return 0


def select_quality(variants: list[dict], quality: str) -> dict:
    """Select a variant matching the requested quality.

    quality may be:
    - a height, e.g. '720p' or '720'
    - 'best' or 'worst'
    - a zero-based index, e.g. '0'
    """
    if not variants:
        raise QualityNotFoundError("No quality variants available")
    q = quality.strip()
    if not q:
        raise QualityNotFoundError("Empty quality selection")
    q_lower = q.lower()
    if q_lower in ("best", "max"):
        return max(variants, key=lambda v: (v.get("height") or 0, _bandwidth(v)))
    if q_lower in ("worst", "min"):
        return min(variants, key=lambda v: (v.get("height") or 0, _bandwidth(v)))
    # Match URL filename (e.g. 'max.m3u8' or '240p.m3u8')
    for v in variants:
        u = v.get("url", "").lower()
        if f"/{q_lower}.m3u8" in u or f"{q_lower}.m3u8" in u:
            return v
    # Height selection (e.g. '720p' or '720'): match a variant whose height equals the number.
    m = re.match(r"^(\d+)(p)?$", q_lower)
    if m:
        height = int(m.group(1))
        for v in variants:
            if v.get("height") == height:
                return v
    # Index selection (plain integer, e.g. '0').
    if q.isdigit():
        idx = int(q)
        if 0 <= idx < len(variants):
            return variants[idx]
    # Fallback: match by resolution string.
    for v in variants:
        res = (v.get("RESOLUTION") or "").lower()
        if res == q_lower:
            return v
    raise QualityNotFoundError(
        f"Quality {quality!r} not available. Available: "
        + ", ".join(_describe(v) for v in variants)
    )
