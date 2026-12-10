# Single-file Windows build for Rec:yummy; external executables are extracted at runtime by PyInstaller.
import shutil
from PyInstaller.utils.hooks import collect_all

tools = []
for name in ('ffmpeg', 'ffprobe', 'node'):
    path = shutil.which(name)
    if not path:
        raise SystemExit(f'Required build tool not found: {name}')
    tools.append((path, 'tools'))

curl_datas, curl_binaries, curl_hidden = collect_all('curl_cffi')

a = Analysis(
    ['run_app.py'],
    pathex=['src'],
    binaries=tools + curl_binaries,
    datas=[
        ('assets/recyummy_matrix.ico', 'assets'),
        ('assets/recyummy_matrix.png', 'assets'),
        ('assets/recyummy_matrix.svg', 'assets'),
    ] + curl_datas,
    hiddenimports=[
        'video_downloader',
        'video_downloader.gui_readout',
        'video_downloader.gui',
        'video_downloader.cli',
        'video_downloader.downloader',
        'video_downloader.hls',
        'video_downloader.errors',
        'video_downloader.url_utils',
        'yt_dlp_ejs',
    ] + curl_hidden,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    name='RecYummy',
    icon='assets/recyummy_matrix.ico',
    debug=False,
    strip=False,
    upx=False,
    console=False,
)
