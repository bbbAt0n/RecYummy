"""Standalone launcher entrypoint."""

import os
import sys

# Ensure src is in sys.path
src_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "src")
if os.path.isdir(src_dir) and src_dir not in sys.path:
    sys.path.insert(0, src_dir)

from video_downloader.cli import main

if __name__ == "__main__":
    sys.exit(main())
