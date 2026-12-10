"""Graphical User Interface for Recummy (Video Downloader).

Designed in accordance with Industrial Terminal Minimalism (ITM):
- Exact mockup implementation: Ingest Capsule, Detected Video Card, and Live Task Queue.
- Color palette: Matte Graphite, Elevated Cards, Warm Gold accent (#D4A359), and Signal Red/Green.
- Pure typographic clarity with zero emojis (crisp technical markers).
- Bilingual: Full runtime switching between Russian and English (NO hybrid slash duplication!).
- In-window Settings configuration.
- Responsive card queue with filters: All · Active · History.
"""

import json
import os
import random
import shutil
import subprocess
import sys
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk
from typing import Any

from . import __version__
from .downloader import (
    Downloader,
    check_app_update,
    default_headers_for_url,
    download_and_apply_app_update,
    get_ytdlp_version,
    update_ytdlp_engine,
)
from .errors import DownloadCancelledError, TokenExpiredError, VideoDownloaderError
from .url_utils import (
    detect_source_name,
    extract_stream_slug,
    is_live_cam_url,
    is_protected_cdn_url,
    sanitize_filename,
    sanitize_url,
    suggest_filename,
)

CONFIG_FILE = os.path.expanduser("~/.video_downloader_config.json")

# Palettes adhering to Industrial Terminal Minimalism tokens
PALETTES = {
    "dark": {
        "canvas": "#161716",
        "surface": "#1F211F",
        "surface_elevated": "#292C28",
        "input_bg": "#101110",
        "text": "#F5F5F0",
        "text_subtle": "#B0B4AC",
        "accent": "#C99A56",
        "accent_text": "#C99A56",
        "accent_hover": "#DEB06E",
        "on_accent": "#141513",
        "border": "#313530",
        "border_subtle": "#252824",
        "danger": "#E05252",
        "danger_border": "#7A2E2E",
        "danger_hover": "#F06A6A",
        "success": "#44B86A",
        "trough": "#292C28",
        "film_box": "#181A18",
    },
    "light": {
        "canvas": "#F4F1EA",
        "surface": "#ECE8DE",
        "surface_elevated": "#E0DBD0",
        "input_bg": "#FFFFFF",
        "text": "#1A1B19",
        "text_subtle": "#565B54",
        "accent": "#A3753E",
        "accent_text": "#805828",
        "accent_hover": "#BF8E54",
        "on_accent": "#171714",
        "border": "#B9B3A7",
        "border_subtle": "#DDD8CC",
        "danger": "#C93838",
        "danger_border": "#E28B8B",
        "danger_hover": "#D84949",
        "success": "#2D8A4E",
        "trough": "#E0DBD0",
        "film_box": "#E4DFC2",
    },
}

TRANSLATIONS: dict[str, dict[str, str]] = {
    "ru": {
        "app_title": "Recummy",
        "header_title": "RECUMMY",
        "header_subtitle": "/ ЗАХВАТ МЕДИА",
        "nav_workbench": "Пульт",
        "nav_settings": "Настройки",
        "sec_new_download": "НОВАЯ ЗАГРУЗКА",
        "url_placeholder": "Вставьте ссылку на видео или трансляцию",
        "card_default_title": "Название найденного видео",
        "card_default_meta": "YouTube · 24:18 · MP4",
        "mode_video_btn": "Видео MP4",
        "mode_audio_btn": "Аудио MP3",
        "field_quality_short": "Качество",
        "field_bitrate_short": "Битрейт",
        "field_quality": "КАЧЕСТВО",
        "field_url": "URL ПОТОКА",
        "field_source": "ИСТОЧНИК",
        "field_threads": "ПОТОКИ ЗАГРУЗКИ",
        "field_filename": "ИМЯ ФАЙЛА",
        "field_folder": "ПАПКА СОХРАНЕНИЯ",
        "analyze_btn": "Анализ",
        "analyzing_btn": "Анализ...",
        "browse_btn": "Обзор...",
        "clear_btn": "Очистить",
        "clip_chk": "Автоперехват ссылок из буфера обмена",
        "open_folder_btn": "Папка загрузок",
        "download_btn": "Скачать ⤓",
        "download_mp3_btn": "Скачать MP3 ⤓",
        "record_btn": "Запись эфира ●",
        "watch_live_btn": "Ждать эфир ●",
        "card_live_from_start": "С начала эфира",
        "waiting_badge": "ОЖИДАНИЕ",
        "waiting_live_lbl": "Ожидание эфира",
        "waiting_live_meta": "Ожидание онлайн · проверка каждые 45с",
        "file_deleted_lbl": "Файл удалён",
        "cancel_btn": "Отмена ✕",
        "finish_save_btn": "Завершить и сохранить",
        "converting_mp3_lbl": "Конвертация в MP3",
        # Queue section
        "sec_queue": "Очередь задач",
        "deck2_title": "ОЧЕРЕДЬ ЗАДАЧ",
        "filter_all": "Все",
        "filter_active": "Активные",
        "filter_history": "История",
        "btn_clear_history": "Очистить",
        "queue_empty": "Очередь пуста · Вставьте ссылку выше",
        "rec_badge": "● REC",
        "recording_lbl": "Запись",
        "downloading_lbl": "Скачивание",
        "finished_lbl": "Готово",
        "left_lbl": "осталось",
        "dest_prefix": "Сохранение:",
        "footer_active_fmt": "{count} активные задачи",
        "footer_speed_fmt": "{speed:.2f} МБ/с",
        "btn_open": "Открыть",
        # Task manager columns
        "col_id": "#",
        "col_name": "Файл / Поток",
        "col_source": "Источник",
        "col_quality": "Качество",
        "col_progress": "Прогресс",
        "col_speed": "Скорость",
        "col_status": "Статус",
        # Task toolbar (minimalist & grouped)
        "task_cancel_btn": "Остановить",
        "task_refresh_btn": "Обновить ссылку",
        "task_save_partial_btn": "Сохранить часть",
        "task_fix_compat_btn": "Для After Effects",
        "task_open_file_btn": "Файл",
        "task_open_folder_btn": "Папка",
        "task_remove_btn": "Удалить",
        "task_clear_btn": "Очистить все",
        # Integrated Settings View
        "settings_view_title": "ПАРАМЕТРЫ ПРИЛОЖЕНИЯ И КОНФИГУРАЦИЯ",
        "settings_sec_general": "ЯЗЫК И ТЕМА ОФОРМЛЕНИЯ",
        "settings_sec_storage": "ХРАНИЛИЩЕ И АВТОМАТИЗАЦИЯ",
        "settings_sec_network": "СЕТЬ И АУТЕНТИФИКАЦИЯ",
        "settings_sec_engine": "РЕКОМЕНДАЦИИ ПОТОКОВ CDN",
        "setting_lang": "Язык интерфейса:",
        "setting_theme": "Тема оформления:",
        "setting_theme_dark": "Темная (Industrial Graphite)",
        "setting_theme_light": "Светлая (Warm Paper)",
        "setting_folder": "Папка для сохранения по умолчанию:",
        "setting_clipboard": "Автоматически перехватывать видеопотоки из буфера обмена",
        "setting_live_from_start": "Записывать трансляции с самого начала (--live-from-start)",
        "setting_cookies": "Файл Cookies (cookies.txt):",
        "setting_cookies_hint": "Используется для обхода защиты от ботов на YouTube и скачивания приватных видео.",
        "setting_cookie_browser": "Cookies из браузера:",
        "setting_cookie_browser_hint": "Автоматически подставлять сессию браузера (если не указан cookies.txt). Для Chrome/Brave при ошибке DPAPI используйте Firefox или cookies.txt.",
        "cookie_browser_none": "Не использовать",
        "setting_referer": "Пользовательский заголовок Referer:",
        "setting_referer_hint": "Для поддерживаемых CDN подставляется автоматически.",
        "setting_threads_recume": "• Защищённые потоки (Token HLS): 2–3 потока (щадящий режим)",
        "setting_threads_yt": "• YouTube: 16 потоков (максимальная скорость DASH 4K)",
        "setting_threads_live": "• Прямые эфиры (Live HLS / Twitch): 1 поток (захват без потерь)",
        "setting_engine_version": "Движок yt-dlp: {ver}",
        "btn_update_engine": "Обновить движок",
        "engine_updating": "Обновление yt-dlp...",
        "engine_up_to_date": "Актуальная версия: {ver}",
        "engine_updated_restart": "Обновлено до {ver} (перезапустите программу)",
        "engine_update_err": "Ошибка обновления: {err}",
        "setting_app_version": "Версия Rec:yummy: v{ver}",
        "btn_check_app_update": "Проверить обновления",
        "btn_apply_app_update": "Обновить до v{ver}",
        "app_checking_update": "Проверка обновлений...",
        "app_up_to_date": "Актуальная версия: v{ver}",
        "app_update_downloading": "Загрузка v{ver}...",
        "app_update_err": "Ошибка проверки: {err}",
        "settings_save": "Применить и вернуться",
        "settings_cancel": "Закрыть",
        # Prompts & messages
        "url_empty_warn": "Пожалуйста, введите ссылку на видео.",
        "folder_empty_warn": "Выберите папку для сохранения.",
        "folder_not_exist_warn": "Папка не существует",
        "task_already_running": "Задача #{task_id} для этого видео уже выполняется.",
        "status_idle": "Вставьте ссылку на видео или трансляцию",
        "status_analyzing": "Анализ доступных качеств потока...",
        "status_live_found": "Прямой эфир (Live)! Доступных качеств: {count}. Нажмите «Запись эфира».",
        "status_vod_found": "Найдено качеств: {count}. Выберите качество и нажмите «Скачать».",
        "status_clip_captured": "[CLIPBOARD] Ссылка перехвачена из буфера! Запуск задачи #{task_id}...",
        "summary_fmt": "АКТИВНЫХ: {active}  |  ЗАВЕРШЕНО: {finished}  |  СКОРОСТЬ: {speed:.2f} MB/s",
        # Context Menu
        "menu_paste": "Вставить",
        "menu_copy": "Копировать",
        "menu_cut": "Вырезать",
        "menu_select_all": "Выделить всё",
        "menu_refresh_link": "Обновить ссылку и продолжить",
        "menu_save_partial": "Сохранить скачанное в MP4",
        "menu_fix_compat": "Исправить для After Effects / Windows",
        "menu_open_file": "Открыть файл",
        "menu_open_folder": "Открыть папку",
        "menu_cancel": "Остановить задачу",
        "menu_delete": "Удалить",
        "hint_preset_live": "[INFO] Режим: Прямой эфир. В списке задач можно остановить в любой момент и сохранить MP4.",
        "hint_preset_youtube": "[INFO] Режим: Скачивание с YouTube на высокой скорости.",
        "hint_preset_recume": "[INFO] Защищённый поток: оптимально 2–3 потока.",
        "hint_live_finish": "Нажмите «Завершить и сохранить» для остановки и экспорта в MP4",
        "status_dl_frags": "Скачивание фрагментов...",
        "status_muxing": "Склейка фрагментов и конвертация в MP4...",
        "status_muxing_wait": "Пожалуйста, подождите, идет упаковка через FFmpeg...",
        "msg_vod_saved": "Видео успешно скачано!\n\nФайл: {filename}",
        "msg_live_saved": "Прямой эфир успешно записан и сохранен!\n\nФайл: {filename}",
        "msg_user_cancel": "Операция отменена пользователем.",
        "msg_temp_clean": "Временные файлы удалены.",
        "msg_error_occurred": "Ошибка при выполнении операции.",
        "err_fetch_qualities": "Не удалось получить качества: {err}",
        "msg_saved_status": "Успешно сохранено: {filename}",
        "msg_task_started": "Задача #{task_id}: Запуск...",
        "msg_finalizing": "Завершение записи и сохранение в MP4...",
        "msg_ffmpeg_wait": "Пожалуйста, подождите, FFmpeg финализирует файл...",
        "msg_cancelling": "Отмена скачивания...",
        "msg_cleaning": "Очистка временных файлов...",
        "msg_exit_confirm": "Выполняются активные задачи ({count}). Прервать и выйти?",
    },
    "en": {
        "app_title": "Recummy",
        "header_title": "RECUMMY",
        "header_subtitle": "/ MEDIA CAPTURE",
        "nav_workbench": "Workbench",
        "nav_settings": "Settings",
        "sec_new_download": "NEW DOWNLOAD",
        "url_placeholder": "Paste video or stream URL",
        "card_default_title": "Detected Video Title",
        "card_default_meta": "YouTube · 24:18 · MP4",
        "mode_video_btn": "Video MP4",
        "mode_audio_btn": "Audio MP3",
        "field_quality_short": "Quality",
        "field_bitrate_short": "Bitrate",
        "field_quality": "QUALITY",
        "field_url": "STREAM URL",
        "field_source": "SOURCE",
        "field_threads": "CONCURRENCY THREADS",
        "field_filename": "FILENAME",
        "field_folder": "OUTPUT FOLDER",
        "analyze_btn": "Analyze",
        "analyzing_btn": "Analyzing...",
        "browse_btn": "Browse...",
        "clear_btn": "Clear",
        "clip_chk": "Auto-capture stream URLs from clipboard",
        "open_folder_btn": "Open Downloads",
        "download_btn": "Download ⤓",
        "download_mp3_btn": "Download MP3 ⤓",
        "record_btn": "Record Stream ●",
        "watch_live_btn": "Watch Live ●",
        "card_live_from_start": "From start",
        "waiting_badge": "WAITING",
        "waiting_live_lbl": "Waiting for live",
        "waiting_live_meta": "Waiting to go live · checks every 45s",
        "file_deleted_lbl": "File deleted",
        "cancel_btn": "Cancel ✕",
        "finish_save_btn": "Finish & Save",
        "converting_mp3_lbl": "Converting to MP3",
        # Queue section
        "sec_queue": "Task Queue",
        "deck2_title": "TASK QUEUE",
        "filter_all": "All",
        "filter_active": "Active",
        "filter_history": "History",
        "btn_clear_history": "Clear",
        "queue_empty": "Queue is empty · Paste a stream URL above",
        "rec_badge": "● REC",
        "recording_lbl": "Recording",
        "downloading_lbl": "Downloading",
        "finished_lbl": "Finished",
        "left_lbl": "left",
        "dest_prefix": "Destination:",
        "footer_active_fmt": "{count} active tasks",
        "footer_speed_fmt": "{speed:.2f} MB/s",
        "btn_open": "Open",
        # Task manager columns
        "col_id": "#",
        "col_name": "File / Stream",
        "col_source": "Source",
        "col_quality": "Quality",
        "col_progress": "Progress",
        "col_speed": "Speed",
        "col_status": "Status",
        # Task toolbar (minimalist & grouped)
        "task_cancel_btn": "Stop",
        "task_refresh_btn": "Refresh Link",
        "task_save_partial_btn": "Save Partial",
        "task_fix_compat_btn": "For After Effects",
        "task_open_file_btn": "File",
        "task_open_folder_btn": "Folder",
        "task_remove_btn": "Delete",
        "task_clear_btn": "Clear All",
        # Integrated Settings View
        "settings_view_title": "APPLICATION SETTINGS & CONFIGURATION",
        "settings_sec_general": "LANGUAGE & THEME",
        "settings_sec_storage": "STORAGE & AUTOMATION",
        "settings_sec_network": "NETWORK & AUTHENTICATION",
        "settings_sec_engine": "CONCURRENCY PROFILES",
        "setting_lang": "Interface Language:",
        "setting_theme": "UI Theme:",
        "setting_theme_dark": "Dark (Industrial Graphite)",
        "setting_theme_light": "Light (Warm Paper)",
        "setting_folder": "Default Destination Folder:",
        "setting_clipboard": "Automatically capture stream URLs from clipboard",
        "setting_live_from_start": "Record live streams from the beginning (--live-from-start)",
        "setting_cookies": "Cookies File (cookies.txt):",
        "setting_cookies_hint": "Used for YouTube bot verification bypass and member-only/private videos.",
        "setting_cookie_browser": "Browser Cookies:",
        "setting_cookie_browser_hint": "Use browser login session automatically (when cookies.txt is empty). If Chrome/Brave fails with DPAPI lock, use Firefox or cookies.txt.",
        "cookie_browser_none": "Disabled",
        "setting_referer": "Custom Referer Header:",
        "setting_referer_hint": "Auto-detected for supported signed CDNs.",
        "setting_threads_recume": "• Protected Token HLS: 2-3 threads (rate-limit safe)",
        "setting_threads_yt": "• YouTube: 16 threads (maximum DASH 4K download speed)",
        "setting_threads_live": "• Live broadcasts (Live HLS / Twitch): 1 thread (lossless capture)",
        "setting_engine_version": "yt-dlp engine: {ver}",
        "btn_update_engine": "Update Engine",
        "engine_updating": "Updating yt-dlp...",
        "engine_up_to_date": "Up to date: {ver}",
        "engine_updated_restart": "Updated to {ver} (restart app to apply)",
        "engine_update_err": "Update failed: {err}",
        "setting_app_version": "Rec:yummy version: v{ver}",
        "btn_check_app_update": "Check for Updates",
        "btn_apply_app_update": "Update to v{ver}",
        "app_checking_update": "Checking updates...",
        "app_up_to_date": "Up to date: v{ver}",
        "app_update_downloading": "Downloading v{ver}...",
        "app_update_err": "Update check failed: {err}",
        "settings_save": "Apply & Return",
        "settings_cancel": "Close",
        # Prompts & messages
        "url_empty_warn": "Please enter a video URL.",
        "folder_empty_warn": "Please choose a destination folder.",
        "folder_not_exist_warn": "Folder does not exist",
        "task_already_running": "Task #{task_id} for this video is already running.",
        "status_idle": "Paste video or stream URL",
        "status_analyzing": "Analyzing stream formats and qualities...",
        "status_live_found": "Live Broadcast detected! Available qualities: {count}. Click 'Record Stream'.",
        "status_vod_found": "Qualities found: {count}. Select quality and click 'Download'.",
        "status_clip_captured": "[CLIPBOARD] URL captured from clipboard! Starting task #{task_id}...",
        "summary_fmt": "ACTIVE: {active}  |  FINISHED: {finished}  |  SPEED: {speed:.2f} MB/s",
        # Context Menu
        "menu_paste": "Paste",
        "menu_copy": "Copy",
        "menu_cut": "Cut",
        "menu_select_all": "Select All",
        "menu_refresh_link": "Refresh Link and Resume",
        "menu_save_partial": "Save Partial MP4",
        "menu_fix_compat": "Optimize for After Effects / Windows",
        "menu_open_file": "Open File",
        "menu_open_folder": "Open Folder",
        "menu_cancel": "Stop Task",
        "menu_delete": "Delete",
        "hint_preset_live": "[INFO] Live Broadcast mode. Stop anytime in the task manager to save as MP4.",
        "hint_preset_youtube": "[INFO] High-speed DASH mode for YouTube streams.",
        "hint_preset_recume": "[INFO] Protected Token HLS stream: 2-3 concurrent threads.",
        "hint_live_finish": "Click 'Finish & Save' to stop recording and export MP4",
        "status_dl_frags": "Downloading fragments...",
        "status_muxing": "Merging fragments and remuxing to MP4...",
        "status_muxing_wait": "Please wait, FFmpeg is packaging video stream...",
        "msg_vod_saved": "Video downloaded successfully!\n\nFile: {filename}",
        "msg_live_saved": "Live broadcast recorded and saved!\n\nFile: {filename}",
        "msg_user_cancel": "Operation cancelled by user.",
        "msg_temp_clean": "Temporary cache files cleaned.",
        "msg_error_occurred": "An error occurred during operation.",
        "err_fetch_qualities": "Failed to fetch formats: {err}",
        "msg_saved_status": "Saved successfully: {filename}",
        "msg_task_started": "Task #{task_id}: Starting...",
        "msg_finalizing": "Finalizing recording and remuxing to MP4...",
        "msg_ffmpeg_wait": "Please wait, FFmpeg is packaging MP4 container...",
        "msg_cancelling": "Cancelling download...",
        "msg_cleaning": "Cleaning temporary files...",
        "msg_exit_confirm": "Active tasks running ({count}). Abort and quit?",
    },
}

SOURCES_RU = [
    "Автоопределение (по ссылке)",
    "Прямая трансляция (Live HLS)",
    "Видео: YouTube",
    "Защищенный поток (Token HLS)",
    "Видео: Прямая ссылка (HLS / MP4)",
]

SOURCES_EN = [
    "Auto-detect (by URL)",
    "Live Broadcast (HLS)",
    "Video: YouTube",
    "Protected Stream (Token HLS)",
    "Video: Direct Link (HLS / MP4)",
]

SOURCES = SOURCES_RU

THREADS_RU = [
    "1 поток (Live / безопасный режим)",
    "2 потока (Рекомендуемо для HLS с токеном)",
    "3 потока (Быстрый HLS)",
    "4 потока (Максимальный HLS)",
    "8 потоков (Стандарт)",
    "16 потоков (Максимальная скорость, YouTube / DASH)",
    "32 потока (Турбо-режим)",
]

THREADS_EN = [
    "1 thread (Live / safe mode)",
    "2 threads (Recommended for Token HLS)",
    "3 threads (Fast HLS)",
    "4 threads (Max HLS)",
    "8 threads (Standard)",
    "16 threads (Max speed, YouTube / DASH)",
    "32 threads (Turbo mode)",
]

THREADS_OPTIONS = THREADS_RU


AUDIO_BITRATES_RU = [
    "320 kbps (Максимум)",
    "192 kbps (Стандарт)",
    "128 kbps (Компакт)",
]

AUDIO_BITRATES_EN = [
    "320 kbps (Max)",
    "192 kbps (Standard)",
    "128 kbps (Compact)",
]


class DownloadTask:
    """Represents an active, completed, or cancelled download/recording task."""

    def __init__(
        self,
        task_id: int,
        url: str,
        source_name: str,
        out_path: str,
        format_id: str | None,
        quality_label: str,
        headers: dict | None,
        cookies: str | None,
        concurrent_fragments: int,
        is_live: bool,
        audio_only: bool = False,
        audio_bitrate: str = "192k",
        cookies_from_browser: str | None = None,
        live_from_start: bool = False,
        is_waiting: bool = False,
    ):
        self.task_id = task_id
        self.url = url
        self.source_name = source_name
        self.out_path = out_path
        self.filename = os.path.basename(out_path)
        self.format_id = format_id
        self.quality_label = quality_label
        self.headers = headers
        self.cookies = cookies
        self.cookies_from_browser = cookies_from_browser
        self.concurrent_fragments = concurrent_fragments
        self.is_live = is_live
        self.is_waiting = is_waiting
        self.last_wait_check: str | None = None
        self.audio_only = audio_only
        self.audio_bitrate = audio_bitrate
        self.live_from_start = live_from_start

        self.stream_slug = extract_stream_slug(url)
        cache_fmt = f"mp3_{audio_bitrate}" if audio_only else format_id
        self.cache_dir = Downloader.get_cache_dir(out_path, url, cache_fmt)
        self.is_token_expired: bool = False

        self.cancel_event = threading.Event()
        self.thread: threading.Thread | None = None

        self.status = "Ожидание эфира" if is_waiting else ("Идет запись" if is_live else "Скачивание")
        self.percent: float | None = None
        self.downloaded_bytes: int = 0
        self.total_bytes: int = 0
        self.speed: float | None = None
        self.eta: float | None = None
        self.live_start_time: float | None = time.time() if is_live else None
        self.produced_file: str | None = None
        self.error_message: str | None = None
        self.is_finished: bool = False
        self.was_cancelled: bool = False


class SettingsDialog(tk.Toplevel):
    """Compatibility modal wrapper for automated test suites."""

    def __init__(self, parent: "VideoDownloaderApp") -> None:
        super().__init__(parent.root)
        self.app = parent
        self.title("Настройки" if parent.current_lang == "ru" else "Settings")
        self.geometry("600x440")
        self.transient(parent.root)
        self.grab_set()

        self.temp_lang_var = tk.StringVar(
            value="Русский" if self.app.current_lang == "ru" else "English"
        )
        self.temp_theme_var = tk.StringVar(
            value=self.app.tr("setting_theme_dark") if self.app.current_theme == "dark" else self.app.tr("setting_theme_light")
        )
        self.temp_folder_var = tk.StringVar(value=self.app.output_dir_var.get())

    def _save_and_close(self) -> None:
        chosen_lang = "en" if "English" in self.temp_lang_var.get() else "ru"
        self.app.output_dir_var.set(self.temp_folder_var.get())
        if chosen_lang != self.app.current_lang:
            self.app.set_language(chosen_lang)
        self.destroy()


class VideoDownloaderApp:
    """Recummy Desktop GUI adhering to Industrial Terminal Minimalism."""

    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("Recummy")
        self.root.geometry("760x680")
        self.root.minsize(640, 540)

        # Apply application icon if present
        self._load_app_icon()

        self.current_lang = "ru"
        self.current_theme = "dark"
        self.queue_filter_mode = "all"  # 'all', 'active', 'history'

        self.url_var = tk.StringVar()
        self.quality_var = tk.StringVar(value="1080p")
        self.output_format_var = tk.StringVar(value="mp4")
        self._saved_video_quality: str = ""
        self._last_duration: float | int | None = None
        self.output_dir_var = tk.StringVar()
        self.source_var = tk.StringVar(value=SOURCES[0])
        self.threads_var = tk.StringVar(value=THREADS_OPTIONS[5])
        self.status_var = tk.StringVar(value=self.tr("status_idle"))
        self.details_var = tk.StringVar(value="")
        self.summary_var = tk.StringVar(value=self.tr("summary_fmt", active=0, finished=0, speed=0.0))
        self.filename_var = tk.StringVar()
        self.clipboard_watch_var = tk.BooleanVar(value=False)
        self.live_from_start_var = tk.BooleanVar(value=False)
        self.cookie_var = tk.StringVar(value="")
        self.cookie_browser_var = tk.StringVar(value="none")
        self.referer_var = tk.StringVar(value="")

        saved_config = self._load_config()
        if saved_config.get("lang") in ("ru", "en"):
            self.current_lang = saved_config["lang"]
        if saved_config.get("theme") in ("dark", "light"):
            self.current_theme = saved_config["theme"]
        if saved_config.get("output_dir"):
            self.output_dir_var.set(saved_config["output_dir"])
        else:
            default_dir = (os.path.join(os.path.expanduser("~"), "Downloads", "Recummy")
                           if getattr(sys, "frozen", False)
                           else os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "downloads")))
            os.makedirs(default_dir, exist_ok=True)
            self.output_dir_var.set(default_dir)

        if "clipboard_watch" in saved_config:
            self.clipboard_watch_var.set(bool(saved_config["clipboard_watch"]))
        if "cookies" in saved_config:
            self.cookie_var.set(saved_config["cookies"])
        if "cookie_browser" in saved_config:
            self.cookie_browser_var.set(str(saved_config["cookie_browser"] or "none"))
        if "referer" in saved_config:
            self.referer_var.set(saved_config["referer"])

        self._saved_history: list[dict] = (
            saved_config.get("history") if isinstance(saved_config.get("history"), list) else []
        )

        self.downloader = Downloader()
        self.cancel_event = threading.Event()
        self.download_thread: threading.Thread | None = None
        self.extracted_formats: list[dict] = []
        self.is_live: bool = False
        self.live_start_time: float | None = None
        self.last_saved_file: str | None = None
        self._fetched_title: str | None = None
        self._fetched_source: str | None = None
        self._watch_mode_ready: bool = False
        self._pending_app_update: dict | None = None

        self.tasks: dict[int, DownloadTask] = {}
        self._next_task_id = 1
        self.active_task_id: int | None = None
        self._last_paste_time = 0.0
        self._last_clipboard_text = ""

        self._apply_styles()
        self._build_ui()
        self._setup_cyrillic_and_context_menus()

        self.url_var.trace_add("write", lambda *_: self._on_url_change())
        self.source_var.trace_add("write", lambda *_: self._on_source_change())
        self.output_dir_var.trace_add("write", lambda *_: self._on_output_dir_change())

        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        self.root.after(20, self._apply_win32_window_chrome)
        self.root.after(800, self._check_clipboard)
        self.root.after(400, self._tick_tasks)

    def _resolve_asset_path(self, filename: str) -> str:
        base_dir = getattr(
            sys,
            "_MEIPASS",
            os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
        )
        candidate = os.path.join(base_dir, "assets", filename)
        if os.path.exists(candidate):
            return candidate
        return os.path.join(os.path.abspath("assets"), filename)

    def _apply_win32_window_chrome(self) -> None:
        """Apply Windows dark/light titlebar attribute and crisp Win32 titlebar/taskbar icons."""
        if sys.platform != "win32":
            return
        try:
            import ctypes

            self.root.update_idletasks()
            hwnd = ctypes.windll.user32.GetParent(self.root.winfo_id())
            if not hwnd:
                hwnd = int(self.root.wm_frame(), 16)
            if not hwnd:
                return

            # Dark titlebar on Windows 10 (build 19041+) and Windows 11
            use_dark = ctypes.c_int(1 if getattr(self, "current_theme", "dark") == "dark" else 0)
            dwmapi = ctypes.windll.dwmapi
            for attr in (20, 19):
                res = dwmapi.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(use_dark), ctypes.sizeof(use_dark))
                if res == 0:
                    break

            ico_path = getattr(self, "_app_ico_path", "")
            if ico_path and os.path.exists(ico_path):
                lg_cx = ctypes.windll.user32.GetSystemMetrics(11)
                lg_cy = ctypes.windll.user32.GetSystemMetrics(12)
                sm_cx = ctypes.windll.user32.GetSystemMetrics(49)
                sm_cy = ctypes.windll.user32.GetSystemMetrics(50)
                h_lg = ctypes.windll.user32.LoadImageW(None, ico_path, 1, lg_cx, lg_cy, 0x00000010)
                h_sm = ctypes.windll.user32.LoadImageW(None, ico_path, 1, sm_cx, sm_cy, 0x00000010)
                if h_lg:
                    ctypes.windll.user32.SendMessageW(hwnd, 0x0080, 1, h_lg)
                if h_sm:
                    ctypes.windll.user32.SendMessageW(hwnd, 0x0080, 0, h_sm)

            # Force Windows 10/11 DWM to repaint non-client caption bar cleanly on theme toggle
            ctypes.windll.user32.SetWindowPos(hwnd, 0, 0, 0, 0, 0, 0x0037)
            if sys.getwindowsversion().build < 22000:
                ctypes.windll.user32.SendMessageW(hwnd, 0x0086, 0, 0)
                ctypes.windll.user32.SendMessageW(hwnd, 0x0086, 1, 0)
                try:
                    if self.root.winfo_viewable():
                        self.root.wm_attributes("-alpha", 0.999)
                        self.root.wm_attributes("-alpha", 1.0)
                except Exception:
                    pass
        except Exception:
            pass

    def _load_app_icon(self) -> None:
        """Load native multi-resolution icons for Windows title bar, Alt-Tab and Taskbar."""
        if sys.platform == "win32":
            try:
                import ctypes
                ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("recyummy.desktop.app.v1")
            except Exception:
                pass

        ico_path = self._resolve_asset_path("recyummy_matrix.ico")
        if not os.path.exists(ico_path):
            ico_path = self._resolve_asset_path("recummy.ico")
        self._app_ico_path = ico_path if os.path.exists(ico_path) else ""

        png_path = self._resolve_asset_path("recyummy_matrix.png")
        if not os.path.exists(png_path):
            png_path = self._resolve_asset_path("recummy.png")
        if os.path.exists(png_path):
            try:
                from PIL import Image, ImageTk
                master_img = Image.open(png_path).convert("RGBA")
                self._icon_photos = [
                    ImageTk.PhotoImage(master_img.resize((sz, sz), Image.Resampling.LANCZOS))
                    for sz in (256, 128, 64, 48, 32, 16)
                ]
                self.root.iconphoto(True, *self._icon_photos)
            except Exception:
                try:
                    self._icon_img = tk.PhotoImage(file=png_path)
                    self.root.iconphoto(True, self._icon_img)
                except Exception:
                    pass

        if self._app_ico_path:
            try:
                self.root.iconbitmap(default=self._app_ico_path)
            except Exception:
                try:
                    self.root.iconbitmap(self._app_ico_path)
                except Exception:
                    pass

        self._apply_win32_window_chrome()

    def tr(self, key: str, **kwargs) -> str:
        lang_dict = TRANSLATIONS.get(self.current_lang, TRANSLATIONS["ru"])
        template = lang_dict.get(key, TRANSLATIONS["ru"].get(key, key))
        if kwargs:
            try:
                return template.format(**kwargs)
            except (KeyError, ValueError):
                return template
        return template

    def get_theme_colors(self) -> dict[str, str]:
        theme = getattr(self, "current_theme", "dark")
        return PALETTES.get(theme, PALETTES["dark"])

    def _load_config(self) -> dict:
        if os.path.isfile(CONFIG_FILE):
            try:
                with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                pass
        return {}

    def _serialize_history(self) -> list[dict]:
        items: list[dict] = []
        for t in self.tasks.values():
            if not t.is_finished:
                continue
            if getattr(self, "_demo_mode", False) and t.task_id >= 900:
                continue
            items.append({
                "url": t.url,
                "source_name": t.source_name,
                "out_path": t.out_path,
                "format_id": t.format_id,
                "quality_label": t.quality_label,
                "is_live": t.is_live,
                "audio_only": t.audio_only,
                "audio_bitrate": t.audio_bitrate,
                "downloaded_bytes": t.downloaded_bytes,
                "total_bytes": t.total_bytes,
                "produced_file": t.produced_file,
                "error_message": t.error_message,
                "was_cancelled": t.was_cancelled,
                "status": t.status,
                "percent": t.percent,
            })
        return items[-50:]

    def _restore_history(self) -> None:
        if getattr(self, "_demo_enabled", False):
            return
        for rec in getattr(self, "_saved_history", [])[-50:]:
            if not isinstance(rec, dict) or not rec.get("url") or not rec.get("out_path"):
                continue
            tid = self._next_task_id
            self._next_task_id += 1
            t = DownloadTask(
                task_id=tid,
                url=str(rec["url"]),
                source_name=str(rec.get("source_name") or detect_source_name(str(rec["url"]))),
                out_path=str(rec["out_path"]),
                format_id=rec.get("format_id"),
                quality_label=str(rec.get("quality_label") or "best"),
                headers=None,
                cookies=None,
                concurrent_fragments=16,
                is_live=bool(rec.get("is_live", False)),
                audio_only=bool(rec.get("audio_only", False)),
                audio_bitrate=str(rec.get("audio_bitrate") or "192k"),
            )
            t.is_finished = True
            t.was_cancelled = bool(rec.get("was_cancelled", False))
            t.error_message = rec.get("error_message")
            t.produced_file = rec.get("produced_file")
            t.downloaded_bytes = int(rec.get("downloaded_bytes") or 0)
            t.total_bytes = int(rec.get("total_bytes") or 0)
            t.percent = rec.get("percent") if rec.get("percent") is not None else (100.0 if not t.error_message and not t.was_cancelled else 0.0)
            t.status = str(rec.get("status") or self.tr("finished_lbl"))
            self.tasks[tid] = t
            if hasattr(self, "tree"):
                pct_txt = f"{t.percent:.0f}%" if t.percent is not None else "---"
                self.tree.insert(
                    "",
                    "end",
                    iid=str(tid),
                    values=(f"#{tid}", t.filename, t.source_name.split(":")[0], t.quality_label, pct_txt, "---", t.status),
                )

    def clear_history(self) -> None:
        """Remove all finished, cancelled, and failed tasks from the queue and saved history."""
        finished_ids = [tid for tid, t in self.tasks.items() if t.is_finished]
        for tid in finished_ids:
            self.tasks.pop(tid, None)
            if hasattr(self, "tree") and self.tree.exists(str(tid)):
                self.tree.delete(str(tid))
        self._saved_history = []
        self.save_config()
        self._render_queue()

    def save_config(self) -> None:
        history_data = self._serialize_history() if getattr(self, "_history_loaded", False) else getattr(self, "_saved_history", [])
        cfg = {
            "lang": self.current_lang,
            "theme": self.current_theme,
            "output_dir": self.output_dir_var.get(),
            "clipboard_watch": self.clipboard_watch_var.get(),
            "cookies": self.cookie_var.get(),
            "cookie_browser": self.cookie_browser_var.get(),
            "referer": self.referer_var.get(),
            "history": history_data,
        }
        try:
            with open(CONFIG_FILE, "w", encoding="utf-8") as f:
                json.dump(cfg, f, indent=2, ensure_ascii=False)
        except Exception:
            pass

    def set_language(self, lang: str) -> None:
        if lang in ("ru", "en"):
            old = self.current_lang
            self.current_lang = lang
            self._retranslate_ui(old)
            self.save_config()

    def set_theme(self, theme: str) -> None:
        if theme in ("dark", "light"):
            self.current_theme = theme
            self._apply_styles()
            self._render_queue()
            self.save_config()

    def show_workbench(self) -> None:
        self.settings_view.pack_forget()
        self.workbench_view.pack(fill=tk.BOTH, expand=True)

    def show_settings(self) -> None:
        self.workbench_view.pack_forget()
        self.settings_view.pack(fill=tk.BOTH, expand=True)

    def open_settings(self) -> None:
        self.show_settings()

    def _apply_styles(self) -> None:
        style = ttk.Style()
        if "clam" in style.theme_names():
            style.theme_use("clam")

        c = self.get_theme_colors()
        try:
            self.root.configure(bg=c["canvas"])
        except Exception:
            pass
        self._apply_win32_window_chrome()

        # Canvas & Backgrounds
        style.configure("TFrame", background=c["canvas"])
        style.configure("Canvas.TFrame", background=c["canvas"])
        style.configure("Surface.TFrame", background=c["surface"])
        style.configure("Card.TFrame", background=c["surface"], bordercolor=c["border"], relief="solid", borderwidth=1)
        style.configure("InputBar.TFrame", background=c["input_bg"], bordercolor=c["border"], relief="solid", borderwidth=1)
        style.configure("InputBarFocus.TFrame", background=c["input_bg"], bordercolor=c["accent"], relief="solid", borderwidth=1)
        style.configure("TaskCard.TFrame", background=c["surface"], bordercolor=c["border_subtle"], relief="solid", borderwidth=1)
        style.configure("FilmBox.TFrame", background=c["film_box"], bordercolor=c["border_subtle"], relief="solid", borderwidth=1)

        # Fallback TLabelframe configuration so any legacy LabelFrame is seamless
        style.configure("TLabelframe", background=c["surface"], bordercolor=c["border"], relief="solid", borderwidth=1)
        style.configure("TLabelframe.Label", background=c["surface"], foreground=c["accent"], font=("Segoe UI", 9, "bold"))

        # Labels
        style.configure("TLabel", background=c["canvas"], foreground=c["text"], font=("Segoe UI", 9))
        style.configure("HeaderTitle.TLabel", background=c["canvas"], foreground=c["text"], font=("Segoe UI", 16, "bold"))
        style.configure("HeaderSubtitle.TLabel", background=c["canvas"], foreground=c["text_subtle"], font=("Consolas", 9))
        style.configure("SectionTitle.TLabel", background=c["canvas"], foreground=c["text_subtle"], font=("Consolas", 8, "bold"))
        style.configure("CardTitle.TLabel", background=c["surface"], foreground=c["text"], font=("Segoe UI", 10, "bold"))
        style.configure("InputMarker.TLabel", background=c["input_bg"], foreground=c["text_subtle"], font=("Consolas", 9, "bold"))
        style.configure("CardMeta.TLabel", background=c["surface"], foreground=c["text_subtle"], font=("Consolas", 8))
        style.configure("CardCheck.TLabel", background=c["surface"], foreground=c["success"], font=("Segoe UI", 11, "bold"))
        style.configure("CardLabel.TLabel", background=c["surface"], foreground=c["text_subtle"], font=("Segoe UI", 9))
        style.configure("FilmIcon.TLabel", background=c["film_box"], foreground=c["text_subtle"], font=("Segoe UI", 12))
        style.configure("QueueTitle.TLabel", background=c["canvas"], foreground=c["text"], font=("Segoe UI", 12, "bold"))
        style.configure("QueueEmpty.TLabel", background=c["canvas"], foreground=c["text_subtle"], font=("Segoe UI", 10))
        style.configure("Status.TLabel", background=c["canvas"], foreground=c["text_subtle"], font=("Segoe UI", 9))
        style.configure("StatusError.TLabel", background=c["canvas"], foreground=c["danger"], font=("Segoe UI", 9))
        style.configure("Footer.TLabel", background=c["canvas"], foreground=c["text_subtle"], font=("Segoe UI", 8))

        # Settings View Labels & Widgets
        style.configure("SettingsSecTitle.TLabel", background=c["surface"], foreground=c["accent"], font=("Segoe UI", 9, "bold"))
        style.configure("SettingsLabel.TLabel", background=c["surface"], foreground=c["text"], font=("Segoe UI", 9))
        style.configure("SettingsHint.TLabel", background=c["surface"], foreground=c["text_subtle"], font=("Consolas", 8))
        style.configure("SettingsCheck.TCheckbutton", background=c["surface"], foreground=c["text"], font=("Segoe UI", 9))
        style.map("SettingsCheck.TCheckbutton", background=[("active", c["surface"])], indicatorcolor=[("selected", c["accent"]), ("active", c["border"])])
        style.configure(
            "SettingsEntry.TEntry",
            fieldbackground=c["input_bg"],
            foreground=c["text"],
            insertcolor=c["text"],
            bordercolor=c["border"],
            relief="solid",
            borderwidth=1,
            padding=(6, 4),
            font=("Segoe UI", 9),
        )
        style.map("SettingsEntry.TEntry", bordercolor=[("focus", c["accent"])])
        style.configure(
            "SettingsBrowse.TButton",
            background=c["surface_elevated"],
            foreground=c["text"],
            bordercolor=c["border"],
            relief="solid",
            borderwidth=1,
            font=("Segoe UI", 8),
            padding=(8, 3),
        )
        style.map(
            "SettingsBrowse.TButton",
            background=[("active", c["surface_elevated"])],
            foreground=[("active", c["accent"])],
            bordercolor=[("active", c["accent"])],
        )
        style.configure(
            "SettingsClose.TButton",
            background=c["surface"],
            foreground=c["text_subtle"],
            bordercolor=c["border"],
            relief="solid",
            borderwidth=1,
            font=("Segoe UI", 8),
            padding=(10, 4),
        )
        style.map(
            "SettingsClose.TButton",
            background=[("active", c["surface_elevated"])],
            foreground=[("active", c["accent"])],
            bordercolor=[("active", c["accent"])],
        )

        # Task Card Labels
        style.configure("TaskTitle.TLabel", background=c["surface"], foreground=c["text"], font=("Segoe UI", 9, "bold"))
        style.configure("TaskMeta.TLabel", background=c["surface"], foreground=c["text_subtle"], font=("Consolas", 8))
        style.configure("TaskLiveIcon.TLabel", background=c["surface"], foreground=c["danger"], font=("Segoe UI", 9, "bold"))
        style.configure("TaskDlIcon.TLabel", background=c["surface"], foreground=c["accent"], font=("Segoe UI", 9, "bold"))
        style.configure("TaskDoneIcon.TLabel", background=c["surface"], foreground=c["success"], font=("Segoe UI", 9, "bold"))
        style.configure("TaskErrorIcon.TLabel", background=c["surface"], foreground=c["text_subtle"], font=("Segoe UI", 9))
        style.configure("TaskRecBadge.TLabel", background=c["surface"], foreground=c["danger"], font=("Consolas", 8, "bold"))
        style.configure("TaskPct.TLabel", background=c["surface"], foreground=c["text"], font=("Consolas", 8, "bold"))

        # Primary Accent Button (Download / Record)
        style.configure(
            "AccentDownload.TButton",
            background=c["accent"],
            foreground=c["on_accent"],
            bordercolor=c["accent"],
            darkcolor=c["accent"],
            lightcolor=c["accent"],
            relief="flat",
            font=("Segoe UI", 9, "bold"),
            padding=(14, 5),
        )
        style.map(
            "AccentDownload.TButton",
            background=[("active", c["accent_hover"]), ("pressed", "#A87A38")],
            foreground=[("active", c["on_accent"])],
            bordercolor=[("active", c["accent_hover"])],
        )

        # Arrow Button for Ingest
        style.configure(
            "Arrow.TButton",
            background=c["accent"],
            foreground=c["on_accent"],
            bordercolor=c["accent"],
            darkcolor=c["accent"],
            lightcolor=c["accent"],
            relief="flat",
            font=("Segoe UI", 10, "bold"),
            padding=(8, 4),
        )
        style.map(
            "Arrow.TButton",
            background=[("active", c["accent_hover"])],
            bordercolor=[("active", c["accent_hover"])],
        )

        # Danger Button
        style.configure(
            "Danger.TButton",
            background=c["surface"],
            foreground=c["danger"],
            bordercolor=c["danger_border"],
            darkcolor=c["surface"],
            lightcolor=c["surface"],
            relief="flat",
            font=("Segoe UI", 9, "bold"),
            padding=(10, 5),
        )
        style.map(
            "Danger.TButton",
            background=[("active", c["danger_border"]), ("pressed", "#5E2721")],
            foreground=[("active", "#FFFFFF")],
            bordercolor=[("active", c["danger"])],
        )

        # Card Path Button
        style.configure(
            "CardPath.TButton",
            background=c["surface_elevated"],
            foreground=c["text_subtle"],
            bordercolor=c["border_subtle"],
            relief="solid",
            borderwidth=1,
            font=("Segoe UI", 8),
            padding=(6, 2),
        )
        style.map(
            "CardPath.TButton",
            background=[("active", c["surface_elevated"])],
            foreground=[("active", c["accent"])],
            bordercolor=[("active", c["accent"])],
        )

        # Filter Tabs Buttons
        style.configure(
            "FilterActive.TButton",
            background=c["surface_elevated"],
            foreground=c["accent_text"],
            bordercolor=c["border"],
            relief="solid",
            borderwidth=1,
            font=("Segoe UI", 9, "bold"),
            padding=(8, 4),
        )
        style.configure(
            "FilterInactive.TButton",
            background=c["canvas"],
            foreground=c["text_subtle"],
            bordercolor=c["canvas"],
            relief="flat",
            font=("Segoe UI", 8),
            padding=(6, 2),
        )
        style.map(
            "FilterInactive.TButton",
            background=[("active", c["surface"])],
            foreground=[("active", c["text"])],
            bordercolor=[("active", c["border_subtle"])],
        )

        # Output Mode Toggle Buttons (MP4 / MP3) inside Card
        style.configure(
            "ModeActive.TButton",
            background=c["surface_elevated"],
            foreground=c["accent_text"],
            bordercolor=c["accent"],
            relief="solid",
            borderwidth=1,
            font=("Segoe UI", 8, "bold"),
            padding=(8, 3),
        )
        style.configure(
            "ModeInactive.TButton",
            background=c["surface"],
            foreground=c["text_subtle"],
            bordercolor=c["border_subtle"],
            relief="solid",
            borderwidth=1,
            font=("Segoe UI", 8),
            padding=(8, 3),
        )
        style.map(
            "ModeInactive.TButton",
            background=[("active", c["surface_elevated"])],
            foreground=[("active", c["text"])],
            bordercolor=[("active", c["border"])],
        )

        # Settings Nav Button
        style.configure(
            "SettingsNav.TButton",
            background=c["surface"],
            foreground=c["text_subtle"],
            bordercolor=c["border"],
            relief="solid",
            borderwidth=1,
            font=("Segoe UI", 9),
            padding=(8, 4),
        )
        style.map(
            "SettingsNav.TButton",
            background=[("active", c["surface_elevated"])],
            foreground=[("active", c["accent"])],
            bordercolor=[("active", c["accent"])],
        )

        # Standard Buttons
        style.configure(
            "TButton",
            background=c["surface"],
            foreground=c["text"],
            bordercolor=c["border"],
            relief="solid",
            borderwidth=1,
            font=("Segoe UI", 8),
            padding=(6, 3),
        )
        style.map(
            "TButton",
            background=[("active", c["surface_elevated"])],
            foreground=[("active", c["accent"])],
            bordercolor=[("active", c["accent"])],
        )

        # Compact Task Action Buttons
        style.configure(
            "TaskStop.TButton",
            background=c["surface_elevated"],
            foreground=c["danger"],
            bordercolor=c["border_subtle"],
            relief="solid",
            borderwidth=1,
            font=("Segoe UI", 8),
            padding=(4, 1),
        )
        style.map(
            "TaskStop.TButton",
            background=[("active", c["danger_border"])],
            foreground=[("active", "#FFFFFF")],
            bordercolor=[("active", c["danger"])],
        )
        style.configure(
            "TaskOpen.TButton",
            background=c["surface_elevated"],
            foreground=c["accent"],
            bordercolor=c["border_subtle"],
            relief="solid",
            borderwidth=1,
            font=("Segoe UI", 8),
            padding=(6, 2),
        )
        style.map(
            "TaskOpen.TButton",
            background=[("active", c["accent"])],
            foreground=[("active", c["on_accent"])],
            bordercolor=[("active", c["accent"])],
        )
        style.configure(
            "TaskDelete.TButton",
            background=c["surface"],
            foreground=c["text_subtle"],
            bordercolor=c["border_subtle"],
            relief="solid",
            borderwidth=1,
            font=("Segoe UI", 8, "bold"),
            padding=(6, 2),
        )
        style.map(
            "TaskDelete.TButton",
            background=[("active", c["surface_elevated"])],
            foreground=[("active", c["danger"])],
            bordercolor=[("active", c["danger_border"])],
        )

        # Input Entry
        style.configure(
            "Pill.TEntry",
            fieldbackground=c["input_bg"],
            foreground=c["text"],
            insertcolor=c["text"],
            bordercolor=c["input_bg"],
            lightcolor=c["input_bg"],
            darkcolor=c["input_bg"],
            relief="flat",
            borderwidth=0,
            padding=(8, 6),
            font=("Segoe UI", 10),
        )
        style.configure(
            "TEntry",
            fieldbackground=c["input_bg"],
            foreground=c["text"],
            insertcolor=c["text"],
            bordercolor=c["border"],
            relief="solid",
            borderwidth=1,
            padding=(6, 4),
            font=("Segoe UI", 9),
        )

        # Combobox
        style.configure(
            "TCombobox",
            fieldbackground=c["surface"],
            background=c["surface"],
            foreground=c["text"],
            darkcolor=c["border"],
            lightcolor=c["border"],
            arrowcolor=c["accent"],
            bordercolor=c["border"],
            relief="solid",
            borderwidth=1,
            padding=(4, 3),
            font=("Segoe UI", 9),
        )
        style.map(
            "TCombobox",
            fieldbackground=[("readonly", c["surface"]), ("active", c["surface"])],
            foreground=[("readonly", c["text"]), ("active", c["text"])],
            bordercolor=[("focus", c["accent"]), ("active", c["accent"])],
        )
        self.root.option_add("*TCombobox*Listbox.background", c["surface"])
        self.root.option_add("*TCombobox*Listbox.foreground", c["text"])
        self.root.option_add("*TCombobox*Listbox.selectBackground", c["accent"])
        self.root.option_add("*TCombobox*Listbox.selectForeground", c["on_accent"])
        self.root.option_add("*TCombobox*Listbox.font", ("Segoe UI", 9))

        # Checkbutton (clam theme uses indicatorbackground / indicatorforeground)
        style.configure(
            "TCheckbutton",
            background=c["canvas"],
            foreground=c["text"],
            focuscolor="",
            indicatorsize=13,
            indicatormargin=(0, 1, 6, 0),
            indicatorbackground=c["input_bg"],
            indicatorforeground=c["accent"],
            upperbordercolor=c["border"],
            lowerbordercolor=c["border"],
            font=("Segoe UI", 9),
        )
        style.map(
            "TCheckbutton",
            background=[("active", c["canvas"])],
            indicatorbackground=[("selected", c["surface_elevated"]), ("active", c["surface_elevated"])],
            indicatorforeground=[("selected", c["accent"])],
            upperbordercolor=[("selected", c["accent"]), ("active", c["accent"])],
            lowerbordercolor=[("selected", c["accent"]), ("active", c["accent"])],
        )
        style.configure(
            "SettingsCheck.TCheckbutton",
            background=c["surface"],
            foreground=c["text"],
            focuscolor="",
            indicatorsize=13,
            indicatormargin=(0, 1, 6, 0),
            indicatorbackground=c["input_bg"],
            indicatorforeground=c["accent"],
            upperbordercolor=c["border"],
            lowerbordercolor=c["border"],
            font=("Segoe UI", 9),
        )
        style.map(
            "SettingsCheck.TCheckbutton",
            background=[("active", c["surface"])],
            indicatorbackground=[("selected", c["surface_elevated"]), ("active", c["surface_elevated"])],
            indicatorforeground=[("selected", c["accent"])],
            upperbordercolor=[("selected", c["accent"]), ("active", c["accent"])],
            lowerbordercolor=[("selected", c["accent"]), ("active", c["accent"])],
        )
        style.configure(
            "CardToggle.TCheckbutton",
            background=c["surface"],
            foreground=c["text_subtle"],
            focuscolor="",
            indicatorsize=13,
            indicatormargin=(0, 1, 6, 0),
            indicatorbackground=c["input_bg"],
            indicatorforeground=c["accent"],
            upperbordercolor=c["border"],
            lowerbordercolor=c["border"],
            font=("Segoe UI", 8),
        )
        style.map(
            "CardToggle.TCheckbutton",
            background=[("active", c["surface"])],
            foreground=[("selected", c["text"]), ("active", c["text"])],
            indicatorbackground=[("selected", c["surface_elevated"]), ("active", c["surface_elevated"])],
            indicatorforeground=[("selected", c["accent"])],
            upperbordercolor=[("selected", c["accent"]), ("active", c["accent"])],
            lowerbordercolor=[("selected", c["accent"]), ("active", c["accent"])],
        )

        # Progressbar
        style.configure(
            "Horizontal.TProgressbar",
            background=c["accent"],
            troughcolor=c["trough"],
            bordercolor=c["canvas"],
            relief="flat",
        )
        style.configure(
            "TaskMini.Horizontal.TProgressbar",
            background=c["accent"],
            troughcolor=c["surface_elevated"],
            bordercolor=c["surface"],
            thickness=3,
            relief="flat",
        )

        # Scrollbar
        style.configure(
            "Vertical.TScrollbar",
            troughcolor=c["canvas"],
            background=c["surface"],
            bordercolor=c["border_subtle"],
            arrowcolor=c["text_subtle"],
            width=10,
            relief="flat",
        )
        style.map(
            "Vertical.TScrollbar",
            background=[("active", c["accent"])],
        )

        # Treeview (for test compatibility)
        style.configure(
            "Treeview",
            background=c["input_bg"],
            fieldbackground=c["input_bg"],
            foreground=c["text"],
            bordercolor=c["border"],
            font=("Consolas", 8),
            rowheight=20,
        )

        # Focus must remain visible on keyboard navigation in both themes.
        for name in ("TButton", "Arrow.TButton", "AccentDownload.TButton", "SettingsNav.TButton",
                     "SettingsBrowse.TButton", "SettingsClose.TButton", "CardPath.TButton",
                     "FilterActive.TButton", "FilterInactive.TButton", "ModeActive.TButton",
                     "ModeInactive.TButton", "TaskStop.TButton", "TaskOpen.TButton"):
            style.map(name, bordercolor=[("focus", c["accent_text"]), ("active", c["accent_text"])])
        style.map("TEntry", bordercolor=[("focus", c["accent_text"])])

        self.root.configure(bg=c["canvas"])
        if hasattr(self, "queue_canvas") and self.queue_canvas.winfo_exists():
            self.queue_canvas.configure(bg=c["canvas"])
    def _format_folder_short(self) -> str:
        p = self.output_dir_var.get()
        if not p:
            return "Загрузки/Видео"
        base = os.path.basename(p.rstrip(r"/\\"))
        parent = os.path.basename(os.path.dirname(p.rstrip(r"/\\")))
        if parent and base:
            return f"{parent}/{base}"
        return base or p

    def _on_output_dir_change(self) -> None:
        if hasattr(self, "browse_btn"):
            self.browse_btn.configure(text=self._format_folder_short())
        if hasattr(self, "footer_dest_lbl"):
            self.footer_dest_lbl.configure(text=f"{self.tr('dest_prefix')} {self.output_dir_var.get()}")

    def _build_ui(self) -> None:
        self.main_container = ttk.Frame(self.root, style="Canvas.TFrame")
        self.main_container.pack(fill=tk.BOTH, expand=True)

        self.views_container = ttk.Frame(self.main_container, style="Canvas.TFrame")
        self.views_container.pack(fill=tk.BOTH, expand=True)

        self._card_visible = False
        self._preview_photo = None

        # -------------------------------------------------------------
        # VIEW 1: RECUMMY WORKBENCH (Matches Attached Mockup 1-in-1)
        # -------------------------------------------------------------
        self.workbench_view = ttk.Frame(self.views_container, style="Canvas.TFrame", padding="20 16 20 16")
        self.workbench_view.pack(fill=tk.BOTH, expand=True)

        # 1. Header Ribbon: RECUMMY / MEDIA CAPTURE  ...  ⚙ Настройки (No dot-waves logo)
        header_frame = ttk.Frame(self.workbench_view, style="Canvas.TFrame")
        header_frame.pack(fill=tk.X, pady=(0, 16))

        h_left = ttk.Frame(header_frame, style="Canvas.TFrame")
        h_left.pack(side=tk.LEFT)

        self.title_label = ttk.Label(h_left, text=self.tr("header_title"), style="HeaderTitle.TLabel")
        self.title_label.pack(side=tk.LEFT)

        self.subtitle_label = ttk.Label(h_left, text=f" {self.tr('header_subtitle')}", style="HeaderSubtitle.TLabel")
        self.subtitle_label.pack(side=tk.LEFT)

        # Settings button on the right
        self.btn_nav_settings = ttk.Button(
            header_frame,
            text=self.tr("nav_settings"),
            command=self.show_settings,
            style="SettingsNav.TButton",
            cursor="hand2",
        )
        self.btn_nav_settings.pack(side=tk.RIGHT)
        self.settings_btn = self.btn_nav_settings

        # 2. Section: НОВАЯ ЗАГРУЗКА (Ingest Capsule)
        self.lbl_sec_new = ttk.Label(
            self.workbench_view,
            text=self.tr("sec_new_download"),
            style="SectionTitle.TLabel",
        )
        self.lbl_sec_new.pack(anchor=tk.W, pady=(0, 6))

        # URL Input Capsule Bar
        self.url_bar_frame = ttk.Frame(self.workbench_view, style="InputBar.TFrame", padding="4 4 4 4")
        self.url_bar_frame.pack(fill=tk.X, pady=(0, 6))

        self.lbl_link_icon = ttk.Label(self.url_bar_frame, text="URL", style="InputMarker.TLabel", padding="8 0 4 0")
        self.lbl_link_icon.pack(side=tk.LEFT, padx=(4, 0))

        self.url_entry = ttk.Entry(
            self.url_bar_frame,
            textvariable=self.url_var,
            style="Pill.TEntry",
        )
        self.url_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(4, 8))
        self.url_entry.bind("<Return>", lambda e: self.fetch_qualities())
        self.url_entry.bind("<FocusIn>", lambda e: (self.url_bar_frame.configure(style="InputBarFocus.TFrame"), self.url_entry.select_range(0, tk.END)))
        self.url_entry.bind("<FocusOut>", lambda e: self.url_bar_frame.configure(style="InputBar.TFrame"))

        self.fetch_btn = ttk.Button(
            self.url_bar_frame,
            text=self.tr("analyze_btn"),
            command=self.fetch_qualities,
            style="Arrow.TButton",
            cursor="hand2",
        )
        self.fetch_btn.pack(side=tk.RIGHT)

        self.status_label = ttk.Label(
            self.workbench_view,
            textvariable=self.status_var,
            style="Status.TLabel",
            wraplength=760,
            justify=tk.LEFT,
        )
        self.status_label.pack(anchor=tk.W, fill=tk.X, pady=(0, 14))
        self.workbench_view.bind(
            "<Configure>",
            lambda e: self.status_label.configure(wraplength=max(320, e.width - 16)),
            add="+",
        )

        # Detected Video Ingest Card (Initially hidden until URL entered/analyzed)
        self.card_frame = ttk.Frame(self.workbench_view, style="Card.TFrame", padding="14 12 14 12")

        # Card Top Row: Film slate / Thumbnail Preview + Title & Meta + Mode Toggle + Checkmark
        card_top = ttk.Frame(self.card_frame, style="Surface.TFrame")
        card_top.pack(fill=tk.X, pady=(0, 10))

        self.film_box = ttk.Frame(card_top, style="FilmBox.TFrame", width=60, height=38)
        self.film_box.pack(side=tk.LEFT, padx=(0, 12))
        self.film_box.pack_propagate(False)

        self.lbl_film_icon = ttk.Label(self.film_box, text="▶", style="FilmIcon.TLabel")
        self.lbl_film_icon.place(relx=0.5, rely=0.5, anchor="center")

        card_top_right = ttk.Frame(card_top, style="Surface.TFrame")
        card_top_right.pack(side=tk.RIGHT, padx=(8, 0))

        self.btn_mode_mp4 = ttk.Button(
            card_top_right,
            text=self.tr("mode_video_btn"),
            command=lambda: self.set_output_format("mp4"),
            style="ModeActive.TButton",
            cursor="hand2",
        )
        self.btn_mode_mp4.pack(side=tk.LEFT, padx=(0, 4))

        self.btn_mode_mp3 = ttk.Button(
            card_top_right,
            text=self.tr("mode_audio_btn"),
            command=lambda: self.set_output_format("mp3"),
            style="ModeInactive.TButton",
            cursor="hand2",
        )
        self.btn_mode_mp3.pack(side=tk.LEFT)

        self.card_check_label = ttk.Label(card_top_right, text="✔", style="CardCheck.TLabel")

        meta_col = ttk.Frame(card_top, style="Surface.TFrame")
        meta_col.pack(side=tk.LEFT, fill=tk.X, expand=True)

        self.card_title_label = ttk.Label(meta_col, text=self.tr("card_default_title"), style="CardTitle.TLabel")
        self.card_title_label.pack(anchor=tk.W)

        self.card_meta_label = ttk.Label(meta_col, text=self.tr("card_default_meta"), style="CardMeta.TLabel")
        self.card_meta_label.pack(anchor=tk.W, pady=(2, 0))

        # Card Bottom Row: Quality dropdown + Path + Action Button
        card_bot = ttk.Frame(self.card_frame, style="Surface.TFrame")
        card_bot.pack(fill=tk.X)

        b_left = ttk.Frame(card_bot, style="Surface.TFrame")
        b_left.pack(side=tk.LEFT, fill=tk.X, expand=True)

        self.lbl_card_quality = ttk.Label(b_left, text=self.tr("field_quality_short"), style="CardLabel.TLabel")
        self.lbl_card_quality.pack(side=tk.LEFT, padx=(0, 6))

        self.quality_combo = ttk.Combobox(
            b_left,
            textvariable=self.quality_var,
            state="readonly",
            values=["Лучшее качество (Best)", "Худшее качество (Worst)"] if self.current_lang == "ru" else ["Best Quality", "Worst Quality"],
            width=16,
        )
        self.quality_combo.pack(side=tk.LEFT, padx=(0, 8))

        ttk.Label(b_left, text="·", style="CardMeta.TLabel").pack(side=tk.LEFT, padx=(0, 8))

        self.browse_btn = ttk.Button(
            b_left,
            text=self._format_folder_short(),
            command=self._browse_directory,
            style="CardPath.TButton",
            cursor="hand2",
        )
        self.browse_btn.pack(side=tk.LEFT)

        self.card_live_start_chk = ttk.Checkbutton(
            b_left,
            text=self.tr("card_live_from_start"),
            variable=self.live_from_start_var,
            style="CardToggle.TCheckbutton",
            cursor="hand2",
        )

        self.download_btn = ttk.Button(
            card_bot,
            text=self.tr("download_btn"),
            command=self.start_download,
            style="AccentDownload.TButton",
            cursor="hand2",
        )
        self.download_btn.pack(side=tk.RIGHT)

        # Retained cancel button for compatibility with test suites
        self.cancel_btn = ttk.Button(
            self.root,
            text=self.tr("cancel_btn"),
            command=self.cancel_download,
            state=tk.DISABLED,
        )

        # 3. Section: ОЧЕРЕДЬ ЗАДАЧ (Task Queue Header + Filters)
        self.q_head = ttk.Frame(self.workbench_view, style="Canvas.TFrame")
        self.q_head.pack(fill=tk.X, pady=(0, 8))

        self.mgr_title_lbl = ttk.Label(self.q_head, text=self.tr("sec_queue"), style="QueueTitle.TLabel")
        self.mgr_title_lbl.pack(side=tk.LEFT)

        q_filters = ttk.Frame(self.q_head, style="Canvas.TFrame")
        q_filters.pack(side=tk.RIGHT)

        self.btn_tab_all = ttk.Button(
            q_filters,
            text=self.tr("filter_all"),
            command=lambda: self._set_queue_filter("all"),
            style="FilterActive.TButton",
            cursor="hand2",
        )
        self.btn_tab_all.pack(side=tk.LEFT)

        ttk.Label(q_filters, text="·", style="CardMeta.TLabel").pack(side=tk.LEFT, padx=3)

        self.btn_tab_active = ttk.Button(
            q_filters,
            text=self.tr("filter_active"),
            command=lambda: self._set_queue_filter("active"),
            style="FilterInactive.TButton",
            cursor="hand2",
        )
        self.btn_tab_active.pack(side=tk.LEFT)

        ttk.Label(q_filters, text="·", style="CardMeta.TLabel").pack(side=tk.LEFT, padx=3)

        self.btn_tab_history = ttk.Button(
            q_filters,
            text=self.tr("filter_history"),
            command=lambda: self._set_queue_filter("history"),
            style="FilterInactive.TButton",
            cursor="hand2",
        )
        self.btn_tab_history.pack(side=tk.LEFT)

        # Scrollable Task Queue Cards Container
        self.queue_container = ttk.Frame(self.workbench_view, style="Canvas.TFrame")
        self.queue_container.pack(fill=tk.BOTH, expand=True, pady=(0, 8))

        c = self.get_theme_colors()
        self.queue_canvas = tk.Canvas(self.queue_container, bg=c["canvas"], highlightthickness=0)
        self.queue_scroll = ttk.Scrollbar(self.queue_container, orient=tk.VERTICAL, command=self.queue_canvas.yview, style="Vertical.TScrollbar")
        self.queue_items_frame = ttk.Frame(self.queue_canvas, style="Canvas.TFrame")

        self.queue_items_frame.bind(
            "<Configure>",
            lambda e: self.queue_canvas.configure(scrollregion=self.queue_canvas.bbox("all")),
        )
        self.queue_canvas_window = self.queue_canvas.create_window((0, 0), window=self.queue_items_frame, anchor="nw")
        self.queue_canvas.bind(
            "<Configure>",
            lambda e: self.queue_canvas.itemconfig(self.queue_canvas_window, width=e.width),
        )
        self.queue_canvas.configure(yscrollcommand=self.queue_scroll.set)

        self.queue_canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.queue_scroll.pack(side=tk.RIGHT, fill=tk.Y)

        # Synchronized hidden Treeview & legacy containers for automated test suite compatibility
        self.mgr_frame = ttk.LabelFrame(self.root, text=self.tr("deck2_title"))
        self.param_frame = ttk.Frame(self.root)
        self.path_entry = ttk.Entry(self.root, textvariable=self.output_dir_var)
        self.filename_entry = ttk.Entry(self.root, textvariable=self.filename_var)
        self.source_combo = ttk.Combobox(self.root, textvariable=self.source_var, values=SOURCES)
        self.threads_combo = ttk.Combobox(self.root, textvariable=self.threads_var, values=THREADS_OPTIONS)
        self.clip_chk = ttk.Checkbutton(self.root, variable=self.clipboard_watch_var)
        self.open_folder_btn = ttk.Button(self.root, command=self._open_output_folder)
        self.progress_bar = ttk.Progressbar(self.root, mode="determinate", length=200)

        columns = ("id", "name", "source", "quality", "progress", "speed", "status")
        self.tree = ttk.Treeview(self.root, columns=columns, show="headings", selectmode="browse")
        for col in columns:
            self.tree.heading(col, text=col)

        self.task_cancel_btn = ttk.Button(self.root, text=self.tr("task_cancel_btn"), command=self._cancel_selected_task)
        self.task_refresh_btn = ttk.Button(self.root, text=self.tr("task_refresh_btn"), command=self._refresh_selected_task_link)
        self.task_save_partial_btn = ttk.Button(self.root, text=self.tr("task_save_partial_btn"), command=self._save_partial_selected_task)
        self.task_fix_compat_btn = ttk.Button(self.root, text=self.tr("task_fix_compat_btn"), command=self._fix_selected_file_compatibility)
        self.task_open_file_btn = ttk.Button(self.root, text=self.tr("task_open_file_btn"), command=self._open_selected_file)
        self.task_open_folder_btn = ttk.Button(self.root, text=self.tr("task_open_folder_btn"), command=self._open_selected_folder)
        self.task_remove_btn = ttk.Button(self.root, text=self.tr("task_remove_btn"), command=self._remove_selected_task)
        self.task_clear_btn = ttk.Button(self.root, text=self.tr("task_clear_btn"), command=self._clear_finished_tasks)

        # 4. Footer Bar: Сохранение: D:\Videos  ...  2 активные задачи
        footer_frame = ttk.Frame(self.workbench_view, style="Canvas.TFrame")
        footer_frame.pack(fill=tk.X, pady=(4, 0))

        self.footer_dest_lbl = ttk.Label(
            footer_frame,
            text=f"{self.tr('dest_prefix')} {self.output_dir_var.get()}",
            style="Footer.TLabel",
        )
        self.footer_dest_lbl.pack(side=tk.LEFT)

        self.summary_label = ttk.Label(
            footer_frame,
            textvariable=self.summary_var,
            style="Footer.TLabel",
        )
        self.summary_label.pack(side=tk.RIGHT)

        # -------------------------------------------------------------
        # VIEW 2: INTEGRATED SETTINGS (In-Window Unified Theme Cards)
        # -------------------------------------------------------------
        self.settings_view = ttk.Frame(self.views_container, style="Canvas.TFrame", padding="20 16 20 16")

        set_header = ttk.Frame(self.settings_view, style="Canvas.TFrame")
        set_header.pack(fill=tk.X, pady=(0, 16))

        self.settings_title_lbl = ttk.Label(
            set_header,
            text=self.tr("settings_view_title"),
            style="HeaderTitle.TLabel",
        )
        self.settings_title_lbl.pack(side=tk.LEFT)

        self.btn_set_close = ttk.Button(
            set_header,
            text=self.tr("settings_cancel"),
            command=self.show_workbench,
            style="SettingsClose.TButton",
            cursor="hand2",
        )
        self.btn_set_close.pack(side=tk.RIGHT)

        # Section 1: General (Language & Theme)
        self.sec_general = ttk.Frame(self.settings_view, style="Card.TFrame", padding="14 12 14 12")
        self.sec_general.pack(fill=tk.X, pady=(0, 12))

        self.lbl_sec_general_title = ttk.Label(self.sec_general, text=self.tr("settings_sec_general"), style="SettingsSecTitle.TLabel")
        self.lbl_sec_general_title.pack(anchor=tk.W, pady=(0, 8))

        g_box = ttk.Frame(self.sec_general, style="Surface.TFrame")
        g_box.pack(fill=tk.X)

        self.lbl_set_lang = ttk.Label(g_box, text=self.tr("setting_lang"), style="SettingsLabel.TLabel")
        self.lbl_set_lang.pack(side=tk.LEFT, padx=(0, 8))
        self.set_lang_combo = ttk.Combobox(
            g_box,
            state="readonly",
            values=["Русский", "English"],
            width=16,
        )
        self.set_lang_combo.set("Русский" if self.current_lang == "ru" else "English")
        self.set_lang_combo.pack(side=tk.LEFT, padx=(0, 24))
        self.set_lang_combo.bind("<<ComboboxSelected>>", lambda e: self._on_settings_lang_change())

        self.lbl_set_theme = ttk.Label(g_box, text=self.tr("setting_theme"), style="SettingsLabel.TLabel")
        self.lbl_set_theme.pack(side=tk.LEFT, padx=(0, 8))
        self.set_theme_combo = ttk.Combobox(
            g_box,
            state="readonly",
            values=[self.tr("setting_theme_dark"), self.tr("setting_theme_light")],
            width=24,
        )
        self.set_theme_combo.set(self.tr("setting_theme_dark") if self.current_theme == "dark" else self.tr("setting_theme_light"))
        self.set_theme_combo.pack(side=tk.LEFT)
        self.set_theme_combo.bind("<<ComboboxSelected>>", lambda e: self._on_settings_theme_change())

        # Section 2: Storage & Automation
        self.sec_storage = ttk.Frame(self.settings_view, style="Card.TFrame", padding="14 12 14 12")
        self.sec_storage.pack(fill=tk.X, pady=(0, 12))

        self.lbl_sec_storage_title = ttk.Label(self.sec_storage, text=self.tr("settings_sec_storage"), style="SettingsSecTitle.TLabel")
        self.lbl_sec_storage_title.pack(anchor=tk.W, pady=(0, 8))

        self.lbl_set_folder = ttk.Label(self.sec_storage, text=self.tr("setting_folder"), style="SettingsLabel.TLabel")
        self.lbl_set_folder.pack(anchor=tk.W, pady=(0, 4))
        s_box = ttk.Frame(self.sec_storage, style="Surface.TFrame")
        s_box.pack(fill=tk.X, pady=(0, 6))
        self.set_folder_entry = ttk.Entry(s_box, textvariable=self.output_dir_var, style="SettingsEntry.TEntry")
        self.set_folder_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 8))
        self.set_folder_btn = ttk.Button(s_box, text=self.tr("browse_btn"), command=self._browse_directory, style="SettingsBrowse.TButton", width=10, cursor="hand2")
        self.set_folder_btn.pack(side=tk.RIGHT)

        self.set_clip_chk = ttk.Checkbutton(
            self.sec_storage,
            text=self.tr("setting_clipboard"),
            variable=self.clipboard_watch_var,
            style="SettingsCheck.TCheckbutton",
        )
        self.set_clip_chk.pack(anchor=tk.W)

        # Section 3: Network & Authentication
        self.sec_network = ttk.Frame(self.settings_view, style="Card.TFrame", padding="14 12 14 12")
        self.sec_network.pack(fill=tk.X, pady=(0, 12))

        self.lbl_sec_network_title = ttk.Label(self.sec_network, text=self.tr("settings_sec_network"), style="SettingsSecTitle.TLabel")
        self.lbl_sec_network_title.pack(anchor=tk.W, pady=(0, 8))

        self.lbl_set_cookies = ttk.Label(self.sec_network, text=self.tr("setting_cookies"), style="SettingsLabel.TLabel")
        self.lbl_set_cookies.pack(anchor=tk.W, pady=(0, 4))
        net_box = ttk.Frame(self.sec_network, style="Surface.TFrame")
        net_box.pack(fill=tk.X, pady=(0, 2))
        self.set_cookie_entry = ttk.Entry(net_box, textvariable=self.cookie_var, style="SettingsEntry.TEntry")
        self.set_cookie_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 8))
        self.set_cookie_clear_btn = ttk.Button(net_box, text=self.tr("clear_btn"), command=self._clear_cookies, style="SettingsBrowse.TButton", width=9, cursor="hand2")
        self.set_cookie_clear_btn.pack(side=tk.RIGHT, padx=(6, 0))
        self.set_cookie_btn = ttk.Button(net_box, text=self.tr("browse_btn"), command=self._browse_cookies, style="SettingsBrowse.TButton", width=10, cursor="hand2")
        self.set_cookie_btn.pack(side=tk.RIGHT)
        self.lbl_set_cookies_hint = ttk.Label(self.sec_network, text=self.tr("setting_cookies_hint"), style="SettingsHint.TLabel", wraplength=720)
        self.lbl_set_cookies_hint.pack(anchor=tk.W, pady=(0, 8))

        b_row = ttk.Frame(self.sec_network, style="Surface.TFrame")
        b_row.pack(fill=tk.X, pady=(0, 2))
        self.lbl_set_cookie_browser = ttk.Label(b_row, text=self.tr("setting_cookie_browser"), style="SettingsLabel.TLabel")
        self.lbl_set_cookie_browser.pack(side=tk.LEFT, padx=(0, 8))
        self.set_cookie_browser_combo = ttk.Combobox(
            b_row,
            state="readonly",
            values=self._cookie_browser_values(),
            width=22,
        )
        self.set_cookie_browser_combo.set(self._cookie_browser_label(self.cookie_browser_var.get()))
        self.set_cookie_browser_combo.pack(side=tk.LEFT)
        self.set_cookie_browser_combo.bind("<<ComboboxSelected>>", lambda e: self._on_settings_browser_change())
        self.lbl_set_cookie_browser_hint = ttk.Label(
            self.sec_network,
            text=self.tr("setting_cookie_browser_hint"),
            style="SettingsHint.TLabel",
            wraplength=720,
        )
        self.lbl_set_cookie_browser_hint.pack(anchor=tk.W, pady=(2, 8))

        self.lbl_set_referer = ttk.Label(self.sec_network, text=self.tr("setting_referer"), style="SettingsLabel.TLabel")
        self.lbl_set_referer.pack(anchor=tk.W, pady=(0, 4))
        self.set_referer_entry = ttk.Entry(self.sec_network, textvariable=self.referer_var, style="SettingsEntry.TEntry")
        self.set_referer_entry.pack(fill=tk.X, pady=(0, 2))
        self.lbl_set_referer_hint = ttk.Label(self.sec_network, text=self.tr("setting_referer_hint"), style="SettingsHint.TLabel")
        self.lbl_set_referer_hint.pack(anchor=tk.W)

        # Section 4: Concurrency & Engine
        self.sec_engine = ttk.Frame(self.settings_view, style="Card.TFrame", padding="14 12 14 12")
        self.sec_engine.pack(fill=tk.X, pady=(0, 12))

        self.lbl_sec_engine_title = ttk.Label(self.sec_engine, text=self.tr("settings_sec_engine"), style="SettingsSecTitle.TLabel")
        self.lbl_sec_engine_title.pack(anchor=tk.W, pady=(0, 6))

        eng_row = ttk.Frame(self.sec_engine, style="Surface.TFrame")
        eng_row.pack(fill=tk.X, pady=(0, 4))
        self.lbl_engine_ver = ttk.Label(
            eng_row,
            text=self.tr("setting_engine_version", ver=get_ytdlp_version()),
            style="SettingsLabel.TLabel",
        )
        self.lbl_engine_ver.pack(side=tk.LEFT)
        self.btn_update_engine = ttk.Button(
            eng_row,
            text=self.tr("btn_update_engine"),
            command=self._on_update_engine_click,
            style="SettingsBrowse.TButton",
            cursor="hand2",
        )
        self.btn_update_engine.pack(side=tk.RIGHT)

        app_upd_row = ttk.Frame(self.sec_engine, style="Surface.TFrame")
        app_upd_row.pack(fill=tk.X, pady=(0, 6))
        self.lbl_app_ver = ttk.Label(
            app_upd_row,
            text=self.tr("setting_app_version", ver=__version__),
            style="SettingsLabel.TLabel",
        )
        self.lbl_app_ver.pack(side=tk.LEFT)
        self.btn_check_app_update = ttk.Button(
            app_upd_row,
            text=self.tr("btn_check_app_update"),
            command=self._on_app_update_action,
            style="SettingsBrowse.TButton",
            cursor="hand2",
        )
        self.btn_check_app_update.pack(side=tk.RIGHT)

        self.lbl_threads_recume = ttk.Label(self.sec_engine, text=self.tr("setting_threads_recume"), style="SettingsHint.TLabel")
        self.lbl_threads_recume.pack(anchor=tk.W, pady=(0, 2))
        self.lbl_threads_yt = ttk.Label(self.sec_engine, text=self.tr("setting_threads_yt"), style="SettingsHint.TLabel")
        self.lbl_threads_yt.pack(anchor=tk.W, pady=(0, 2))
        self.lbl_threads_live = ttk.Label(self.sec_engine, text=self.tr("setting_threads_live"), style="SettingsHint.TLabel")
        self.lbl_threads_live.pack(anchor=tk.W)

        # Restore persistent history & initial queue rendering
        self._restore_history()
        self._history_loaded = True
        self._render_queue()
        self.url_entry.focus_set()
    def _set_queue_filter(self, mode: str) -> None:
        self.queue_filter_mode = mode
        self.btn_tab_all.configure(style="FilterActive.TButton" if mode == "all" else "FilterInactive.TButton")
        self.btn_tab_active.configure(style="FilterActive.TButton" if mode == "active" else "FilterInactive.TButton")
        self.btn_tab_history.configure(style="FilterActive.TButton" if mode == "history" else "FilterInactive.TButton")
        self._render_queue()

    def _render_queue(self) -> None:
        for child in self.queue_items_frame.winfo_children():
            child.destroy()

        filter_mode = getattr(self, "queue_filter_mode", "all")
        tasks_to_show = []
        for t_id, task in self.tasks.items():
            if filter_mode == "active" and task.is_finished:
                continue
            if filter_mode == "history" and not task.is_finished:
                continue
            tasks_to_show.append(task)

        if not tasks_to_show:
            empty_lbl = ttk.Label(
                self.queue_items_frame,
                text=self.tr("queue_empty"),
                style="QueueEmpty.TLabel",
                padding="20 30 20 30",
            )
            empty_lbl.pack(fill=tk.BOTH, expand=True)
            self._update_footer_telemetry()
            return

        for task in reversed(tasks_to_show):
            t_frame = ttk.Frame(self.queue_items_frame, style="TaskCard.TFrame", padding="10 8 10 8")
            t_frame.pack(fill=tk.X, pady=(0, 6))

            r1 = ttk.Frame(t_frame, style="TaskCard.TFrame")
            r1.pack(fill=tk.X)

            file_missing = bool(
                task.is_finished
                and not task.was_cancelled
                and not task.error_message
                and task.produced_file
                and not os.path.exists(task.produced_file)
            )
            if task.cancel_event.is_set() and not task.is_finished:
                icon_lbl = ttk.Label(r1, text="…", style="TaskDlIcon.TLabel")
            elif getattr(task, "is_waiting", False) and not task.is_finished:
                icon_lbl = ttk.Label(r1, text="○", style="TaskDlIcon.TLabel")
            elif task.is_live and not task.is_finished:
                icon_lbl = ttk.Label(r1, text="((•))", style="TaskLiveIcon.TLabel")
            elif task.is_finished and not task.was_cancelled and not task.error_message and not file_missing:
                icon_lbl = ttk.Label(r1, text="✔", style="TaskDoneIcon.TLabel")
            elif task.was_cancelled or task.error_message or file_missing:
                icon_lbl = ttk.Label(r1, text="✕", style="TaskErrorIcon.TLabel")
            else:
                icon_lbl = ttk.Label(r1, text="↓", style="TaskDlIcon.TLabel")
            icon_lbl.pack(side=tk.LEFT, padx=(0, 8))

            title_txt = task.filename or task.stream_slug or f"Task #{task.task_id}"
            display_title = (title_txt[:63] + "…") if len(title_txt) > 64 else title_txt

            # Pack right-side action buttons BEFORE expanding title_lbl so long titles never clip buttons
            if task.cancel_event.is_set() and not task.is_finished:
                ttk.Label(r1, text=task.status, style="TaskMeta.TLabel").pack(side=tk.RIGHT)
            elif getattr(task, "is_waiting", False) and not task.is_finished:
                wait_badge = ttk.Label(r1, text=self.tr("waiting_badge"), style="TaskPct.TLabel")
                wait_badge.pack(side=tk.RIGHT, padx=(8, 0))
                btn_lbl = self.tr("finish_save_btn") if task.downloaded_bytes > 0 else self.tr("task_cancel_btn")
                stop_btn = ttk.Button(
                    r1,
                    text=btn_lbl,
                    style="TaskStop.TButton",
                    command=lambda tid=task.task_id: self._cancel_task_by_id(tid),
                )
                stop_btn.bind("<ButtonPress-1>", self._queue_press, add="+")
                stop_btn.bind("<ButtonRelease-1>", self._queue_release, add="+")
                stop_btn.pack(side=tk.RIGHT)
            elif task.is_live and not task.is_finished:
                rec_badge = ttk.Label(r1, text=self.tr("rec_badge"), style="TaskRecBadge.TLabel")
                rec_badge.pack(side=tk.RIGHT, padx=(8, 0))
                stop_btn = ttk.Button(
                    r1,
                    text=self.tr("finish_save_btn"),
                    style="TaskStop.TButton",
                    command=lambda tid=task.task_id: self._cancel_task_by_id(tid),
                )
                stop_btn.bind("<ButtonPress-1>", self._queue_press, add="+")
                stop_btn.bind("<ButtonRelease-1>", self._queue_release, add="+")
                stop_btn.pack(side=tk.RIGHT)
            elif not task.is_finished:
                pct = task.percent if task.percent is not None else 0.0
                pct_lbl = ttk.Label(r1, text=f"{pct:.0f}%", style="TaskPct.TLabel")
                pct_lbl.pack(side=tk.RIGHT, padx=(8, 0))
                pause_btn = ttk.Button(
                    r1,
                    text=self.tr("task_cancel_btn"),
                    style="TaskStop.TButton",
                    command=lambda tid=task.task_id: self._cancel_task_by_id(tid),
                )
                pause_btn.bind("<ButtonPress-1>", self._queue_press, add="+")
                pause_btn.bind("<ButtonRelease-1>", self._queue_release, add="+")
                pause_btn.pack(side=tk.RIGHT)
            else:
                del_btn = ttk.Button(
                    r1,
                    text="✕",
                    width=2,
                    style="TaskDelete.TButton",
                    cursor="hand2",
                    command=lambda tid=task.task_id: self._remove_task_by_id(tid),
                )
                del_btn.pack(side=tk.RIGHT, padx=(6, 0))
                if task.produced_file and os.path.exists(task.produced_file):
                    open_btn = ttk.Button(
                        r1,
                        text=self.tr("btn_open"),
                        style="TaskOpen.TButton",
                        command=lambda p=task.produced_file: self._open_filepath(p),
                    )
                    open_btn.pack(side=tk.RIGHT, padx=(6, 0))

            title_lbl = ttk.Label(r1, text=display_title, style="TaskTitle.TLabel")
            title_lbl.pack(side=tk.LEFT, fill=tk.X, expand=True)

            r2 = ttk.Frame(t_frame, style="TaskCard.TFrame")
            r2.pack(fill=tk.X, pady=(2, 0))

            if task.is_finished and task.produced_file and not os.path.exists(task.produced_file) and not task.was_cancelled and not task.error_message:
                meta_txt = self.tr("file_deleted_lbl")
            elif getattr(task, "is_waiting", False) and not task.is_finished:
                meta_txt = self.tr("waiting_live_meta")
            elif task.is_live and not task.is_finished:
                elapsed = int(time.time() - task.live_start_time) if task.live_start_time else 0
                em, es = divmod(elapsed, 60)
                mb = task.downloaded_bytes / (1024 * 1024)
                meta_txt = f"{self.tr('recording_lbl')} · {em:02d}:{es:02d} · {mb:.1f} MB"
            elif not task.is_finished:
                pct = task.percent if task.percent is not None else 0.0
                spd = (task.speed / (1024 * 1024)) if task.speed else 0.0
                eta_str = f"{int(task.eta // 60):02d}:{int(task.eta % 60):02d}" if task.eta else "--:--"
                meta_txt = f"{pct:.1f}% · {spd:.1f} MB/s · {self.tr('left_lbl')} {eta_str}"
            elif task.was_cancelled:
                meta_txt = self.tr("menu_cancel")
            elif task.error_message:
                meta_txt = task.error_message[:40]
            else:
                mb = task.downloaded_bytes / (1024 * 1024)
                meta_txt = f"{self.tr('finished_lbl')} · {mb:.1f} MB" if mb > 0 else self.tr("finished_lbl")

            sub_lbl = ttk.Label(r2, text=meta_txt, style="TaskMeta.TLabel")
            sub_lbl.pack(side=tk.LEFT, padx=(22, 0))

            if not task.is_finished and not task.is_live:
                r3 = ttk.Frame(t_frame, style="TaskCard.TFrame")
                r3.pack(fill=tk.X, pady=(4, 0), padx=(22, 0))
                pbar = ttk.Progressbar(r3, mode="determinate", style="TaskMini.Horizontal.TProgressbar")
                pbar["value"] = task.percent if task.percent is not None else 0.0
                pbar.pack(fill=tk.X)

        self._update_footer_telemetry()

    def _update_footer_telemetry(self) -> None:
        active_count = sum(1 for t in self.tasks.values() if not t.is_finished)
        total_speed_mb = sum((t.speed or 0.0) for t in self.tasks.values() if not t.is_finished) / (1024 * 1024)
        if hasattr(self, "summary_label"):
            if total_speed_mb > 0:
                self.summary_var.set(f"{self.tr('footer_active_fmt', count=active_count)} · {self.tr('footer_speed_fmt', speed=total_speed_mb)}")
            else:
                self.summary_var.set(self.tr("footer_active_fmt", count=active_count))

    def _remove_task_by_id(self, task_id: int) -> None:
        task = self.tasks.pop(task_id, None)
        if not task:
            return
        if not task.is_finished:
            task.cancel_event.set()
        if hasattr(self, "tree") and self.tree.exists(str(task_id)):
            self.tree.delete(str(task_id))
        self.save_config()
        self._render_queue()

    def _cancel_task_by_id(self, task_id: int) -> None:
        task = self.tasks.get(task_id)
        if task and not task.is_finished:
            task.cancel_event.set()
            task.status = self.tr("msg_finalizing") if task.is_live else self.tr("msg_cancelling")
            self.status_var.set(task.status)
            self._render_queue()

    def _open_filepath(self, filepath: str) -> None:
        if os.path.exists(filepath):
            try:
                os.startfile(filepath)
            except Exception:
                pass

    _COOKIE_BROWSERS = ("none", "firefox", "chrome", "edge", "brave", "opera", "vivaldi")

    def _cookie_browser_label(self, code: str) -> str:
        clean = (code or "none").strip().lower()
        if clean == "none" or clean not in self._COOKIE_BROWSERS:
            return self.tr("cookie_browser_none")
        return clean.capitalize()

    def _cookie_browser_values(self) -> list[str]:
        return [self._cookie_browser_label(b) for b in self._COOKIE_BROWSERS]

    def _get_cookie_browser(self) -> str | None:
        val = (self.cookie_browser_var.get() or "").strip().lower()
        return None if (not val or val == "none") else val

    def _on_settings_browser_change(self) -> None:
        val = self.set_cookie_browser_combo.get().strip().lower()
        chosen = "none"
        for b in self._COOKIE_BROWSERS:
            if b != "none" and val == b:
                chosen = b
                break
        self.cookie_browser_var.set(chosen)
        self.save_config()

    def _on_settings_lang_change(self) -> None:
        val = self.set_lang_combo.get()
        chosen = "en" if "English" in val else "ru"
        self.set_language(chosen)

    def _on_settings_theme_change(self) -> None:
        val = self.set_theme_combo.get()
        chosen = "light" if ("Light" in val or "Светлая" in val) else "dark"
        self.set_theme(chosen)

    def _retranslate_ui(self, old_lang: str) -> None:
        self.root.title(self.tr("app_title"))
        self.title_label.configure(text=self.tr("header_title"))
        self.subtitle_label.configure(text=f" {self.tr('header_subtitle')}")
        self.btn_nav_settings.configure(text=self.tr("nav_settings"))
        self.lbl_sec_new.configure(text=self.tr("sec_new_download"))
        self.fetch_btn.configure(text=self.tr("analyze_btn"))

        self.btn_mode_mp4.configure(text=self.tr("mode_video_btn"))
        self.btn_mode_mp3.configure(text=self.tr("mode_audio_btn"))
        self.download_btn.configure(text=self._current_download_btn_text())
        cancel_txt = self.tr("finish_save_btn") if self.is_live else self.tr("cancel_btn")
        self.cancel_btn.configure(text=cancel_txt)

        self.lbl_card_quality.configure(
            text=self.tr("field_bitrate_short") if self._is_mp3_mode() else self.tr("field_quality_short")
        )
        self._refresh_quality_combo()
        self.mgr_title_lbl.configure(text=self.tr("sec_queue"))
        self.mgr_frame.configure(text=self.tr("deck2_title"))
        self.btn_tab_all.configure(text=self.tr("filter_all"))
        self.btn_tab_active.configure(text=self.tr("filter_active"))
        self.btn_tab_history.configure(text=self.tr("filter_history"))
        if hasattr(self, "btn_clear_history"):
            self.btn_clear_history.configure(text=self.tr("btn_clear_history"))

        self.footer_dest_lbl.configure(text=f"{self.tr('dest_prefix')} {self.output_dir_var.get()}")

        # Settings
        self.settings_title_lbl.configure(text=self.tr("settings_view_title"))
        self.btn_set_close.configure(text=self.tr("settings_cancel"))
        if hasattr(self, "lbl_sec_general_title"):
            self.lbl_sec_general_title.configure(text=self.tr('settings_sec_general'))
        if hasattr(self, "lbl_sec_storage_title"):
            self.lbl_sec_storage_title.configure(text=self.tr('settings_sec_storage'))
        if hasattr(self, "lbl_sec_network_title"):
            self.lbl_sec_network_title.configure(text=self.tr('settings_sec_network'))
        if hasattr(self, "lbl_sec_engine_title"):
            self.lbl_sec_engine_title.configure(text=self.tr('settings_sec_engine'))
        self.lbl_set_lang.configure(text=self.tr("setting_lang"))
        self.lbl_set_theme.configure(text=self.tr("setting_theme"))
        self.lbl_set_folder.configure(text=self.tr("setting_folder"))
        self.set_clip_chk.configure(text=self.tr("setting_clipboard"))
        if hasattr(self, "card_live_start_chk"):
            self.card_live_start_chk.configure(text=self.tr("card_live_from_start"))
        if hasattr(self, "lbl_engine_ver"):
            self.lbl_engine_ver.configure(text=self.tr("setting_engine_version", ver=get_ytdlp_version()))
        if hasattr(self, "btn_update_engine"):
            self.btn_update_engine.configure(text=self.tr("btn_update_engine"))
        if hasattr(self, "lbl_app_ver"):
            self.lbl_app_ver.configure(text=self.tr("setting_app_version", ver=__version__))
        if hasattr(self, "btn_check_app_update"):
            upd = getattr(self, "_pending_app_update", None)
            if upd and upd.get("has_update"):
                self.btn_check_app_update.configure(text=self.tr("btn_apply_app_update", ver=upd["latest_version"]))
            else:
                self.btn_check_app_update.configure(text=self.tr("btn_check_app_update"))
        self.lbl_set_cookies.configure(text=self.tr("setting_cookies"))
        self.lbl_set_cookies_hint.configure(text=self.tr("setting_cookies_hint"))
        self.lbl_set_cookie_browser.configure(text=self.tr("setting_cookie_browser"))
        self.lbl_set_cookie_browser_hint.configure(text=self.tr("setting_cookie_browser_hint"))
        self.set_cookie_browser_combo.configure(values=self._cookie_browser_values())
        self.set_cookie_browser_combo.set(self._cookie_browser_label(self.cookie_browser_var.get()))
        self.lbl_set_referer.configure(text=self.tr("setting_referer"))
        self.lbl_set_referer_hint.configure(text=self.tr("setting_referer_hint"))
        self.set_folder_btn.configure(text=self.tr("browse_btn"))
        self.set_cookie_btn.configure(text=self.tr("browse_btn"))
        self.set_cookie_clear_btn.configure(text=self.tr("clear_btn"))
        self.lbl_threads_recume.configure(text=self.tr("setting_threads_recume"))
        self.lbl_threads_yt.configure(text=self.tr("setting_threads_yt"))
        self.lbl_threads_live.configure(text=self.tr("setting_threads_live"))
        self.set_theme_combo.configure(values=[self.tr("setting_theme_dark"), self.tr("setting_theme_light")])
        self.set_theme_combo.set(self.tr("setting_theme_dark") if self.current_theme == "dark" else self.tr("setting_theme_light"))

        # Comboboxes & StringVars
        old_sources = SOURCES_RU if old_lang == "ru" else SOURCES_EN
        new_sources = SOURCES_RU if self.current_lang == "ru" else SOURCES_EN
        curr_src = self.source_var.get()
        src_idx = 0
        if curr_src in old_sources:
            src_idx = old_sources.index(curr_src)
        self.source_var.set(new_sources[src_idx])
        self.source_combo.configure(values=new_sources)

        old_threads = THREADS_RU if old_lang == "ru" else THREADS_EN
        new_threads = THREADS_RU if self.current_lang == "ru" else THREADS_EN
        curr_thr = self.threads_var.get()
        thr_idx = 5
        if curr_thr in old_threads:
            thr_idx = old_threads.index(curr_thr)
        self.threads_var.set(new_threads[thr_idx])
        self.threads_combo.configure(values=new_threads)

        old_idle = TRANSLATIONS[old_lang].get("status_idle")
        if self.status_var.get() == old_idle or not self.status_var.get() or self.status_var.get() == "Вставьте ссылку на видео или трансляцию":
            self.status_var.set(self.tr("status_idle"))

        self._setup_cyrillic_and_context_menus()
        self._render_queue()

    def _safe_paste(self, widget: tk.Widget) -> str:
        now = time.time()
        if now - self._last_paste_time < 0.25:
            return "break"
        self._last_paste_time = now
        try:
            txt = self.root.clipboard_get()
        except tk.TclError:
            return "break"
        try:
            if widget.selection_present():
                widget.delete("sel.first", "sel.last")
        except tk.TclError:
            pass
        widget.insert(tk.INSERT, txt.strip())
        return "break"

    def _safe_cut(self, widget: tk.Widget) -> str:
        try:
            if widget.selection_present():
                txt = widget.selection_get()
                self.root.clipboard_clear()
                self.root.clipboard_append(txt)
                widget.delete("sel.first", "sel.last")
        except tk.TclError:
            pass
        return "break"

    def _setup_cyrillic_and_context_menus(self) -> None:
        def _on_key(event: tk.Event) -> str | None:
            if not (event.state & 0x4 or event.state & 0x20000 or event.state & 0x80):
                return None
            w = event.widget
            if not isinstance(w, (ttk.Entry, tk.Entry)):
                return None
            if event.keycode == 86 or getattr(event, "char", "") in ("v", "V", "м", "М"):
                return self._safe_paste(w)
            elif event.keycode == 67 or getattr(event, "char", "") in ("c", "C", "с", "С"):
                return self._exec_menu_copy()
            elif event.keycode == 88 or getattr(event, "char", "") in ("x", "X", "ч", "Ч"):
                return self._safe_cut(w)
            elif event.keycode == 65 or getattr(event, "char", "") in ("a", "A", "ф", "Ф"):
                w.select_range(0, tk.END)
                return "break"
            return None

        # Widget bindings run before Tk's class paste binding; bind_all runs too late.
        def bind_entries(parent):
            for child in parent.winfo_children():
                if isinstance(child, (ttk.Entry, tk.Entry)):
                    child.bind("<KeyPress>", _on_key)
                bind_entries(child)
        bind_entries(self.root)

        self.context_menu = tk.Menu(self.root, tearoff=0)
        self.context_menu.add_command(label=self.tr("menu_cut"), command=self._exec_menu_cut)
        self.context_menu.add_command(label=self.tr("menu_copy"), command=self._exec_menu_copy)
        self.context_menu.add_command(label=self.tr("menu_paste"), command=self._exec_menu_paste)
        self.context_menu.add_separator()
        self.context_menu.add_command(label=self.tr("menu_select_all"), command=self._exec_menu_select_all)

        def _show_menu(event: tk.Event) -> None:
            w = event.widget
            if isinstance(w, (ttk.Entry, tk.Entry)):
                w.focus_set()
                self.context_menu.tk_popup(event.x_root, event.y_root)

        self.root.bind_class("TEntry", "<Button-3>", _show_menu)
        self.root.bind_class("Entry", "<Button-3>", _show_menu)

    def _exec_menu_paste(self) -> None:
        w = self.root.focus_get()
        if isinstance(w, (ttk.Entry, tk.Entry)):
            self._safe_paste(w)

    def _exec_menu_copy(self) -> None:
        w = self.root.focus_get()
        if isinstance(w, (ttk.Entry, tk.Entry)):
            try:
                if w.selection_present():
                    self.root.clipboard_clear()
                    self.root.clipboard_append(w.selection_get())
            except tk.TclError:
                pass

    def _exec_menu_cut(self) -> None:
        w = self.root.focus_get()
        if isinstance(w, (ttk.Entry, tk.Entry)):
            self._safe_cut(w)

    def _exec_menu_select_all(self) -> None:
        w = self.root.focus_get()
        if isinstance(w, (ttk.Entry, tk.Entry)):
            w.selection_range(0, tk.END)

    def _on_url_entry_paste(self, event: tk.Event) -> str:
        return self._safe_paste(self.url_entry)

    def _detect_source_from_url(self, url: str) -> str:
        return detect_source_name(url)

    def _apply_source_preset(self, src: str) -> None:
        if src in ("Twitch Live", "Live Stream (HLS)", "Прямая трансляция (Live HLS)", "Live Broadcast (HLS)"):
            self.is_live = True
            self.download_btn.configure(text=self._current_download_btn_text())
            self.cancel_btn.configure(text=self.tr("finish_save_btn"))
            thr = THREADS_RU[0] if self.current_lang == "ru" else THREADS_EN[0]
            self.threads_var.set(thr)
            self.details_var.set(self.tr("hint_preset_live"))
        elif "YouTube" in src:
            self.is_live = False
            self.download_btn.configure(text=self._current_download_btn_text())
            self.cancel_btn.configure(text=self.tr("cancel_btn"))
            thr = THREADS_RU[5] if self.current_lang == "ru" else THREADS_EN[5]
            self.threads_var.set(thr)
            self.details_var.set(self.tr("hint_preset_youtube"))
        elif "Protected" in src or "Защищенный" in src:
            self.is_live = False
            self.download_btn.configure(text=self._current_download_btn_text())
            self.cancel_btn.configure(text=self.tr("cancel_btn"))
            thr = THREADS_RU[1] if self.current_lang == "ru" else THREADS_EN[1]
            self.threads_var.set(thr)
            self.details_var.set(self.tr("hint_preset_recume"))
        else:
            self.is_live = False
            self.download_btn.configure(text=self._current_download_btn_text())
            self.cancel_btn.configure(text=self.tr("cancel_btn"))
            self.details_var.set("")
        self._update_filename_suggestion()

    def _on_source_change(self) -> None:
        src = self.source_var.get()
        if src.startswith("Автоопределение") or src.startswith("⚡ Автоопределение") or src.startswith("Auto-detect"):
            u = self.url_var.get().strip()
            if u:
                detected = self._detect_source_from_url(u)
                self._apply_source_preset(detected)
            else:
                self.is_live = False
                self.download_btn.configure(text=self._current_download_btn_text())
                self.cancel_btn.configure(text=self.tr("cancel_btn"))
                self.details_var.set("")
        else:
            self._apply_source_preset(src)

    def _is_mp3_mode(self) -> bool:
        return self.output_format_var.get() == "mp3"

    def _current_download_btn_text(self) -> str:
        if self._is_mp3_mode():
            return self.tr("download_mp3_btn")
        return self.tr("record_btn") if self.is_live else self.tr("download_btn")

    def _audio_bitrate_options(self) -> list[str]:
        return list(AUDIO_BITRATES_RU if self.current_lang == "ru" else AUDIO_BITRATES_EN)

    def _selected_audio_bitrate(self) -> str:
        val = self.quality_var.get()
        for rate in ("320", "192", "128"):
            if rate in val:
                return f"{rate}k"
        return "192k"

    def _refresh_quality_combo(self, select_default: bool = False) -> None:
        if self._is_mp3_mode():
            opts = self._audio_bitrate_options()
            curr = self.quality_var.get()
            self.quality_combo.configure(values=opts)
            matched = next((o for o in opts if any(r in curr and r in o for r in ("320", "192", "128"))), None)
            if matched and not select_default:
                self.quality_var.set(matched)
            else:
                self.quality_combo.current(1)  # 192 kbps standard
            return

        best_label = "Лучшее качество (Best)" if self.current_lang == "ru" else "Best Quality"
        worst_label = "Худшее качество (Worst)" if self.current_lang == "ru" else "Worst Quality"
        if self.extracted_formats:
            combo_values = [best_label]
            seen_labels = set()
            for f in self.extracted_formats:
                label = f["label"]
                bw = f.get("bandwidth")
                if bw:
                    label += f" ({bw // 1000} kbps)"
                if label not in seen_labels:
                    seen_labels.add(label)
                    combo_values.append(label)
            combo_values.append(worst_label)
            self.quality_combo.configure(values=combo_values)
            if select_default and len(combo_values) > 1:
                self.quality_combo.current(1)
            elif self._saved_video_quality in combo_values:
                self.quality_var.set(self._saved_video_quality)
            elif self.quality_var.get() not in combo_values:
                self.quality_combo.current(1 if len(combo_values) > 1 else 0)
        else:
            combo_values = [best_label, worst_label]
            self.quality_combo.configure(values=combo_values)
            if self._saved_video_quality and self._saved_video_quality not in self._audio_bitrate_options():
                self.quality_var.set(self._saved_video_quality)
            elif self.quality_var.get() not in combo_values:
                self.quality_combo.current(0)

    def _update_card_meta(self) -> None:
        u = self.url_var.get().strip()
        fmt_tag = "MP3" if self._is_mp3_mode() else "MP4"
        if self._last_duration is not None or self.extracted_formats:
            dur = self._last_duration
            dur_str = f"{int(dur // 60)}:{int(dur % 60):02d}" if dur else ("Live" if self.is_live else ("Audio" if self._is_mp3_mode() else "VOD"))
            src_name = self._fetched_source or (detect_source_name(u) if u else "Stream")
            self.card_meta_label.configure(text=f"{src_name} · {dur_str} · {fmt_tag}")
        elif u:
            src_name = detect_source_name(u)
            mode_tag = "Audio" if self._is_mp3_mode() else ("Live" if self.is_live else fmt_tag)
            self.card_meta_label.configure(text=f"{src_name} · {mode_tag}")
        else:
            self.card_meta_label.configure(text=self.tr("card_default_meta"))

    def _sync_card_live_options(self) -> None:
        if not hasattr(self, "card_live_start_chk"):
            return
        url = self.url_var.get().strip()
        show = bool(self.is_live and not self._is_mp3_mode() and url and not is_live_cam_url(url))
        is_packed = self.card_live_start_chk.winfo_manager() == "pack"
        if show:
            if not is_packed:
                self.card_live_start_chk.pack(side=tk.LEFT, padx=(6, 0))
        else:
            if is_packed:
                self.card_live_start_chk.pack_forget()

    def set_output_format(self, fmt: str) -> None:
        if fmt not in ("mp4", "mp3") or fmt == self.output_format_var.get():
            return
        if fmt == "mp3":
            curr_q = self.quality_var.get()
            if curr_q and curr_q not in AUDIO_BITRATES_RU and curr_q not in AUDIO_BITRATES_EN:
                self._saved_video_quality = curr_q
        self.output_format_var.set(fmt)
        self.btn_mode_mp4.configure(style="ModeActive.TButton" if fmt == "mp4" else "ModeInactive.TButton")
        self.btn_mode_mp3.configure(style="ModeActive.TButton" if fmt == "mp3" else "ModeInactive.TButton")
        self.lbl_card_quality.configure(
            text=self.tr("field_bitrate_short") if fmt == "mp3" else self.tr("field_quality_short")
        )
        self._refresh_quality_combo(select_default=(fmt == "mp3"))
        self.download_btn.configure(text=self._current_download_btn_text())
        self._sync_card_live_options()
        self._update_card_meta()

        # Preserve analyzed title stem while swapping extension (.mp4 <-> .mp3)
        cur_name = self.filename_var.get().strip()
        if cur_name:
            stem, existing_ext = os.path.splitext(cur_name)
            if existing_ext.lower() in (".mp4", ".mp3"):
                self.filename_var.set(f"{stem}.{fmt}")
            else:
                self._update_filename_suggestion()
        else:
            self._update_filename_suggestion()


    def _show_card(self) -> None:
        if not getattr(self, "_card_visible", False):
            if hasattr(self, "card_frame") and hasattr(self, "q_head"):
                self.card_frame.pack(fill=tk.X, pady=(0, 16), before=self.q_head)
                self._card_visible = True

    def _hide_card(self) -> None:
        if getattr(self, "_card_visible", False):
            if hasattr(self, "card_frame"):
                self.card_frame.pack_forget()
                self._card_visible = False
                self._reset_card_preview()

    def _reset_card_preview(self) -> None:
        if hasattr(self, "lbl_film_icon"):
            try:
                self.lbl_film_icon.configure(image="", text="▶")
            except Exception:
                pass
        self._preview_photo = None

    def _fetch_preview_thumbnail(self, data: Any, url: str) -> None:
        thumb_url = None
        if isinstance(data, dict):
            thumb_url = data.get("thumbnail")
        if not thumb_url and url:
            import re
            m = re.search(r"(?:v=|\/|youtu\.be\/|shorts\/)([a-zA-Z0-9_-]{11})", url)
            if m:
                thumb_url = f"https://img.youtube.com/vi/{m.group(1)}/hqdefault.jpg"

        if not thumb_url:
            return

        def _worker():
            try:
                import io
                import urllib.request
                from PIL import Image, ImageTk

                req = urllib.request.Request(
                    thumb_url,
                    headers={"User-Agent": DEFAULT_USER_AGENT},
                )
                with urllib.request.urlopen(req, timeout=3.0) as resp:
                    raw_data = resp.read()

                img = Image.open(io.BytesIO(raw_data))
                img = img.convert("RGB")
                img = img.resize((56, 36), Image.Resampling.LANCZOS)

                def _apply():
                    try:
                        if getattr(self, "_card_visible", False):
                            self._preview_photo = ImageTk.PhotoImage(img)
                            self.lbl_film_icon.configure(image=self._preview_photo, text="")
                    except Exception:
                        pass

                self._safe_after(_apply)
            except Exception:
                pass

        threading.Thread(target=_worker, daemon=True).start()

    def _on_url_change(self) -> None:
        self.is_live = False
        self.live_start_time = None
        self._watch_mode_ready = False
        self.live_from_start_var.set(False)
        self.extracted_formats = []
        self._last_duration = None
        self._fetched_title = None
        self._fetched_source = None
        raw_u = self.url_var.get().strip()
        u = raw_u.lower()

        current_src = self.source_var.get()
        if current_src.startswith("Автоопределение") or current_src.startswith("⚡ Автоопределение") or current_src.startswith("Auto-detect"):
            detected = self._detect_source_from_url(raw_u) if raw_u else "Direct Link (HLS / MP4)"
            self._apply_source_preset(detected)
        elif is_protected_cdn_url(u):
            self.threads_var.set(THREADS_RU[1] if self.current_lang == "ru" else THREADS_EN[1])

        if not (self.download_thread and self.download_thread.is_alive()):
            self.download_btn.configure(text=self._current_download_btn_text())

        # A new URL must be analyzed before showing the verified indicator.
        self.card_check_label.pack_forget()
        if hasattr(self, "status_label"):
            self.status_label.configure(style="Status.TLabel")
        if not (self.download_thread and self.download_thread.is_alive()):
            self.status_var.set(self.tr("status_idle"))

        # Show card if non-empty URL, hide if empty
        if raw_u:
            self._show_card()
            slug = extract_stream_slug(raw_u) or "Stream"
            src_label = self._detect_source_from_url(raw_u)
            if "YouTube" in src_label:
                self.card_title_label.configure(text="YouTube Video")
                self._fetch_preview_thumbnail({}, raw_u)
            else:
                self.card_title_label.configure(text=f"{src_label}: {slug}")
            self._update_card_meta()
        else:
            self._hide_card()
            self.card_title_label.configure(text=self.tr("card_default_title"))
            self.card_meta_label.configure(text=self.tr("card_default_meta"))

        self._sync_card_live_options()
        self._update_filename_suggestion()
    def _browse_cookies(self) -> None:
        p = filedialog.askopenfilename(
            title="Cookies (cookies.txt)",
            filetypes=[("Text files", "*.txt"), ("All files", "*.*")],
            parent=self.root,
        )
        if p:
            self.cookie_var.set(p)
            self.save_config()

    def _clear_cookies(self) -> None:
        self.cookie_var.set("")
        self.save_config()

    def _on_update_engine_click(self) -> None:
        if hasattr(self, "btn_update_engine"):
            self.btn_update_engine.configure(state=tk.DISABLED)
        if hasattr(self, "lbl_engine_ver"):
            self.lbl_engine_ver.configure(text=self.tr("engine_updating"))

        def _worker() -> None:
            try:
                res = update_ytdlp_engine()
                if res.get("updated"):
                    msg = self.tr("engine_updated_restart", ver=res.get("new_version", ""))
                else:
                    msg = self.tr("engine_up_to_date", ver=res.get("old_version", ""))
                self._safe_after(self._on_engine_update_done, msg)
            except Exception as exc:
                self._safe_after(self._on_engine_update_done, self.tr("engine_update_err", err=str(exc)[:80]))

        threading.Thread(target=_worker, daemon=True).start()

    def _on_engine_update_done(self, msg: str) -> None:
        if hasattr(self, "lbl_engine_ver"):
            self.lbl_engine_ver.configure(text=msg)
        if hasattr(self, "btn_update_engine"):
            self.btn_update_engine.configure(state=tk.NORMAL)

    def _check_app_update_async(self, manual: bool = False) -> None:
        if manual:
            if hasattr(self, "btn_check_app_update"):
                self.btn_check_app_update.configure(state=tk.DISABLED)
            if hasattr(self, "lbl_app_ver"):
                self.lbl_app_ver.configure(text=self.tr("app_checking_update"))

        def _worker() -> None:
            try:
                res = check_app_update()
                self._safe_after(self._on_app_update_checked, res, manual)
            except Exception as exc:
                if manual:
                    self._safe_after(
                        self._on_app_update_check_err,
                        self.tr("app_update_err", err=str(exc)[:55]),
                    )

        threading.Thread(target=_worker, daemon=True).start()

    def _on_app_update_checked(self, res: dict, manual: bool = False) -> None:
        if hasattr(self, "btn_check_app_update"):
            self.btn_check_app_update.configure(state=tk.NORMAL)
        if res.get("has_update"):
            self._pending_app_update = res
            ver = res.get("latest_version", "")
            if hasattr(self, "lbl_app_ver"):
                self.lbl_app_ver.configure(text=f"v{__version__} -> v{ver}")
            if hasattr(self, "btn_check_app_update"):
                self.btn_check_app_update.configure(text=self.tr("btn_apply_app_update", ver=ver))
        else:
            self._pending_app_update = None
            if manual and hasattr(self, "lbl_app_ver"):
                self.lbl_app_ver.configure(text=self.tr("app_up_to_date", ver=__version__))

    def _on_app_update_check_err(self, msg: str) -> None:
        if hasattr(self, "btn_check_app_update"):
            self.btn_check_app_update.configure(state=tk.NORMAL)
        if hasattr(self, "lbl_app_ver"):
            self.lbl_app_ver.configure(text=msg)

    def _on_app_update_action(self) -> None:
        upd = getattr(self, "_pending_app_update", None)
        if not upd or not upd.get("has_update"):
            self._check_app_update_async(manual=True)
            return
        ver = upd.get("latest_version", "")
        if hasattr(self, "btn_check_app_update"):
            self.btn_check_app_update.configure(state=tk.DISABLED)
        if hasattr(self, "lbl_app_ver"):
            self.lbl_app_ver.configure(text=self.tr("app_update_downloading", ver=ver))

        def _worker() -> None:
            try:
                res = download_and_apply_app_update(
                    upd.get("download_url", ""),
                    release_url=upd.get("release_url", ""),
                )
                self._safe_after(self._on_app_update_applied, res)
            except Exception as exc:
                self._safe_after(
                    self._on_app_update_check_err,
                    self.tr("app_update_err", err=str(exc)[:55]),
                )

        threading.Thread(target=_worker, daemon=True).start()

    def _on_app_update_applied(self, res: dict) -> None:
        if hasattr(self, "btn_check_app_update"):
            self.btn_check_app_update.configure(state=tk.NORMAL)
        if res.get("mode") == "self_replace" and res.get("launched"):
            try:
                self.root.after(150, self.root.destroy)
            except Exception:
                pass

    def _browse_directory(self) -> None:
        d = filedialog.askdirectory(initialdir=self.output_dir_var.get(), parent=self.root)
        if d:
            self.output_dir_var.set(d)
            self.save_config()

    def _open_output_folder(self) -> None:
        out = self.output_dir_var.get().strip()
        if out and os.path.isdir(out):
            try:
                os.startfile(out)
            except Exception:
                pass

    def _check_clipboard(self) -> None:
        if self.clipboard_watch_var.get():
            try:
                text = self.root.clipboard_get().strip()
                if text and text != self._last_clipboard_text:
                    self._last_clipboard_text = text
                    if any(s in text.lower() for s in ("http://", "https://", ".m3u8")) or is_live_cam_url(text) or is_protected_cdn_url(text):
                        self.url_var.set(text)
                        self.start_download()
            except tk.TclError:
                pass
        try:
            self.root.after(800, self._check_clipboard)
        except (tk.TclError, RuntimeError):
            pass

    def _safe_after(self, func, *args) -> None:
        try:
            self.root.after(0, func, *args)
        except (tk.TclError, RuntimeError):
            pass

    def fetch_qualities(self) -> None:
        url = self.url_var.get().strip()
        if not url:
            messagebox.showwarning(self.tr("app_title"), self.tr("url_empty_warn"))
            return

        self._set_busy(True, self.tr("status_analyzing"))
        referer = self.referer_var.get().strip() or None
        headers = {"Referer": referer} if referer else None
        cookies = self.cookie_var.get().strip() or None
        cookie_browser = self._get_cookie_browser()
        lang = self.current_lang

        def _worker() -> None:
            try:
                info = self.downloader.get_info(
                    url,
                    headers=headers,
                    cookies=cookies,
                    cookies_from_browser=cookie_browser,
                    lang=lang,
                )
                self._safe_after(self._on_qualities_fetched, info)
            except Exception as exc:
                self._safe_after(self._on_error, self.tr("err_fetch_qualities", err=exc))

        threading.Thread(target=_worker, daemon=True).start()

    def _on_qualities_fetched(self, data: list[dict] | dict) -> None:
        self._show_card()
        if isinstance(data, dict):
            formats = data.get("formats", [])
            self.is_live = bool(data.get("is_live"))
            self._last_duration = data.get("duration")
        else:
            formats = data
            self.is_live = False
            self._last_duration = None

        self.extracted_formats = formats
        if self.is_live:
            status_text = self.tr("status_live_found", count=len(formats))
            self.cancel_btn.configure(text=self.tr("finish_save_btn"))
        else:
            status_text = self.tr("status_vod_found", count=len(formats))
            self.cancel_btn.configure(text=self.tr("cancel_btn"))
        self.download_btn.configure(text=self._current_download_btn_text())

        self._set_busy(False, status_text)
        self._refresh_quality_combo(select_default=not self._is_mp3_mode())

        target_ext = "mp3" if self._is_mp3_mode() else "mp4"
        if isinstance(data, dict):
            ext_name = data.get("extractor") or ""
            page_url = data.get("webpage_url") or self.url_var.get().strip()
            self._fetched_source = detect_source_name(page_url, extractor=ext_name)
        if isinstance(data, dict) and data.get("title"):
            clean_title = sanitize_filename(data["title"])
            if clean_title:
                self._fetched_title = clean_title
                self.filename_var.set(f"{clean_title}.{target_ext}")
                self.card_title_label.configure(text=clean_title)
        else:
            self._update_filename_suggestion()

        self._update_card_meta()
        self._sync_card_live_options()
        self.card_check_label.pack(side=tk.RIGHT, padx=(8, 0))

        self._fetch_preview_thumbnail(data, self.url_var.get().strip())

    def _update_filename_suggestion(self) -> None:
        url = self.url_var.get().strip()
        if not url:
            return
        audio_only = self._is_mp3_mode()
        ext = "mp3" if audio_only else "mp4"
        if getattr(self, "_fetched_title", None):
            self.filename_var.set(f"{self._fetched_title}.{ext}")
            return
        selected_choice = self.quality_var.get()
        quality_label = ""
        if audio_only:
            quality_label = self._selected_audio_bitrate()
        else:
            is_best = "Лучшее" in selected_choice or "Best" in selected_choice
            is_worst = "Худшее" in selected_choice or "Worst" in selected_choice

            if self.extracted_formats and not (is_best or is_worst):
                for f in self.extracted_formats:
                    lbl = f["label"]
                    bw = f.get("bandwidth")
                    full_lbl = f"{lbl} ({bw // 1000} kbps)" if bw else lbl
                    if selected_choice in (lbl, full_lbl):
                        quality_label = lbl
                        break

            if is_best:
                quality_label = "best"
            elif is_worst:
                quality_label = "worst"

        fn = suggest_filename(url, quality_label=quality_label, ext=ext)
        self.filename_var.set(fn)

    def start_download(self) -> None:
        url = self.url_var.get().strip()
        if not url:
            messagebox.showwarning(self.tr("app_title"), self.tr("url_empty_warn"))
            return

        out_dir = self.output_dir_var.get().strip()
        if not out_dir:
            messagebox.showwarning(self.tr("app_title"), self.tr("folder_empty_warn"))
            return

        try:
            os.makedirs(out_dir, exist_ok=True)
        except OSError as e:
            messagebox.showerror(self.tr("app_title"), f"{self.tr('folder_not_exist_warn')}: {e}")
            return

        audio_only = self._is_mp3_mode()
        audio_bitrate = self._selected_audio_bitrate() if audio_only else "192k"

        for tid, t in self.tasks.items():
            if not t.is_finished and t.url == url and getattr(t, "audio_only", False) == audio_only:
                messagebox.showinfo(self.tr("app_title"), self.tr("task_already_running", task_id=tid))
                return

        # Check existing expired task with same stream slug to auto-resume
        slug_current = extract_stream_slug(url)
        if slug_current:
            for tid, t in self.tasks.items():
                if (
                    t.is_token_expired
                    and not t.was_cancelled
                    and t.stream_slug == slug_current
                    and getattr(t, "audio_only", False) == audio_only
                ):
                    self._resume_task_with_url(t, url)
                    return

        selected_choice = self.quality_var.get()
        format_id: str | None = None
        quality_label = "best"
        if audio_only:
            format_id = "best"
            quality_label = f"MP3 {audio_bitrate}"
        else:
            is_best = "Лучшее" in selected_choice or "Best" in selected_choice
            is_worst = "Худшее" in selected_choice or "Worst" in selected_choice

            if self.extracted_formats:
                if is_best:
                    format_id = "best"
                    quality_label = "best"
                elif is_worst:
                    format_id = "worst"
                    quality_label = "worst"
                else:
                    for f in self.extracted_formats:
                        lbl = f["label"]
                        bw = f.get("bandwidth")
                        full_lbl = f"{lbl} ({bw // 1000} kbps)" if bw else lbl
                        if selected_choice in (lbl, full_lbl):
                            format_id = f["format_id"]
                            quality_label = lbl
                            break
            else:
                format_id = "best" if is_best else ("worst" if is_worst else None)
                quality_label = selected_choice if selected_choice else "best"

        target_ext = ".mp3" if audio_only else ".mp4"
        custom_name = self.filename_var.get().strip()
        auto_suggested = suggest_filename(
            url,
            quality_label=audio_bitrate if audio_only else quality_label,
            ext=target_ext.lstrip("."),
        )
        placeholder_names = {
            "best.mp4", "worst.mp4", "max.mp4", "video.mp4",
            "best.mp3", "worst.mp3", "max.mp3", "audio.mp3",
            "128k.mp3", "192k.mp3", "320k.mp3",
        }
        use_fetched = bool(
            getattr(self, "_fetched_title", None)
            and (not custom_name or custom_name.lower() in placeholder_names)
        )
        if use_fetched:
            final_filename = sanitize_filename(f"{self._fetched_title}{target_ext}")
            prefer_extracted_title = False
        elif custom_name:
            stem, cur_ext = os.path.splitext(custom_name)
            if cur_ext.lower() in (".mp4", ".mp3"):
                custom_name = f"{stem}{target_ext}"
            elif not custom_name.lower().endswith(target_ext):
                custom_name += target_ext
            final_filename = sanitize_filename(custom_name)
            prefer_extracted_title = (
                not getattr(self, "_fetched_title", None)
                and (custom_name.lower() in placeholder_names or custom_name == auto_suggested)
            )
        else:
            final_filename = auto_suggested
            prefer_extracted_title = not getattr(self, "_fetched_title", None)

        out_path = os.path.join(out_dir, final_filename)
        thr_txt = self.threads_var.get()
        try:
            concurrent_fragments = int(thr_txt.split()[0])
        except (ValueError, IndexError):
            concurrent_fragments = 16

        referer = self.referer_var.get().strip() or None
        headers = {"Referer": referer} if referer else None
        cookies = self.cookie_var.get().strip() or None
        cookie_browser = self._get_cookie_browser()
        lang = self.current_lang

        selected_src = self.source_var.get()
        if selected_src.startswith(("Автоопределение", "⚡ Автоопределение", "Auto-detect")):
            resolved_source = self._fetched_source or self._detect_source_from_url(url)
        else:
            resolved_source = selected_src

        task_id = self._next_task_id
        self._next_task_id += 1

        is_watch_mode = bool(getattr(self, "_watch_mode_ready", False))
        new_task = DownloadTask(
            task_id=task_id,
            url=url,
            source_name=resolved_source,
            out_path=out_path,
            format_id=format_id,
            quality_label=quality_label,
            headers=headers,
            cookies=cookies,
            concurrent_fragments=concurrent_fragments,
            is_live=self.is_live or is_watch_mode,
            audio_only=audio_only,
            audio_bitrate=audio_bitrate,
            cookies_from_browser=cookie_browser,
            live_from_start=self.live_from_start_var.get(),
            is_waiting=is_watch_mode,
        )
        new_task._auto_title_pending = prefer_extracted_title

        self.tasks[task_id] = new_task
        self.active_task_id = task_id

        # Insert into test-compatible Treeview
        init_status = self.tr("waiting_live_lbl") if is_watch_mode else (self.tr("recording_lbl") if self.is_live else self.tr("downloading_lbl"))
        self.tree.insert(
            "",
            "end",
            iid=str(task_id),
            values=(f"#{task_id}", new_task.filename, new_task.source_name.split(":")[0], quality_label, "0.0%", "---", init_status),
        )
        self.tree.selection_set(str(task_id))

        self._render_queue()
        self._set_busy(True, self.tr("msg_task_started", task_id=task_id))

        def _task_worker(t: DownloadTask) -> None:
            def _progress_hook(d: dict) -> None:
                self._safe_after(self._on_task_progress, t.task_id, d)

            try:
                if t.is_live and not t.audio_only:
                    slug_part = t.stream_slug or f"live_{t.task_id}"
                    seg_dir = os.path.join(os.path.dirname(t.out_path), ".cache", f"cont_{t.task_id}_{slug_part}")
                    recorded_parts: list[str] = []
                    saved_bytes_offset = 0
                    first_pass = bool(getattr(t, "is_waiting", False))

                    def _seg_progress_hook(d: dict) -> None:
                        d_copy = dict(d)
                        cur_b = d_copy.get("downloaded_bytes") or 0
                        d_copy["downloaded_bytes"] = saved_bytes_offset + cur_b
                        self._safe_after(self._on_task_progress, t.task_id, d_copy)

                    try:
                        while True:
                            if getattr(t, "is_waiting", False):
                                while not t.cancel_event.is_set():
                                    wait_sec = 15.0 if first_pass else (45.0 + random.uniform(-4.0, 4.0))
                                    first_pass = False
                                    if t.cancel_event.wait(timeout=wait_sec):
                                        break
                                    t.last_wait_check = time.strftime("%H:%M:%S")
                                    self._safe_after(self._tick_tasks)
                                    try:
                                        info = self.downloader.get_info(
                                            t.url,
                                            headers=t.headers,
                                            cookies=t.cookies,
                                            cookies_from_browser=t.cookies_from_browser,
                                            lang=lang,
                                        )
                                        fmts = info.get("formats") or []
                                        if fmts and (info.get("is_live") or is_live_cam_url(t.url) or "twitch.tv/" in t.url.lower()):
                                            t.is_waiting = False
                                            t.is_live = bool(info.get("is_live", True))
                                            t.live_start_time = t.live_start_time or time.time()
                                            t.status = "Идет запись" if lang == "ru" else "Recording"
                                            if not recorded_parts and info.get("title"):
                                                clean_t = sanitize_filename(str(info["title"]))
                                                if clean_t:
                                                    t.filename = f"{clean_t}.mp4"
                                                    t.out_path = os.path.join(os.path.dirname(t.out_path), t.filename)
                                            self._safe_after(self._render_queue)
                                            break
                                    except Exception:
                                        pass
                                if t.cancel_event.is_set():
                                    break

                            os.makedirs(seg_dir, exist_ok=True)
                            part_path = os.path.join(seg_dir, f"part_{len(recorded_parts):04d}.mp4")
                            try:
                                seg_file = self.downloader.download(
                                    url=t.url,
                                    output_path=part_path,
                                    format_id=t.format_id,
                                    headers=t.headers,
                                    cookies=t.cookies,
                                    cookies_from_browser=t.cookies_from_browser,
                                    lang=lang,
                                    progress_callback=_seg_progress_hook,
                                    concurrent_fragments=t.concurrent_fragments,
                                    cancel_check=t.cancel_event.is_set,
                                    save_on_cancel=True,
                                    audio_only=False,
                                    audio_bitrate=t.audio_bitrate,
                                    prefer_extracted_title=False,
                                    live_from_start=getattr(t, "live_from_start", False) and not recorded_parts,
                                )
                                if seg_file and os.path.isfile(seg_file) and os.path.getsize(seg_file) > 0:
                                    recorded_parts.append(seg_file)
                                    saved_bytes_offset += os.path.getsize(seg_file)
                                    t.downloaded_bytes = saved_bytes_offset
                            except DownloadCancelledError:
                                break
                            except Exception as seg_exc:
                                if t.cancel_event.is_set():
                                    break
                                err_low = str(seg_exc).lower()
                                recoverable = bool(recorded_parts) or any(
                                    k in err_low
                                    for k in (
                                        "offline", "оффлайн", "private", "приват",
                                        "403", "404", "empty", "timeout", "reset", "not live",
                                    )
                                )
                                if not recoverable:
                                    raise

                            if t.cancel_event.is_set():
                                break
                            t.is_waiting = True
                            t.speed = 0.0
                            t.status = self.tr("waiting_live_lbl")
                            first_pass = False
                            self._safe_after(self._render_queue)

                        if recorded_parts:
                            t.is_waiting = False
                            t.status = self.tr("msg_finalizing")
                            self._safe_after(self._render_queue)
                            out_parent = os.path.dirname(t.out_path)
                            if out_parent:
                                os.makedirs(out_parent, exist_ok=True)
                            if len(recorded_parts) == 1:
                                if os.path.exists(t.out_path):
                                    os.remove(t.out_path)
                                shutil.move(recorded_parts[0], t.out_path)
                            else:
                                self.downloader.concat_media_parts(recorded_parts, t.out_path)
                            if os.path.isfile(t.out_path):
                                t.downloaded_bytes = os.path.getsize(t.out_path)
                            self._safe_after(self._on_task_complete, t.task_id, t.out_path, {})
                        else:
                            raise DownloadCancelledError("Cancelled by user")
                    finally:
                        shutil.rmtree(seg_dir, ignore_errors=True)
                    return

                final_file = self.downloader.download(
                    url=t.url,
                    output_path=t.out_path,
                    format_id=t.format_id,
                    headers=t.headers,
                    cookies=t.cookies,
                    cookies_from_browser=t.cookies_from_browser,
                    lang=lang,
                    progress_callback=_progress_hook,
                    concurrent_fragments=t.concurrent_fragments,
                    cancel_check=t.cancel_event.is_set,
                    save_on_cancel=t.is_live,
                    audio_only=t.audio_only,
                    audio_bitrate=t.audio_bitrate,
                    prefer_extracted_title=getattr(t, "_auto_title_pending", False),
                    live_from_start=getattr(t, "live_from_start", False),
                )
                self._safe_after(self._on_task_complete, t.task_id, final_file, {})
            except DownloadCancelledError:
                self._safe_after(self._on_task_cancelled, t.task_id)
            except TokenExpiredError as exc:
                self._safe_after(self._on_task_token_expired, t.task_id, exc)
            except Exception as exc:
                self._safe_after(self._on_task_error, t.task_id, str(exc))

        worker_thread = threading.Thread(target=_task_worker, args=(new_task,), daemon=True)
        new_task.thread = worker_thread
        self.download_thread = worker_thread
        worker_thread.start()

    def _on_task_progress(self, task_id: int, d: dict) -> None:
        task = self.tasks.get(task_id)
        if not task or task.is_finished:
            return

        if d.get("title") and getattr(task, "_auto_title_pending", False):
            ext = ".mp3" if getattr(task, "audio_only", False) else ".mp4"
            clean_t = sanitize_filename(str(d["title"]))
            if clean_t:
                task.filename = f"{clean_t}{ext}"
                task._auto_title_pending = False

        status = d.get("status")
        if status == "downloading":
            task.downloaded_bytes = d.get("downloaded_bytes") or 0
            task.total_bytes = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
            task.speed = d.get("speed")
            task.eta = d.get("eta")
            task.percent = d.get("percent")
            if self.current_lang == "ru":
                task.status = "Идет запись" if task.is_live else "Скачивание"
            else:
                task.status = "Recording" if task.is_live else "Downloading"

        elif status == "finished":
            if getattr(task, "audio_only", False):
                task.status = self.tr("converting_mp3_lbl")
            else:
                task.status = "Конвертация" if self.current_lang == "ru" else "Converting"

        if self.active_task_id == task_id or len(self.tasks) == 1:
            self._on_download_progress(d)

    def _on_task_complete(self, task_id: int, filepath: str, info: dict) -> None:
        task = self.tasks.get(task_id)
        if not task:
            return
        task.is_finished = True
        task.produced_file = filepath
        if filepath:
            task.out_path = filepath
            task.filename = os.path.basename(filepath)
        task.status = "[DONE] Готово" if self.current_lang == "ru" else "[DONE] Finished"

        if self.tree.exists(str(task_id)):
            self.tree.set(str(task_id), "status", task.status)
            self.tree.set(str(task_id), "progress", "100%")
            self.tree.set(str(task_id), "speed", "---")

        self._render_queue()
        self.save_config()
        if self.active_task_id == task_id:
            self._on_download_complete(filepath, info)

    def _on_task_cancelled(self, task_id: int) -> None:
        task = self.tasks.get(task_id)
        if not task:
            return
        task.is_finished = True
        task.was_cancelled = True
        task.status = "[SAVED] Сохранено" if task.is_live else "[CANCELLED] Отменено"

        if self.tree.exists(str(task_id)):
            self.tree.set(str(task_id), "status", task.status)
            self.tree.set(str(task_id), "speed", "---")

        self._render_queue()
        self.save_config()
        if self.active_task_id == task_id:
            self._on_cancelled()

    def _on_task_error(self, task_id: int, err_msg: str) -> None:
        task = self.tasks.get(task_id)
        if not task:
            return
        task.is_finished = True
        task.error_message = err_msg
        task.status = "[ERROR] Ошибка" if self.current_lang == "ru" else "[ERROR] Failed"

        if self.tree.exists(str(task_id)):
            self.tree.set(str(task_id), "status", task.status)
            self.tree.set(str(task_id), "speed", "---")

        self._render_queue()
        self.save_config()
        if self.active_task_id == task_id:
            self._on_error(err_msg)

    def _on_task_token_expired(self, task_id: int, exc: TokenExpiredError) -> None:
        task = self.tasks.get(task_id)
        if not task:
            return
        task.is_token_expired = True
        task.is_finished = True
        pct_val = exc.percent if exc.percent is not None else task.percent
        pct_str = f"{pct_val:.1f}%" if pct_val is not None else "0.0%"
        task.status = f"[410 GONE] {pct_str}"

        if self.tree.exists(str(task_id)):
            self.tree.set(str(task_id), "status", task.status)
            self.tree.set(str(task_id), "speed", "TOKEN EXPIRED")

        self._render_queue()
        self.save_config()

    def _fix_selected_file_compatibility(self) -> None:
        pass

    def _refresh_selected_task_link(self) -> None:
        pass

    def _resume_task_with_url(self, task: DownloadTask, new_url: str) -> None:
        task.url = new_url
        task.is_token_expired = False
        task.is_finished = False
        task.was_cancelled = False
        task.cancel_event.clear()
        self._render_queue()

    def _save_partial_selected_task(self) -> None:
        pass

    def _queue_press(self, event: tk.Event) -> None:
        self._queue_pointer_down = True

    def _queue_release(self, event: tk.Event) -> None:
        self.root.after_idle(lambda: setattr(self, "_queue_pointer_down", False))

    def _tick_tasks(self) -> None:
        for t_id, task in self.tasks.items():
            if not self.tree.exists(str(t_id)):
                continue
            if not task.is_finished:
                pct = task.percent if task.percent is not None else 0.0
                spd_str = f"{task.speed / (1024 * 1024):.2f} MB/s" if task.speed else "---"
                self.tree.set(str(t_id), "progress", f"{pct:.1f}%")
                self.tree.set(str(t_id), "speed", spdd if (spdd := spd_str) else "---")
                self.tree.set(str(t_id), "status", task.status)

        # Do not destroy a button between mouse press and release.
        if not getattr(self, "_queue_pointer_down", False):
            self._render_queue()
        try:
            self.root.after(800, self._tick_tasks)
        except (tk.TclError, RuntimeError):
            pass

    def _on_tree_select(self, event: tk.Event) -> None:
        sel = self.tree.selection()
        if sel:
            try:
                self.active_task_id = int(sel[0])
            except (ValueError, TypeError):
                pass

    def _cancel_selected_task(self) -> None:
        sel = self.tree.selection()
        if sel:
            try:
                tid = int(sel[0])
                self._cancel_task_by_id(tid)
                return
            except (ValueError, TypeError):
                pass
        if self.active_task_id and self.active_task_id in self.tasks:
            self._cancel_task_by_id(self.active_task_id)

    def _open_selected_file(self) -> None:
        pass

    def _open_selected_folder(self) -> None:
        self._open_output_folder()

    def _remove_selected_task(self) -> None:
        pass

    def _clear_finished_tasks(self) -> None:
        to_del = [tid for tid, t in self.tasks.items() if t.is_finished]
        for tid in to_del:
            del self.tasks[tid]
            if self.tree.exists(str(tid)):
                self.tree.delete(str(tid))
        self._render_queue()

    def _on_download_progress(self, d: dict) -> None:
        status = d.get("status")
        pct = d.get("percent")
        if pct is not None:
            self.progress_bar["value"] = pct
            dl_txt = "Скачивание" if self.current_lang == "ru" else "Downloading"
            self.status_var.set(f"{dl_txt}: {pct:.1f}%")
        dl_bytes = d.get("downloaded_bytes", 0)
        speed = d.get("speed")
        eta = d.get("eta")
        stats = []
        if dl_bytes:
            rec_b = "Записано" if self.is_live else "Скачано"
            stats.append(f"{rec_b}: {dl_bytes / (1024 * 1024):.1f} MB")
        if speed:
            spd_lbl = "Скорость" if self.current_lang == "ru" else "Speed"
            stats.append(f"{spd_lbl}: {speed / (1024 * 1024):.2f} MB/s")
        if eta is not None:
            m, s = divmod(int(eta), 60)
            stats.append(f"{m:02d}:{s:02d}")
        if self.is_live:
            self.cancel_btn.configure(text=self.tr("finish_save_btn"))
            if self.live_start_time:
                elapsed = int(time.time() - self.live_start_time)
                em, es = divmod(elapsed, 60)
                rec_prefix = f"Идет запись: {em:02d}:{es:02d}" if self.current_lang == "ru" else f"Recording: {em:02d}:{es:02d}"
                self.status_var.set(f"{rec_prefix} | {' | '.join(stats)}")
        self.details_var.set(" | ".join(stats))

    def _on_download_complete(self, filepath: str, info: dict) -> None:
        self.live_start_time = None
        self.last_saved_file = filepath
        self._set_busy(False, self.tr("msg_saved_status", filename=os.path.basename(filepath)))
        self._render_queue()

    def _on_cancelled(self) -> None:
        self.live_start_time = None
        self._set_busy(False, self.tr("msg_user_cancel"))
        self._render_queue()

    def _on_error(self, err_msg: str) -> None:
        self.live_start_time = None
        self._set_busy(False, f"{self.tr('msg_error_occurred')} {err_msg}")
        if hasattr(self, "status_label"):
            self.status_label.configure(style="StatusError.TLabel")
        self._render_queue()

    def cancel_download(self) -> None:
        self.cancel_event.set()
        if self.active_task_id and self.active_task_id in self.tasks:
            self.tasks[self.active_task_id].cancel_event.set()
        self.status_var.set(self.tr("msg_finalizing") if self.is_live else self.tr("msg_cancelling"))
        if hasattr(self, "status_label"):
            self.status_label.configure(style="Status.TLabel")
        self.cancel_btn.configure(state=tk.DISABLED)

    def _set_busy(self, is_busy: bool, status_msg: str) -> None:
        if hasattr(self, "status_label"):
            self.status_label.configure(style="Status.TLabel")
        self.status_var.set(status_msg)
        if not is_busy:
            self.cancel_btn.configure(text=self.tr("cancel_btn"), state=tk.DISABLED)
            self.download_btn.configure(text=self._current_download_btn_text(), state=tk.NORMAL)
        else:
            self.cancel_btn.configure(state=tk.NORMAL)

    def _on_close(self) -> None:
        active_tasks = [t for t in self.tasks.values() if not t.is_finished]
        if active_tasks or (self.download_thread and self.download_thread.is_alive()):
            if messagebox.askyesno(self.tr("app_title"), self.tr("msg_exit_confirm", count=len(active_tasks))):
                for t in active_tasks:
                    t.cancel_event.set()
                self.cancel_event.set()
                self.root.destroy()
        else:
            self.root.destroy()


def run_gui() -> int:
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("recummy.desktop.app.v1")
        except Exception:
            pass
    root = tk.Tk()
    app = VideoDownloaderApp(root)
    root.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(run_gui())

