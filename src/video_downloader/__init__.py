"""Rec:yummy (video_downloader) package."""

import os
import sys

__version__ = "0.1.0"
GITHUB_REPO = "bbbAt0n/RecYummy"

ENGINE_OVERRIDE_DIR = os.path.join(os.path.expanduser("~"), ".recyummy", "engine")
if os.path.isdir(os.path.join(ENGINE_OVERRIDE_DIR, "yt_dlp")) and ENGINE_OVERRIDE_DIR not in sys.path:
    sys.path.insert(0, ENGINE_OVERRIDE_DIR)
