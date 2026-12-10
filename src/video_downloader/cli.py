"""Command-line entry point.

Phase 01: accept a user-supplied master .m3u8 URL, discover and display
quality variants, select a quality, and download to a playable MP4.
"""

import argparse
import os
import sys

from . import downloader, hls
from .errors import VideoDownloaderError
from .url_utils import sanitize_url, suggest_filename


def _describe(v: dict) -> str:
    """Human-readable label for a variant."""
    height = v.get("height")
    res = v.get("RESOLUTION")
    if height is not None:
        return f"{height}p"
    if res:
        return res
    return "unknown"


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="video_downloader",
        description="Download an HLS stream and save a playable MP4.",
    )
    parser.add_argument(
        "master_url",
        nargs="?",
        default=None,
        help="Master .m3u8 URL",
    )
    parser.add_argument(
        "quality",
        nargs="?",
        default=None,
        help="Quality to select (e.g. 720p, 360p, best, worst, or an index). "
             "If omitted, qualities are listed and you are prompted.",
    )
    parser.add_argument(
        "-o", "--output",
        default="downloads",
        help="Output directory (default: downloads)",
    )
    parser.add_argument(
        "--referer",
        default=None,
        help="Custom Referer header (auto-detected for supported CDN domains)",
    )
    parser.add_argument(
        "--mp3",
        action="store_true",
        help="Download audio only and convert to MP3",
    )
    parser.add_argument(
        "--audio-bitrate",
        default="192k",
        help="MP3 bitrate when --mp3 is used (default: 192k)",
    )
    parser.add_argument(
        "--gui",
        action="store_true",
        help="Launch graphical desktop interface",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    """Run the CLI or launch GUI. Returns the process exit code."""
    args = _build_parser().parse_args(argv)
    if args.gui or not args.master_url:
        from .gui_readout import run_readout_gui
        return run_readout_gui()

    master_url = args.master_url
    quality = args.quality
    output_dir = args.output
    custom_headers = {"Referer": args.referer} if args.referer else None
    audio_only = bool(args.mp3)
    ext = "mp3" if audio_only else "mp4"

    target_url = master_url
    quality_label = quality or "best"
    if not audio_only or ".m3u8" in master_url.lower():
        try:
            variants = hls.parse_master_playlist(master_url, headers=custom_headers)
        except VideoDownloaderError as exc:
            if not audio_only:
                print(f"Error: {exc}", file=sys.stderr)
                return 1
            variants = []

        if variants:
            if quality is None and not audio_only:
                print("Available qualities:")
                for i, v in enumerate(variants):
                    bw = v.get("BANDWIDTH")
                    codecs = v.get("CODECS")
                    suffix = ""
                    if bw:
                        suffix += f"  ({bw} bps)"
                    if codecs:
                        suffix += f"  {codecs}"
                    print(f"  [{i}] {_describe(v)}{suffix}")
                try:
                    choice = input("Select a quality (number, 'best', or 'worst'): ").strip()
                except (EOFError, KeyboardInterrupt):
                    print("No selection provided.", file=sys.stderr)
                    return 1
                quality = choice

            try:
                variant = hls.select_quality(variants, quality or "best")
            except VideoDownloaderError as exc:
                print(f"Error: {exc}", file=sys.stderr)
                return 1
            target_url = variant["url"]
            quality_label = _describe(variant)

    filename = suggest_filename(master_url, "" if audio_only else quality_label, ext=ext)
    output_path = os.path.join(output_dir, filename)
    print(f"Downloading {sanitize_url(target_url)} ...")

    def _on_progress(p: dict) -> None:
        if p.get("status") == "downloading":
            pct = p.get("percent")
            pct_str = f"{pct:.1f}%" if pct is not None else ""
            spd = p.get("speed")
            spd_str = f"({spd / 1024 / 1024:.2f} MB/s)" if spd else ""
            print(f"\rDownloading: {pct_str} {spd_str}".strip(), end="", flush=True)

    try:
        saved_path = downloader.Downloader().download(
            target_url,
            output_path,
            headers=custom_headers,
            progress_callback=_on_progress,
            audio_only=audio_only,
            audio_bitrate=args.audio_bitrate,
        )
        print()
    except VideoDownloaderError as exc:
        print(f"\nError: {exc}", file=sys.stderr)
        return 1

    try:
        dl = downloader.Downloader()
        info = dl.verify_mp3(saved_path) if audio_only else dl.verify_mp4(saved_path)
    except VideoDownloaderError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    print(f"Saved: {saved_path}")
    if audio_only:
        print(
            f"  format={info['format']} duration={info['duration']}s "
            f"audio={info['audio_codec']} bitrate={info['bit_rate']}"
        )
    else:
        print(
            f"  format={info['format']} duration={info['duration']}s "
            f"video={info['width']}x{info['height']} ({info['video_codec']}) "
            f"audio={info['audio_codec']}"
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
