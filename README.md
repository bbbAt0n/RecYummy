# Rec:yummy

Desktop application and CLI tool for Windows to download videos, extract MP3 audio, and record live streams.

[English](#english) | [Русский](#русский)

---

<a name="english"></a>
## English

### What It Does

- **Auto-detect & preview:** Paste a link — the app identifies the source, fetches title, duration, thumbnail, and quality options before enabling download so filenames stay accurate.
- **Ready-to-play MP4 (`H.264 + AAC`):** Automatically chooses H.264 + AAC streams or converts `HEVC`, `VP9`, `AV1`, and `Opus` via FFmpeg so files open smoothly in Windows Media Player, After Effects, and Premiere Pro.
- **MP3 extraction:** One-click switch to audio-only mode (`128`, `192`, or `320 kbps`).
- **Live stream recording:**
  - **Watch offline channels:** Queue offline streams with **Watch Live** — checks status every ~45s and starts recording automatically once online.
  - **Auto-reconnect:** Keeps recording across temporary stream drops and stitches parts into a single `.mp4` when you click **Finish & Save**.
  - **Record from start (`--live-from-start`):** Available directly on the stream card for supported live broadcasts (`YouTube`, `Twitch`), plus ad-free Twitch stream start.
- **Concurrent queue & history:** Multiple downloads/recordings run in parallel in the background (with no console popups). History persists across restarts with **Open**, **In folder**, missing-file status, and per-item removal.
- **Built-in updates & cookies:** Checks GitHub Releases for new app versions, lets you update `yt-dlp` inside Settings, and supports `cookies.txt` or `--cookies-from-browser`.

### Download & Run

#### Windows Executable (Recommended)
Grab **`RecYummy.exe`** from [Releases](https://github.com/bbbAt0n/RecYummy/releases) and launch it. `FFmpeg`, `FFprobe`, `Node.js`, and all Python dependencies are already bundled inside.

#### From Source (Python 3.11+)
Requires `ffmpeg`, `ffprobe`, and `node` in `PATH`.

```powershell
python -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt
.\.venv\Scripts\python run_app.py
```

Or double-click `Run-GUI.cmd`.

### CLI Usage

```powershell
.\.venv\Scripts\python -m video_downloader <url> [quality] [-o output_dir] [--referer REFERER] [--mp3] [--audio-bitrate 192k]
```

Examples:
```powershell
.\.venv\Scripts\python -m video_downloader https://example.com/master.m3u8 720p -o downloads
.\.venv\Scripts\python -m video_downloader https://youtu.be/VIDEO_ID --mp3 --audio-bitrate 320k
```

### Tests & Build

```powershell
.\.venv\Scripts\pytest -v
```

Build a standalone `release-single\RecYummy.exe`:
```powershell
.\.venv\Scripts\pip install pyinstaller
.\Build-RecYummy.cmd
```

---

<a name="русский"></a>
## Русский

### Возможности

- **Автоанализ ссылки и превью:** Вставьте ссылку — приложение само определит ресурс, подтянет название, длительность, обложку и список качеств (кнопка скачивания открывается после анализа, чтобы файлы не сохранялись под случайными именами).
- **Совместимый MP4 (`H.264 + AAC`):** Предпочитает нативные `H.264 + AAC` потоки и перекодирует `HEVC`, `VP9`, `AV1` и `Opus` через FFmpeg, чтобы видео без проблем открывались в Медиаплеере Windows, After Effects и Premiere Pro.
- **Аудио в MP3:** Переключение в режим `Аудио MP3` (`128`, `192` или `320 kbps`) в один клик.
- **Запись прямых эфиров:**
  - **Ожидание эфира:** Оффлайн-каналы можно поставить в очередь кнопкой **Ждать эфир** — проверка идёт раз в ~45 секунд с минимальной нагрузкой, запись стартует сама при выходе в онлайн.
  - **Непрерывная запись:** При временном обрыве или паузе эфира задача ждёт возврата и в конце склеивает части в один `.mp4` по нажатию **Завершить и сохранить**.
  - **С начала эфира (`--live-from-start`):** Переключатель на карточке для поддерживаемых трансляций (`YouTube`, `Twitch`), а также старт Twitch без рекламной заглушки.
- **Очередь, история и фоновая работа:** Параллельные загрузки и записи без всплывающих окон консоли. История сохраняется между перезапусками (с кнопками **Открыть**, **В папке**, отметкой удалённых файлов и точечным удалением).
- **Обновления и Cookies:** Проверка обновлений с GitHub Releases, кнопка обновления `yt-dlp` в Настройках, поддержка `cookies.txt` и `--cookies-from-browser`.

### Установка и запуск

#### Готовый `.exe` для Windows (рекомендуется)
Скачайте **`RecYummy.exe`** со страницы [Releases](https://github.com/bbbAt0n/RecYummy/releases) и запустите — `FFmpeg`, `FFprobe`, `Node.js` и все библиотеки уже внутри.

#### Запуск из исходников (Python 3.11+)
`ffmpeg`, `ffprobe` и `node` должны быть в `PATH`.

```powershell
python -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt
.\.venv\Scripts\python run_app.py
```

Либо просто запустите `Run-GUI.cmd`.

### CLI

```powershell
.\.venv\Scripts\python -m video_downloader <url> [quality] [-o output_dir] [--referer REFERER] [--mp3] [--audio-bitrate 192k]
```

### Тесты и сборка `.exe`

```powershell
.\.venv\Scripts\pytest -v
```

Сборка `release-single\RecYummy.exe`:
```powershell
.\.venv\Scripts\pip install pyinstaller
.\Build-RecYummy.cmd
```

---

### License & Third-Party Notice

Licensed under the [MIT License](LICENSE).  
Use this software only for media you own or have permission to download.  
Standalone releases bundle `FFmpeg` / `FFprobe` (LGPL v2.1+ / GPL v2+), `yt-dlp` (The Unlicense), `Node.js` (MIT), and `curl_cffi` (MIT).
