"""Readout Paper 280 restyle of Rec:yummy (ultra-clean workbench + ASCII visuals).

Subclasses VideoDownloaderApp and refines the UX:
- Clean URL capsule (single border, no double outline, no idle "Paste URL" text)
- Pure Matrix Braille arrow download button replacing the Analyze button
- Automatic debounced URL analysis on paste/input with live video/stream thumbnail & title
- Centered Matrix header badge & sleek borderless theme glyph toggle
- Destination folder moved cleanly to Settings only (scrollable Settings view)
- Flicker-free queue cards, soft borders, prominent speed readout, and full-width ASCII progress bars
"""

from __future__ import annotations

import base64
import glob
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import tkinter as tk
from tkinter import font as tkfont
from tkinter import ttk
from typing import Any
import urllib.request

from .downloader import DEFAULT_USER_AGENT, DownloadError, Downloader
from .gui import DownloadTask, VideoDownloaderApp
from .url_utils import detect_source_name, extract_stream_slug, sanitize_filename

READOUT_PALETTES: dict[str, dict[str, str]] = {
    "dark": {
        "canvas": "#21222A",
        "surface": "#282932",
        "surface_elevated": "#323440",
        "input_bg": "#1B1C23",
        "text": "#D6D7DE",
        "text_subtle": "#8E90A0",
        "accent": "#D6D7DE",
        "accent_text": "#D6D7DE",
        "accent_hover": "#C2C3CB",
        "on_accent": "#21222A",
        "border": "#484A58",
        "border_subtle": "#323440",
        "danger": "#DE958B",
        "danger_border": "#82514B",
        "danger_hover": "#E8A79E",
        "success": "#8FC49F",
        "trough": "#353744",
        "film_box": "#1B1C23",
    },
    "light": {
        "canvas": "#EAECF7",
        "surface": "#F3F4FB",
        "surface_elevated": "#E3E5F2",
        "input_bg": "#F8F9FD",
        "text": "#34353D",
        "text_subtle": "#676978",
        "accent": "#34353D",
        "accent_text": "#34353D",
        "accent_hover": "#494A52",
        "on_accent": "#F3F4FB",
        "border": "#B8BAD0",
        "border_subtle": "#D6D8E8",
        "danger": "#9C443B",
        "danger_border": "#D49C96",
        "danger_hover": "#B3544A",
        "success": "#45697A",
        "trough": "#CFD0DB",
        "film_box": "#E3E5F2",
    },
}

READOUT_TRANSLATIONS: dict[str, dict[str, str]] = {
    "ru": {
        "app_title": "Rec:yummy",
        "header_title": "Rec:yummy",
        "header_subtitle": "",
        "sec_new_download": "",
        "status_idle": "",
        "status_analyzing": "Анализ потока...",
        "card_default_meta": "YouTube · 24:18 · MP4",
        "setting_theme_dark": "Тёмная",
        "setting_theme_light": "Светлая",
        "setting_referer_hint": "Для поддерживаемых CDN подставляется автоматически.",
        "setting_threads_recume": "• Защищённые CDN-потоки: 2–3 потока (щадящий режим)",
        "setting_threads_yt": "• YouTube: 16 потоков (максимальная скорость DASH 4K)",
        "setting_threads_live": "• Прямые эфиры (Twitch / Live HLS): 1 поток (запись без потерь сегментов)",
        "hint_preset_live": "[INFO] Режим прямого эфира. Нажмите «Завершить и сохранить» для экспорта MP4.",
        "hint_preset_youtube": "[INFO] Режим: высокая скорость DASH для YouTube.",
        "hint_preset_recume": "[INFO] Защищённый CDN-поток: оптимально 2–3 потока.",
        "download_btn": "Скачать",
        "download_mp3_btn": "Скачать MP3",
        "record_btn": "Запись эфира",
        "cancel_btn": "Отмена",
        "btn_open": "Открыть",
        "btn_open_folder": "В папке",
        "demo_btn_on": "Демо: Вкл",
        "demo_btn_off": "Демо",
    },
    "en": {
        "app_title": "Rec:yummy",
        "header_title": "Rec:yummy",
        "header_subtitle": "",
        "sec_new_download": "",
        "status_idle": "",
        "status_analyzing": "Analyzing stream...",
        "card_default_meta": "YouTube · 24:18 · MP4",
        "setting_theme_dark": "Dark",
        "setting_theme_light": "Light",
        "setting_referer_hint": "Auto-detected for supported signed CDNs.",
        "setting_threads_recume": "• Protected CDN streams: 2-3 threads (rate-limit safe)",
        "setting_threads_yt": "• YouTube: 16 threads (maximum DASH 4K speed)",
        "setting_threads_live": "• Live broadcasts (Twitch / Live HLS): 1 thread (lossless segment capture)",
        "hint_preset_live": "[INFO] Live stream mode. Click 'Finish & Save' to export MP4.",
        "hint_preset_youtube": "[INFO] High-speed DASH mode for YouTube.",
        "hint_preset_recume": "[INFO] Protected CDN stream: 2-3 concurrent threads.",
        "download_btn": "Download",
        "download_mp3_btn": "Download MP3",
        "record_btn": "Record Live",
        "cancel_btn": "Cancel",
        "btn_open": "Open",
        "btn_open_folder": "In folder",
        "demo_btn_on": "Demo: On",
        "demo_btn_off": "Demo",
    },
}

_BRAILLE_SPIN = ("⣾", "⣽", "⣻", "⢿", "⡿", "⣟", "⣯", "⣷")
_WAVE_GLYPHS = ("⣀", "⣤", "⣶", "⣿", "⣶", "⣤", "⣀", "⠀")


def _resolve_ffmpeg_exe() -> str | None:
    """Find a modern ffmpeg binary on PATH, app dir, or WinGet packages."""
    found = shutil.which("ffmpeg")
    if found and os.path.isfile(found):
        return found
    base = getattr(sys, "_MEIPASS", "")
    if base:
        bundled = os.path.join(base, "tools", "ffmpeg.exe" if sys.platform == "win32" else "ffmpeg")
        if os.path.isfile(bundled):
            return bundled
    if sys.platform == "win32":
        for p in sorted(glob.glob(os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\WinGet\Packages\Gyan.FFmpeg*\*\bin\ffmpeg.exe")), reverse=True):
            if os.path.isfile(p):
                return p
    return None


def format_ascii_vod_bar(percent: float, phase: int, width: int = 44) -> str:
    """Build a crisp Braille ASCII progress bar with an animated leading cell."""
    width = max(12, width)
    clamped = max(0.0, min(100.0, percent))
    exact = (clamped / 100.0) * width
    full = int(exact)
    if clamped >= 100.0:
        return "⣿" * width
    if full >= width:
        full = width - 1
    head = _BRAILLE_SPIN[phase % len(_BRAILLE_SPIN)]
    empty = max(0, width - full - 1)
    return ("⣿" * full) + head + ("⣀" * empty)


def format_ascii_live_wave(phase: int, width: int = 44) -> str:
    """Build a smooth scrolling Braille waveform bar for active live recordings."""
    width = max(12, width)
    return "".join(_WAVE_GLYPHS[(i + phase) % len(_WAVE_GLYPHS)] for i in range(width))


class ReadoutVideoDownloaderApp(VideoDownloaderApp):
    """Clean Rec:yummy interface with auto-analyze, thumbnail preview, and ASCII progress."""

    def __init__(self, root: tk.Tk, start_demo: bool = False) -> None:
        self._ascii_phase = 0
        self._ascii_bar_refs: list[tuple[DownloadTask, ttk.Label]] = []
        self._card_live_refs: dict[int, tuple[ttk.Label, ttk.Label | None]] = {}
        self._last_queue_signature: tuple | None = None
        self._demo_mode = False
        self._bar_char_width = 7
        self._analyze_after_id: str | None = None
        self._analyze_seq = 0
        self._last_analyzed_url = ""
        self._url_analyzed = False
        self._is_analyzing = False
        self._demo_enabled = start_demo
        super().__init__(root)
        self.root.title("Rec:yummy")
        self.root.geometry("780x710")
        if self.current_lang == "en" and self.source_var.get().startswith("Автоопределение"):
            self.source_var.set("Auto-detect (by URL)")
        if start_demo:
            self._toggle_demo()
        else:
            self.root.after(1800, self._check_app_update_async)
        self._apply_win32_window_chrome()
        self.root.after(20, self._apply_win32_window_chrome)
        self.root.after(160, self._ascii_animation_tick)

    def tr(self, key: str, **kwargs: Any) -> str:
        override = READOUT_TRANSLATIONS.get(self.current_lang, READOUT_TRANSLATIONS["ru"]).get(key)
        if override is not None:
            return override.format(**kwargs) if kwargs else override
        return super().tr(key, **kwargs)

    def get_theme_colors(self) -> dict[str, str]:
        return READOUT_PALETTES.get(self.current_theme, READOUT_PALETTES["dark"])

    def _load_app_icon(self) -> None:
        if sys.platform == "win32":
            try:
                import ctypes

                ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("recyummy.desktop.app.v1")
            except Exception:
                pass

        png_path = self._resolve_asset_path("recyummy_matrix.png")
        if os.path.exists(png_path):
            try:
                self._icon_img = tk.PhotoImage(file=png_path)
                self.root.iconphoto(True, self._icon_img)
            except Exception:
                pass

        ico_path = self._resolve_asset_path("recyummy_matrix.ico")
        self._app_ico_path = ico_path if os.path.exists(ico_path) else ""
        if self._app_ico_path:
            try:
                self.root.iconbitmap(default=self._app_ico_path)
            except Exception:
                try:
                    self.root.iconbitmap(self._app_ico_path)
                except Exception:
                    pass

        self._apply_win32_window_chrome()

    def _apply_styles(self) -> None:
        super()._apply_styles()
        c = self.get_theme_colors()
        style = ttk.Style()

        # Soften card & input borders (single clean border, never harsh double outlines)
        style.configure("InputBar.TFrame", background=c["input_bg"], bordercolor=c["border_subtle"], relief="solid", borderwidth=1)
        style.configure("InputBarFocus.TFrame", background=c["input_bg"], bordercolor=c["border"], relief="solid", borderwidth=1)
        style.configure("Card.TFrame", background=c["surface"], bordercolor=c["border_subtle"], relief="solid", borderwidth=1)
        style.configure("TaskCard.TFrame", background=c["surface"], bordercolor=c["border_subtle"], relief="solid", borderwidth=1)
        style.configure("SettingsNav.TButton", background=c["canvas"], foreground=c["text_subtle"], bordercolor=c["canvas"], relief="flat", borderwidth=0, padding=(8, 4))
        style.map("SettingsNav.TButton", background=[("active", c["surface"])], foreground=[("active", c["text"])])

        style.configure("AsciiBar.TLabel", background=c["surface"], foreground=c["text"], font=("Consolas", 9))
        style.configure("AsciiLiveBar.TLabel", background=c["surface"], foreground=c["danger"], font=("Consolas", 9))
        style.configure("TaskSpeed.TLabel", background=c["surface"], foreground=c["text"], font=("Consolas", 8, "bold"))
        style.configure(
            "FolderOpen.TButton",
            background=c["surface"],
            foreground=c["text_subtle"],
            bordercolor=c["border_subtle"],
            relief="solid",
            borderwidth=1,
            font=("Segoe UI", 8),
            padding=(7, 2),
        )
        style.map(
            "FolderOpen.TButton",
            background=[("active", c["surface_elevated"])],
            foreground=[("active", c["text"])],
            bordercolor=[("active", c["border"])],
        )
        style.configure("ThemeGlyph.TButton", background=c["canvas"], foreground=c["text_subtle"], relief="flat", borderwidth=0, font=("Segoe UI", 11), padding=(6, 2))
        style.map("ThemeGlyph.TButton", background=[("active", c["surface"])], foreground=[("active", c["text"])])

        try:
            fnt = tkfont.Font(family="Consolas", size=9)
            self._bar_char_width = max(6, fnt.measure("⣿"))
        except Exception:
            self._bar_char_width = 7

        if hasattr(self, "_raw_url_entry"):
            self._raw_url_entry.configure(bg=c["input_bg"], fg=c["text"], insertbackground=c["text"])
        if hasattr(self, "quick_theme_btn"):
            self.quick_theme_btn.configure(bg=c["canvas"], fg=c["text_subtle"], activebackground=c["surface"], activeforeground=c["text"])
        if hasattr(self, "_settings_canvas") and self._settings_canvas.winfo_exists():
            self._settings_canvas.configure(bg=c["canvas"])

    def _build_ui(self) -> None:
        super()._build_ui()
        c = self.get_theme_colors()

        # 1. Clean top utility bar: no duplicated logo/title (titlebar already shows icon & Rec:yummy)
        if hasattr(self, "subtitle_label"):
            self.subtitle_label.pack_forget()
        if hasattr(self, "title_label"):
            self.title_label.pack_forget()
            self.title_label.master.pack_forget()
        if hasattr(self, "lbl_sec_new"):
            self.lbl_sec_new.pack_forget()

        header_frame = self.btn_nav_settings.master
        header_frame.pack_configure(pady=(0, 8))
        self.quick_theme_btn = tk.Button(
            header_frame,
            text="☀" if self.current_theme == "dark" else "☾",
            command=self._quick_toggle_theme,
            bg=c["canvas"],
            fg=c["text_subtle"],
            activebackground=c["surface"],
            activeforeground=c["text"],
            relief=tk.FLAT,
            bd=0,
            highlightthickness=0,
            takefocus=0,
            width=2,
            font=("Segoe UI", 11),
            cursor="hand2",
        )
        self.quick_theme_btn.pack(side=tk.RIGHT, padx=(0, 4))
        self.quick_theme_btn.bind("<Enter>", lambda _e: self.quick_theme_btn.configure(bg=self.get_theme_colors()["surface"], fg=self.get_theme_colors()["text"]))
        self.quick_theme_btn.bind("<Leave>", lambda _e: self.quick_theme_btn.configure(bg=self.get_theme_colors()["canvas"], fg=self.get_theme_colors()["text_subtle"]))

        self.btn_header_update = ttk.Button(
            header_frame,
            text="",
            command=self._on_app_update_action,
            style="TaskOpen.TButton",
            cursor="hand2",
        )

        # 2. Replace bordered ttk.Entry + "Analyze" button with a clean borderless tk.Entry
        self.url_entry.pack_forget()
        self.fetch_btn.pack_forget()

        self._raw_url_entry = tk.Entry(
            self.url_bar_frame,
            textvariable=self.url_var,
            bg=c["input_bg"],
            fg=c["text"],
            insertbackground=c["text"],
            relief=tk.FLAT,
            bd=0,
            highlightthickness=0,
            font=("Segoe UI", 10),
        )
        self._raw_url_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(6, 8), ipady=7)
        self._raw_url_entry.bind("<Return>", lambda _e: self.start_download())
        self._raw_url_entry.bind("<FocusIn>", lambda _e: (self.url_bar_frame.configure(style="InputBarFocus.TFrame"), self._raw_url_entry.select_range(0, tk.END)))
        self._raw_url_entry.bind("<FocusOut>", lambda _e: self.url_bar_frame.configure(style="InputBar.TFrame"))

        # Keep status line hidden when idle (remove "Paste video or stream URL" noise)
        self.status_label.pack_forget()
        self.status_var.trace_add("write", lambda *_: self._sync_status_visibility())

        # 3. Clean up card: remove folder path button from card (folder stays in Settings only) & enlarge preview box
        self.browse_btn.pack_forget()
        for sib in self.browse_btn.master.winfo_children():
            if isinstance(sib, ttk.Label) and sib.cget("text") == "·":
                sib.pack_forget()
        self.film_box.configure(width=76, height=46)

        # 4. Clean footer: remove "Destination: ..." path, keep active telemetry + subtle demo toggle
        self.footer_dest_lbl.pack_forget()
        footer_frame = self.summary_label.master
        if getattr(self, "_demo_enabled", False):
            self.demo_toggle_btn = ttk.Button(
                footer_frame,
                text=self.tr("demo_btn_off"),
                command=self._toggle_demo,
                style="FilterInactive.TButton",
                cursor="hand2",
            )
            self.demo_toggle_btn.pack(side=tk.LEFT)

        # Remove unclickable grey-box "·" dot labels between All / Active / History filter buttons
        q_filters = self.btn_tab_all.master
        for child in list(q_filters.winfo_children()):
            if isinstance(child, ttk.Label):
                child.destroy()
        self.btn_tab_all.pack_configure(padx=(0, 4))
        self.btn_tab_active.pack_configure(padx=(0, 4))

        # 5. Compact Settings spacing & remove redundant UI Theme dropdown (sun/moon toggle is in header)
        if hasattr(self, "lbl_set_theme"):
            self.lbl_set_theme.pack_forget()
        if hasattr(self, "set_theme_combo"):
            self.set_theme_combo.pack_forget()
        self._wrap_settings_scrollable()
        self.queue_canvas.bind("<Configure>", lambda _e: self._refresh_ascii_bars_width(), add="+")
        self._update_download_btn_state()
        self._raw_url_entry.focus_set()

    def _wrap_settings_scrollable(self) -> None:
        # Compact Settings spacing so all 4 sections fit cleanly without clipping
        for sec in (self.sec_general, self.sec_storage, self.sec_network, self.sec_engine):
            sec.configure(padding="12 6 12 6")
            sec.pack_configure(pady=(0, 6))
        self.settings_view.configure(padding="16 8 16 8")
        self.lbl_set_cookies_hint.configure(wraplength=650)
        self.lbl_set_cookie_browser_hint.configure(wraplength=650)
        self.settings_view.bind(
            "<Configure>",
            lambda e: (
                self.lbl_set_cookies_hint.configure(wraplength=max(320, e.width - 70)),
                self.lbl_set_cookie_browser_hint.configure(wraplength=max(320, e.width - 70)),
            ),
            add="+",
        )

    def _sync_status_visibility(self) -> None:
        # Keep the area between URL input and detected card completely clean
        self.status_label.pack_forget()

    @staticmethod
    def _is_offline_stream_error(err_msg: str) -> bool:
        low = (err_msg or "").lower()
        return any(
            kw in low
            for kw in (
                "offline",
                "оффлайн",
                "не ведет трансляцию",
                "not live",
                "is_not_live",
                "live event will begin",
                "upcoming",
                "scheduled",
                "unable to find stream url",
                "currently away",
                "private show",
                "private mode",
                "приватном режиме",
            )
        )

    @staticmethod
    def _is_live_source_candidate(url: str) -> bool:
        u = (url or "").lower()
        src = detect_source_name(url)
        return (
            "Live" in src
            or "twitch.tv/" in u
            or "kick.com/" in u
            or "youtube.com/" in u
            or "youtu.be/" in u
            or ".m3u8" in u
        )

    def _update_download_btn_state(self) -> None:
        if not hasattr(self, "download_btn"):
            return
        if getattr(self, "_is_analyzing", False):
            self.download_btn.configure(text=self.tr("analyzing_btn"), state=tk.DISABLED)
        elif getattr(self, "_watch_mode_ready", False):
            self.download_btn.configure(text=self.tr("watch_live_btn"), state=tk.NORMAL)
        elif not getattr(self, "_url_analyzed", False):
            self.download_btn.configure(text=self._current_download_btn_text(), state=tk.DISABLED)
        else:
            self.download_btn.configure(text=self._current_download_btn_text(), state=tk.NORMAL)

    def _set_busy(self, is_busy: bool, status_msg: str) -> None:
        super()._set_busy(is_busy, status_msg)
        self._update_download_btn_state()
        self.status_label.pack_forget()

    def set_output_format(self, fmt: str) -> None:
        super().set_output_format(fmt)
        self._update_download_btn_state()

    def _on_app_update_checked(self, res: dict, manual: bool = False) -> None:
        super()._on_app_update_checked(res, manual=manual)
        if hasattr(self, "btn_header_update"):
            if res.get("has_update"):
                ver = res.get("latest_version", "")
                self.btn_header_update.configure(text=self.tr("btn_apply_app_update", ver=ver))
                if self.btn_header_update.winfo_manager() != "pack":
                    self.btn_header_update.pack(side=tk.RIGHT, padx=(0, 8), before=self.quick_theme_btn)
            elif self.btn_header_update.winfo_manager() == "pack":
                self.btn_header_update.pack_forget()

    def _retranslate_ui(self, old_lang: str) -> None:
        super()._retranslate_ui(old_lang)
        self._update_download_btn_state()
        if hasattr(self, "btn_header_update") and getattr(self, "_pending_app_update", None):
            ver = self._pending_app_update.get("latest_version", "")
            self.btn_header_update.configure(text=self.tr("btn_apply_app_update", ver=ver))

    def start_download(self) -> None:
        if not getattr(self, "_url_analyzed", False) or getattr(self, "_is_analyzing", False):
            return
        super().start_download()

    def _on_url_change(self) -> None:
        super()._on_url_change()
        url = self.url_var.get().strip()
        if url:
            slug = extract_stream_slug(url) or "Stream"
            src_label = self._detect_source_from_url(url)
            self.card_title_label.configure(text=f"{src_label}: {slug}")

        if self._analyze_after_id is not None:
            try:
                self.root.after_cancel(self._analyze_after_id)
            except Exception:
                pass
            self._analyze_after_id = None

        if not url:
            self._last_analyzed_url = ""
            self._url_analyzed = False
            self._is_analyzing = False
            self.status_var.set("")
            self._update_download_btn_state()
            return

        if url != self._last_analyzed_url:
            if re.match(r"^https?://\S{4,}", url, re.IGNORECASE):
                self._url_analyzed = False
                self._is_analyzing = True
                self._update_download_btn_state()
                self._update_card_meta()
                self._analyze_after_id = self.root.after(100, lambda u=url: self._auto_analyze_url(u))
            else:
                self._url_analyzed = False
                self._is_analyzing = False
                self._update_download_btn_state()
                self._update_card_meta()

    def _refresh_quality_combo(self, select_default: bool = False) -> None:
        super()._refresh_quality_combo(select_default=select_default)
        if not self._is_mp3_mode():
            vals = list(self.quality_combo.cget("values"))
            if vals:
                # Default video quality to Best Quality (index 0), never 144p (index 1)
                if select_default or self._saved_video_quality not in vals:
                    self.quality_combo.current(0)

    def _on_qualities_fetched(self, data: list[dict] | dict) -> None:
        super()._on_qualities_fetched(data)
        if not self._is_mp3_mode():
            vals = list(self.quality_combo.cget("values"))
            if vals:
                self.quality_combo.current(0)
                if not getattr(self, "_fetched_title", None):
                    self._update_filename_suggestion()

    def _update_card_meta(self) -> None:
        u = self.url_var.get().strip()
        fmt_tag = "MP3" if self._is_mp3_mode() else "MP4"
        if u:
            src_name = getattr(self, "_fetched_source", None) or self._detect_source_from_url(u)
            if getattr(self, "_is_analyzing", False):
                self.card_meta_label.configure(text=f"{src_name} · {self.tr('analyzing_btn')}")
            elif self._last_duration is not None or self.extracted_formats:
                dur = self._last_duration
                dur_str = f"{int(dur // 60)}:{int(dur % 60):02d}" if dur else ("Live" if self.is_live else ("Audio" if self._is_mp3_mode() else "VOD"))
                self.card_meta_label.configure(text=f"{src_name} · {dur_str} · {fmt_tag}")
            else:
                self.card_meta_label.configure(text=f"{src_name} · {'Live' if self.is_live else fmt_tag}")
        else:
            self.card_meta_label.configure(text=self.tr("card_default_meta"))

    def _auto_analyze_url(self, target_url: str) -> None:
        self._analyze_after_id = None
        current = self.url_var.get().strip()
        if not current or current != target_url:
            return
        self._last_analyzed_url = target_url
        self._analyze_seq += 1
        seq = self._analyze_seq
        self._is_analyzing = True
        self._url_analyzed = False
        self._update_download_btn_state()
        self._update_card_meta()

        referer = self.referer_var.get().strip() or None
        headers = {"Referer": referer} if referer else None
        cookies = self.cookie_var.get().strip() or None
        cookie_browser = self._get_cookie_browser()
        lang = self.current_lang

        def _worker() -> None:
            try:
                info = self.downloader.get_info(
                    target_url,
                    headers=headers,
                    cookies=cookies,
                    cookies_from_browser=cookie_browser,
                    lang=lang,
                )
                self._safe_after(self._on_auto_analyzed, seq, target_url, info)
            except Exception as exc:
                self._safe_after(self._on_auto_analyze_err, seq, target_url, str(exc))

        threading.Thread(target=_worker, daemon=True).start()

    def _on_auto_analyzed(self, seq: int, target_url: str, info: dict[str, Any]) -> None:
        if seq != self._analyze_seq or self.url_var.get().strip() != target_url:
            return
        self._is_analyzing = False
        self._watch_mode_ready = False
        self._url_analyzed = True
        self._on_qualities_fetched(info)
        self.status_var.set("")
        self._update_download_btn_state()

    def _on_auto_analyze_err(self, seq: int, target_url: str, err_msg: str) -> None:
        if seq != self._analyze_seq or self.url_var.get().strip() != target_url:
            return
        self._is_analyzing = False
        src_name = self._detect_source_from_url(target_url)
        if self._is_offline_stream_error(err_msg) and self._is_live_source_candidate(target_url):
            self._watch_mode_ready = True
            self._url_analyzed = True
            self.is_live = True
            self.status_var.set("")
            self._update_download_btn_state()
            offline_txt = "Оффлайн · Готово к ожиданию" if self.current_lang == "ru" else "Offline · Ready to watch"
            self.card_meta_label.configure(text=f"{src_name} · {offline_txt}")
            return
        self._watch_mode_ready = False
        self._url_analyzed = False
        self.status_var.set("")
        self._update_download_btn_state()
        clean_err = re.sub(r";\s*please report this issue.*$", "", err_msg, flags=re.IGNORECASE).strip()
        clean_err = re.sub(r"^Failed to fetch formats for\s+https?://\S+?:\s*", "", clean_err, flags=re.IGNORECASE).strip()
        if "://" not in clean_err and ":" in clean_err:
            clean_err = clean_err.split(":", 1)[-1].strip() or clean_err
        self.card_meta_label.configure(text=f"{src_name} · ✕ {clean_err[:84]}")

    def _fetch_preview_thumbnail(self, data: Any, url: str) -> None:
        thumb_url = data.get("thumbnail") if isinstance(data, dict) else None
        if not thumb_url and url:
            m = re.search(r"(?:v=|\/|youtu\.be\/|shorts\/)([a-zA-Z0-9_-]{11})", url)
            if m:
                thumb_url = f"https://img.youtube.com/vi/{m.group(1)}/hqdefault.jpg"
        if not thumb_url:
            return

        ffmpeg_exe = _resolve_ffmpeg_exe()

        def _worker() -> None:
            try:
                req = urllib.request.Request(thumb_url, headers={"User-Agent": DEFAULT_USER_AGENT})
                with urllib.request.urlopen(req, timeout=4.0) as resp:
                    raw_data = resp.read()

                png_bytes: bytes | None = None
                try:
                    import io
                    from PIL import Image

                    im = Image.open(io.BytesIO(raw_data)).convert("RGB").resize((74, 44), Image.Resampling.LANCZOS)
                    buf = io.BytesIO()
                    im.save(buf, format="PNG")
                    png_bytes = buf.getvalue()
                except ImportError:
                    if ffmpeg_exe:
                        proc = subprocess.run(
                            [
                                ffmpeg_exe, "-y", "-v", "error",
                                "-i", "pipe:0",
                                "-vf", "scale=74:44:force_original_aspect_ratio=increase,crop=74:44",
                                "-f", "image2pipe", "-vcodec", "png", "pipe:1",
                            ],
                            input=raw_data,
                            capture_output=True,
                            timeout=5,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000) if sys.platform == "win32" else 0,
                        )
                        if proc.returncode == 0 and proc.stdout:
                            png_bytes = proc.stdout

                if not png_bytes:
                    return
                b64 = base64.b64encode(png_bytes).decode("ascii")

                def _apply() -> None:
                    try:
                        if getattr(self, "_card_visible", False):
                            self._preview_photo = tk.PhotoImage(data=b64)
                            self.lbl_film_icon.configure(image=self._preview_photo, text="")
                    except Exception:
                        pass

                self._safe_after(_apply)
            except Exception:
                pass

        threading.Thread(target=_worker, daemon=True).start()

    def _detect_source_from_url(self, url: str) -> str:
        return detect_source_name(url)

    def _apply_source_preset(self, src: str) -> None:
        if src in ("Twitch Live", "Live Stream (HLS)", "Прямая трансляция (Live HLS)", "Live Broadcast (HLS)"):
            self.is_live = True
            self.download_btn.configure(text=self._current_download_btn_text())
            self.cancel_btn.configure(text=self.tr("finish_save_btn"))
            self.threads_var.set("1 поток (Live)" if self.current_lang == "ru" else "1 thread (Live)")
            self.details_var.set(self.tr("hint_preset_live"))
        elif "YouTube" in src:
            self.is_live = False
            self.download_btn.configure(text=self._current_download_btn_text())
            self.cancel_btn.configure(text=self.tr("cancel_btn"))
            self.threads_var.set("16 потоков (DASH)" if self.current_lang == "ru" else "16 threads (DASH)")
            self.details_var.set(self.tr("hint_preset_youtube"))
        elif "Protected" in src or "Защищенный" in src:
            self.is_live = False
            self.download_btn.configure(text=self._current_download_btn_text())
            self.cancel_btn.configure(text=self.tr("cancel_btn"))
            self.threads_var.set("2 потока (Safe)" if self.current_lang == "ru" else "2 threads (Safe)")
            self.details_var.set(self.tr("hint_preset_recume"))
        else:
            self.is_live = False
            self.download_btn.configure(text=self._current_download_btn_text())
            self.cancel_btn.configure(text=self.tr("cancel_btn"))
            self.details_var.set("")
        self._update_filename_suggestion()

    def _quick_toggle_theme(self) -> None:
        self.set_theme("light" if self.current_theme == "dark" else "dark")
        self._retranslate_readout_extras()

    def _retranslate_ui(self, old_lang: str) -> None:
        super()._retranslate_ui(old_lang)
        self._retranslate_readout_extras()

    def _retranslate_readout_extras(self) -> None:
        if hasattr(self, "quick_theme_btn"):
            self.quick_theme_btn.configure(text="☀" if self.current_theme == "dark" else "☾")
        if hasattr(self, "demo_toggle_btn"):
            self.demo_toggle_btn.configure(
                text=self.tr("demo_btn_on") if self._demo_mode else self.tr("demo_btn_off"),
                style="FilterActive.TButton" if self._demo_mode else "FilterInactive.TButton",
            )

    def _toggle_demo(self) -> None:
        self._demo_mode = not self._demo_mode
        if self._demo_mode:
            now = time.time()
            t_live = DownloadTask(
                task_id=901,
                url="https://www.twitch.tv/demo_channel",
                source_name="Twitch Live",
                out_path="downloads/twitch_stream_2026-12-09.mp4",
                format_id="best",
                quality_label="1080p60",
                headers={},
                cookies=None,
                concurrent_fragments=1,
                is_live=True,
            )
            t_live.filename = "[DEMO] twitch_stream_2026-12-09.mp4"
            t_live.live_start_time = now - 245
            t_live.downloaded_bytes = int(412.6 * 1024 * 1024)
            t_live.speed = 2.84 * 1024 * 1024

            t_vod = DownloadTask(
                task_id=902,
                url="https://example.com/hls/conference_1080p.m3u8",
                source_name="HLS Stream",
                out_path="downloads/conference_talk_1080p.mp4",
                format_id="1080p",
                quality_label="1080p",
                headers={},
                cookies=None,
                concurrent_fragments=8,
                is_live=False,
            )
            t_vod.filename = "[DEMO] conference_talk_1080p.mp4"
            t_vod.percent = 64.2
            t_vod.speed = 6.42 * 1024 * 1024
            t_vod.eta = 98
            t_vod.downloaded_bytes = int(1180 * 1024 * 1024)

            t_done = DownloadTask(
                task_id=903,
                url="https://www.youtube.com/watch?v=demo",
                source_name="YouTube",
                out_path="downloads/podcast_session.mp3",
                format_id=None,
                quality_label="320k",
                headers={},
                cookies=None,
                concurrent_fragments=16,
                is_live=False,
                audio_only=True,
            )
            t_done.filename = "[DEMO] podcast_session.mp3"
            t_done.is_finished = True
            t_done.percent = 100.0
            t_done.downloaded_bytes = int(42.8 * 1024 * 1024)

            for dt in (t_done, t_vod, t_live):
                self.tasks[dt.task_id] = dt
        else:
            for tid in [k for k in self.tasks if k in (901, 902, 903)]:
                del self.tasks[tid]

        self._last_queue_signature = None
        self._retranslate_readout_extras()
        self._render_queue()

    def _cancel_task_by_id(self, task_id: int) -> None:
        if task_id in (901, 902, 903) and self._demo_mode:
            t = self.tasks.get(task_id)
            if t:
                t.is_finished = True
                t.speed = 0.0
                if not t.is_live:
                    t.was_cancelled = True
                self._last_queue_signature = None
                self._render_queue()
            return
        super()._cancel_task_by_id(task_id)

    def _compute_bar_chars(self) -> int:
        try:
            canvas_w = self.queue_canvas.winfo_width()
        except tk.TclError:
            canvas_w = 0
        # Account for scrollbar (14px), card padding (20px), left indent (22px), and safety margin (48px)
        usable = (canvas_w if canvas_w > 160 else 700) - 104
        return max(20, min(92, usable // max(6, self._bar_char_width)))

    def _ascii_bar_text(self, task: DownloadTask) -> str:
        chars = self._compute_bar_chars()
        if getattr(task, "is_waiting", False) and not task.is_finished:
            # Gentle radar sweep for waiting streams
            dots = ["⠐" if i == (self._ascii_phase % chars) else "⠄" for i in range(chars)]
            return "".join(dots)
        if task.is_live and not task.is_finished:
            return format_ascii_live_wave(self._ascii_phase, width=chars)
        if not task.is_finished:
            pct = task.percent if task.percent is not None else 0.0
            return format_ascii_vod_bar(pct, self._ascii_phase, width=chars)
        return "⣿" * chars

    def _refresh_ascii_bars_width(self) -> None:
        for task, lbl in self._ascii_bar_refs:
            try:
                if lbl.winfo_exists() and not task.is_finished:
                    lbl.configure(text=self._ascii_bar_text(task))
            except tk.TclError:
                pass

    def _format_task_meta(self, task: DownloadTask) -> str:
        src = (getattr(task, "source_name", "") or "").strip()
        if src.startswith(("Автоопределение", "⚡ Автоопределение", "Auto-detect")):
            src = detect_source_name(task.url)
        prefix = f"{src} · " if src else ""

        if getattr(task, "is_waiting", False) and not task.is_finished:
            chk = f" · {task.last_wait_check}" if getattr(task, "last_wait_check", None) else ""
            if task.downloaded_bytes > 0:
                mb = task.downloaded_bytes / (1024 * 1024)
                return f"{prefix}{self.tr('waiting_live_meta')} ({mb:.1f} MB){chk}"
            return f"{prefix}{self.tr('waiting_live_meta')}{chk}"
        if task.is_live and not task.is_finished:
            elapsed = int(time.time() - task.live_start_time) if task.live_start_time else 0
            em, es = divmod(elapsed, 60)
            mb = task.downloaded_bytes / (1024 * 1024)
            return f"{prefix}{self.tr('recording_lbl')} · {em:02d}:{es:02d} · {mb:.1f} MB"
        if not task.is_finished:
            pct = task.percent if task.percent is not None else 0.0
            eta_str = f"{int(task.eta // 60):02d}:{int(task.eta % 60):02d}" if task.eta else "--:--"
            return f"{prefix}{pct:.1f}% · {self.tr('left_lbl')} {eta_str}"
        if task.was_cancelled:
            return f"{prefix}{self.tr('menu_cancel')}"
        if task.error_message:
            return f"{prefix}{task.error_message[:44]}"
        if task.produced_file and not os.path.exists(task.produced_file):
            return f"{prefix}{self.tr('file_deleted_lbl')}"
        mb = task.downloaded_bytes / (1024 * 1024)
        return f"{prefix}{self.tr('finished_lbl')} · {mb:.1f} MB" if mb > 0 else f"{prefix}{self.tr('finished_lbl')}"

    def _format_speed_badge(self, task: DownloadTask) -> str:
        if getattr(task, "is_waiting", False) and not task.is_finished:
            return self.tr("waiting_badge")
        spd = (task.speed / (1024 * 1024)) if task.speed else 0.0
        if task.is_live:
            return f"{spd:.1f} MB/s · REC" if spd > 0 else self.tr("rec_badge")
        pct = task.percent if task.percent is not None else 0.0
        return f"{spd:.1f} MB/s · {pct:.0f}%" if spd > 0 else f"{pct:.0f}%"

    def _queue_signature(self) -> tuple:
        flt = getattr(self, "queue_filter_mode", "all")
        return (
            flt,
            self.current_lang,
            tuple(
                (
                    tid,
                    t.filename,
                    t.source_name,
                    t.is_finished,
                    t.is_live,
                    t.was_cancelled,
                    bool(t.error_message),
                    getattr(t, "is_waiting", False),
                    t.cancel_event.is_set(),
                    bool(t.produced_file and os.path.exists(t.produced_file)),
                )
                for tid, t in self.tasks.items()
            ),
        )

    def _tick_tasks(self) -> None:
        sig = self._queue_signature()
        if sig != self._last_queue_signature:
            if not getattr(self, "_queue_pointer_down", False):
                self._render_queue()
        else:
            for tid, (meta_lbl, spd_lbl) in list(self._card_live_refs.items()):
                task = self.tasks.get(tid)
                if not task:
                    continue
                try:
                    if meta_lbl.winfo_exists():
                        meta_lbl.configure(text=self._format_task_meta(task))
                    if spd_lbl is not None and spd_lbl.winfo_exists() and not task.is_finished:
                        spd_lbl.configure(text=self._format_speed_badge(task))
                except tk.TclError:
                    pass
            self._update_footer_telemetry()

        try:
            self.root.after(800, self._tick_tasks)
        except (tk.TclError, RuntimeError):
            pass

    def _ascii_animation_tick(self) -> None:
        self._ascii_phase = (self._ascii_phase + 1) % 64
        if self._demo_mode and 902 in self.tasks:
            dv = self.tasks[902]
            if not dv.is_finished:
                dv.percent = ((dv.percent or 0.0) + 0.35) % 100.0
        alive: list[tuple[DownloadTask, ttk.Label]] = []
        for task, lbl in self._ascii_bar_refs:
            try:
                if lbl.winfo_exists() and not task.is_finished:
                    lbl.configure(text=self._ascii_bar_text(task))
                    alive.append((task, lbl))
            except tk.TclError:
                pass
        self._ascii_bar_refs = alive

        if hasattr(self, "lbl_film_icon") and getattr(self, "_card_visible", False) and not getattr(self, "_preview_photo", None):
            try:
                if any(not t.is_finished for t in self.tasks.values()):
                    self.lbl_film_icon.configure(text=_BRAILLE_SPIN[self._ascii_phase % len(_BRAILLE_SPIN)])
                else:
                    self.lbl_film_icon.configure(text="▶")
            except tk.TclError:
                pass

        try:
            self.root.after(150, self._ascii_animation_tick)
        except (tk.TclError, RuntimeError):
            pass

    def _open_in_folder(self, filepath: str) -> None:
        if not filepath:
            return
        norm = os.path.normpath(filepath)
        if sys.platform == "win32":
            if os.path.isfile(norm):
                subprocess.Popen(["explorer", "/select,", norm])
            elif os.path.isdir(os.path.dirname(norm)):
                os.startfile(os.path.dirname(norm))  # type: ignore[attr-defined]
        else:
            parent = os.path.dirname(norm)
            if os.path.isdir(parent):
                subprocess.Popen(["xdg-open", parent])

    def _render_queue(self) -> None:
        self._ascii_bar_refs = []
        self._card_live_refs = {}
        self._last_queue_signature = self._queue_signature()
        super()._render_queue()

        cards = [w for w in self.queue_items_frame.winfo_children() if isinstance(w, ttk.Frame)]
        filter_mode = getattr(self, "queue_filter_mode", "all")
        shown = []
        for task in self.tasks.values():
            if filter_mode == "active" and task.is_finished:
                continue
            if filter_mode == "history" and not task.is_finished:
                continue
            shown.append(task)

        for card_frame, task in zip(cards, reversed(shown)):
            children = card_frame.winfo_children()
            badge_lbl_ref = None
            if len(children) >= 1:
                r1 = children[0]
                r1.configure(style="Surface.TFrame")
                title_lbl_ref = None
                for w in r1.winfo_children():
                    if isinstance(w, ttk.Label) and w.cget("style") == "TaskTitle.TLabel":
                        title_lbl_ref = w
                    elif isinstance(w, ttk.Label) and w.cget("style") in ("TaskPct.TLabel", "TaskRecBadge.TLabel"):
                        badge_lbl_ref = w
                        if not task.is_finished:
                            w.configure(
                                text=self._format_speed_badge(task),
                                style="TaskRecBadge.TLabel" if task.is_live else "TaskSpeed.TLabel",
                            )
                has_file = bool(task.produced_file and os.path.exists(task.produced_file))
                if task.is_finished and has_file:
                    folder_btn = ttk.Button(
                        r1,
                        text=self.tr("btn_open_folder"),
                        style="FolderOpen.TButton",
                        cursor="hand2",
                        command=lambda p=task.produced_file: self._open_in_folder(p),
                    )
                    pack_kw = {"side": tk.RIGHT}
                    if title_lbl_ref is not None:
                        pack_kw["before"] = title_lbl_ref
                    folder_btn.pack(**pack_kw)

            if len(children) >= 2:
                children[1].configure(style="Surface.TFrame")
                r2_children = children[1].winfo_children()
                if r2_children and isinstance(r2_children[0], ttk.Label):
                    r2_children[0].configure(text=self._format_task_meta(task))
                    self._card_live_refs[task.task_id] = (r2_children[0], badge_lbl_ref)

            for ch in children[2:]:
                ch.destroy()

            if not task.is_finished:
                r3 = ttk.Frame(card_frame, style="Surface.TFrame")
                r3.pack(fill=tk.X, pady=(4, 0), padx=(22, 0))
                bar_style = "AsciiLiveBar.TLabel" if task.is_live else "AsciiBar.TLabel"
                ascii_lbl = ttk.Label(r3, text=self._ascii_bar_text(task), style=bar_style)
                ascii_lbl.pack(fill=tk.X, anchor=tk.W)
                self._ascii_bar_refs.append((task, ascii_lbl))


def run_readout_gui(start_demo: bool = False) -> int:
    """Launch the clean Readout Rec:yummy desktop application."""
    root = tk.Tk()
    ReadoutVideoDownloaderApp(root, start_demo=start_demo)
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(run_readout_gui(start_demo="--demo" in sys.argv[1:]))
