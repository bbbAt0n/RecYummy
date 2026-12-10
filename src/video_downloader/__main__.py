"""Entry point for `python -m video_downloader`."""

import sys

try:
    from .cli import main
except ImportError:
    from video_downloader.cli import main

if __name__ == "__main__":
    sys.exit(main())
