"""Tests for Video Downloader GUI."""

import os
import tkinter as tk
import pytest

from video_downloader.gui import VideoDownloaderApp


@pytest.fixture
def tk_root(monkeypatch, tmp_path):
    """Create a hidden Tkinter root for GUI testing with isolated config."""
    import time
    import video_downloader.gui as gui_mod
    monkeypatch.setattr(gui_mod, "CONFIG_FILE", str(tmp_path / "test_config.json"))
    root = None
    for attempt in range(5):
        try:
            root = tk.Tk()
            break
        except Exception:
            if attempt == 4:
                raise
            time.sleep(0.1)
    root.withdraw()
    yield root
    try:
        root.destroy()
    except Exception:
        pass


def test_gui_init(tk_root):
    app = VideoDownloaderApp(tk_root)
    assert app.root.title() in ("Recummy", "Video Downloader")
    assert os.path.exists(app.output_dir_var.get())
    assert str(app.cancel_btn["state"]) == "disabled"
    assert str(app.download_btn["state"]) == "normal"



def test_gui_on_qualities_fetched(tk_root):
    app = VideoDownloaderApp(tk_root)
    mock_formats = [
        {"format_id": "720", "label": "720p", "bandwidth": 2000000},
        {"format_id": "360", "label": "360p", "bandwidth": 800000},
    ]
    app._on_qualities_fetched(mock_formats)
    values = app.quality_combo["values"]
    assert "Лучшее качество (Best)" in values
    assert any("720p" in v for v in values)
    assert any("360p" in v for v in values)
    assert "Худшее качество (Worst)" in values


def test_gui_on_download_progress(tk_root):
    app = VideoDownloaderApp(tk_root)
    progress_event = {
        "status": "downloading",
        "percent": 45.5,
        "downloaded_bytes": 1024 * 1024 * 5,
        "speed": 1024 * 1024 * 2,
        "eta": 15,
    }
    app._on_download_progress(progress_event)
    assert app.progress_bar["value"] == 45.5
    assert "45.5%" in app.status_var.get()
    assert "2.00 MB/s" in app.details_var.get()
    assert "00:15" in app.details_var.get()


def test_gui_cancellation_flag(tk_root):
    app = VideoDownloaderApp(tk_root)
    assert not app.cancel_event.is_set()
    app.cancel_download()
    assert app.cancel_event.is_set()
    assert "Отмена" in app.status_var.get()


def test_gui_live_stream_ui(tk_root):
    app = VideoDownloaderApp(tk_root)
    live_info = {
        "formats": [{"format_id": "best", "label": "1080p", "bandwidth": 3000000}],
        "is_live": True,
    }
    app._on_qualities_fetched(live_info)
    assert app.is_live is True
    assert "Прямой эфир" in app.status_var.get()
    assert "Запись эфира" in app.download_btn["text"]

    app.cancel_download()
    assert app.cancel_event.is_set()
    assert "Завершение записи" in app.status_var.get()


def test_gui_live_stream_progress(tk_root):
    app = VideoDownloaderApp(tk_root)
    app.is_live = True
    app.live_start_time = 1000.0
    import time
    app.live_start_time = time.time() - 65  # 1 min 5 sec ago

    progress_event = {
        "status": "downloading",
        "is_live": True,
        "downloaded_bytes": 10 * 1024 * 1024,
        "speed": 2 * 1024 * 1024,
    }
    app._on_download_progress(progress_event)
    assert "Идет запись: 01:05" in app.status_var.get()
    assert "Записано: 10.0 MB" in app.status_var.get()
    assert "2.00 MB/s" in app.status_var.get()
    assert "Завершить и сохранить" in app.cancel_btn["text"]


def test_gui_paste_handling(tk_root):
    app = VideoDownloaderApp(tk_root)
    # Simulate clipboard containing URL
    tk_root.clipboard_clear()
    tk_root.clipboard_append("https://example.com/video.mp4\n")
    # Simulate paste event in url_entry
    result = app._on_url_entry_paste(None)
    assert result == "break"
    assert app.url_var.get() == "https://example.com/video.mp4"


def test_gui_url_change_resets_live_state(tk_root):
    app = VideoDownloaderApp(tk_root)
    app.is_live = True
    app.download_btn.configure(text="🔴 Запись эфира")
    from video_downloader.url_utils import _d
    app.url_var.set(f"https://{_d('bWVkaWFmcm9udC5uZXQ=')}/vod/model1/2026-10-17,19-21/index.m3u8")
    assert app.is_live is False
    assert "Скачать" in app.download_btn["text"]
    assert "2 потока" in app.threads_var.get()


def test_gui_vod_progress_determinate(tk_root):
    app = VideoDownloaderApp(tk_root)
    app.is_live = False
    progress_event = {
        "status": "downloading",
        "is_live": False,
        "downloaded_bytes": 5 * 1024 * 1024,
        "total_bytes": 10 * 1024 * 1024,
        "percent": 50.0,
        "speed": 1 * 1024 * 1024,
        "eta": 5,
    }
    app._on_download_progress(progress_event)
    assert app.is_live is False
    assert "50.0%" in app.status_var.get()
def test_gui_source_selection_presets(tk_root):
    app = VideoDownloaderApp(tk_root)
    # Test selecting Live Broadcast preset
    app.source_var.set("Прямая трансляция (Live HLS)")
    assert app.is_live is True
    assert "Запись эфира" in app.download_btn["text"]
    assert "Завершить и сохранить" in app.cancel_btn["text"]
    assert "1 поток" in app.threads_var.get()
    assert "Прямой эфир" in app.details_var.get()

    # Test selecting YouTube
    app.source_var.set("Видео: YouTube")
    assert app.is_live is False
    assert "Скачать" in app.download_btn["text"]
    assert "16 потоков" in app.threads_var.get()
    assert "YouTube" in app.details_var.get()

    # Test selecting Protected Stream
    app.source_var.set("Защищенный поток (Token HLS)")
    assert app.is_live is False
    assert "2 потока" in app.threads_var.get()


def test_gui_auto_detection_presets(tk_root):
    from video_downloader.url_utils import _d

    app = VideoDownloaderApp(tk_root)
    app.source_var.set("⚡ Автоопределение (по ссылке)")

    # Live broadcast URL
    app.url_var.set(f"https://{_d('c3RyaXBjaGF0')}.com/sweet_model")
    assert app.is_live is True
    assert "Запись эфира" in app.download_btn["text"]

    # YouTube URL
    app.url_var.set("https://youtube.com/watch?v=dQw4w9WgXcQ")
    assert app.is_live is False
    assert "Скачать" in app.download_btn["text"]
    assert "16 потоков" in app.threads_var.get()

    # Protected token HLS URL
    app.url_var.set(f"https://f62.{_d('bWVkaWFmcm9udC5uZXQ=')}/vod/model/time/index.m3u8")
    assert app.is_live is False
    assert "2 потока" in app.threads_var.get()


def test_gui_parallel_downloads_manager(monkeypatch, tk_root):
    app = VideoDownloaderApp(tk_root)

    # Mock Downloader.download to block until cancelled
    def fake_download(*args, **kwargs):
        cancel_check = kwargs.get("cancel_check")
        while not (cancel_check and cancel_check()):
            import time
            time.sleep(0.05)
        from video_downloader.errors import DownloadCancelledError
        raise DownloadCancelledError("Cancelled")

    monkeypatch.setattr(app.downloader, "download", fake_download)

    from video_downloader.url_utils import _d

    # Launch Task 1: Live stream
    app.url_var.set(f"https://{_d('c3RyaXBjaGF0')}.com/model_1")
    app.start_download()
    assert len(app.tasks) == 1
    task1 = app.tasks[1]
    assert task1.task_id == 1
    assert task1.is_live is True
    assert app.tree.exists("1")

    # Launch Task 2: YouTube video
    app.url_var.set("https://youtube.com/watch?v=123")
    app.start_download()
    assert len(app.tasks) == 2
    task2 = app.tasks[2]
    assert task2.task_id == 2
    assert task2.is_live is False
    assert app.tree.exists("2")

    # Verify both tasks are running concurrently
    assert task1.thread.is_alive()
    assert task2.thread.is_alive()
    assert not task1.cancel_event.is_set()
    assert not task2.cancel_event.is_set()

    # Select Task 1 in Treeview and cancel it
    app.tree.selection_set("1")
    app._on_tree_select(None)
    app._cancel_selected_task()

    assert task1.cancel_event.is_set()
    # Task 2 MUST NOT be cancelled!
    assert not task2.cancel_event.is_set()
    assert task2.thread.is_alive()

    # Clean up Task 2
    task2.cancel_event.set()
    task1.thread.join(timeout=1.0)
    task2.thread.join(timeout=1.0)


def test_gui_paste_no_duplicate(tk_root):
    app = VideoDownloaderApp(tk_root)
    app.root.clipboard_clear()
    app.root.clipboard_append("https://cdn.example.com/video_single_paste")

    app.url_entry.delete(0, "end")
    # Simulate <<Paste>> followed immediately by duplicate event
    app._safe_paste(app.url_entry)
    app._safe_paste(app.url_entry)

    # Must be pasted exactly ONCE
    assert app.url_entry.get() == "https://cdn.example.com/video_single_paste"

    # Also test keycode 86 (RU: М / EN: V) dispatch
    class DummyKeyEvent:
        def __init__(self, widget, keycode, state):
            self.widget = widget
            self.keycode = keycode
            self.state = state

    app.url_entry.delete(0, "end")
    app._last_paste_time = 0.0
    evt = DummyKeyEvent(app.url_entry, keycode=86, state=4)
    res = app._safe_paste(evt.widget)
    assert res == "break"
    assert app.url_entry.get() == "https://cdn.example.com/video_single_paste"


def test_gui_token_expired_and_resume(tk_root, tmp_path):
    from video_downloader.downloader import Downloader
    from video_downloader.errors import TokenExpiredError
    from video_downloader.gui import DownloadTask

    app = VideoDownloaderApp(tk_root)
    app.output_dir_var.set(str(tmp_path))

    url_old = "https://cdn.example.com/hl/creator_two/2026-10-25,18-57/index.m3u8?token=old"
    app.url_var.set(url_old)

    task = DownloadTask(
        task_id=1,
        url=url_old,
        source_name="Protected Stream (Token HLS)",
        out_path=str(tmp_path / "creator_two_2026-10-25_18-57_max.mp4"),
        format_id="best",
        quality_label="best",
        headers=None,
        cookies=None,
        concurrent_fragments=2,
        is_live=False,
    )
    app.tasks[1] = task
    app.tree.insert("", "end", iid="1", values=("#1", task.filename, "Protected", "best", "0.0%", "---", task.status))
    app.tree.selection_set("1")

    # Simulate token expired event at 30.5%
    os.makedirs(task.cache_dir, exist_ok=True)
    with open(os.path.join(task.cache_dir, "download.part"), "wb") as f:
        f.write(b"partial_fragments")

    app._on_task_token_expired(1, TokenExpiredError("HTTP 410 Gone", percent=30.5))

    assert task.is_token_expired is True
    assert task.is_finished is True
    assert "30.5%" in task.status
    assert str(app.task_refresh_btn["state"]) == "normal"
    assert str(app.task_save_partial_btn["state"]) == "normal"

    # Auto-resume test: user pastes fresh URL for same stream
    url_fresh = "https://cdn.example.com/hl/creator_two/2026-10-25,18-57/index.m3u8?token=fresh_new_token"
    resumed = []

    def _mock_resume(t, new_u):
        resumed.append((t.task_id, new_u))

    app._resume_task_with_url = _mock_resume
    app.url_var.set(url_fresh)
    app.start_download()

    assert len(resumed) == 1
    assert resumed[0] == (1, url_fresh)


def test_gui_language_switching(tk_root):
    app = VideoDownloaderApp(tk_root)
    app.set_language("ru")
    assert app.current_lang == "ru"
    assert "Скачать" in app.download_btn["text"]

    # Switch to English
    app.set_language("en")
    assert app.current_lang == "en"
    assert "Download" in app.download_btn["text"]
    assert "Cancel" in app.cancel_btn["text"] or "Отмена" in app.cancel_btn["text"]
    assert "TASK" in app.mgr_frame["text"].upper() or "ОЧЕРЕДЬ" in app.mgr_frame["text"].upper() or "QUEUE" in app.mgr_frame["text"].upper()

    # Switch back to Russian
    app.set_language("ru")
    assert app.current_lang == "ru"
    assert "Скачать" in app.download_btn["text"]
    assert "Отмена" in app.cancel_btn["text"] or "Cancel" in app.cancel_btn["text"]
    assert "ОЧЕРЕДЬ" in app.mgr_frame["text"].upper() or "ДИСПЕТЧЕР" in app.mgr_frame["text"].upper()


def test_gui_theme_switching(tk_root):
    app = VideoDownloaderApp(tk_root)
    assert app.current_theme in ("dark", "light")

    app.set_theme("light")
    assert app.current_theme == "light"

    app.set_theme("dark")
    assert app.current_theme == "dark"


def test_gui_settings_dialog(tk_root, tmp_path):
    from video_downloader.gui import SettingsDialog

    app = VideoDownloaderApp(tk_root)
    app.set_language("ru")
    dlg = SettingsDialog(app)
    assert dlg.title() in ("Настройки", "Settings")

    # Simulate changing settings inside dialog
    dlg.temp_folder_var.set(str(tmp_path))
    dlg.temp_lang_var.set("English")
    dlg._save_and_close()

    assert app.current_lang == "en"
    assert app.output_dir_var.get() == str(tmp_path)


def test_gui_no_emojis(tk_root):
    app = VideoDownloaderApp(tk_root)
    banned_emojis = ["⚡", "🔴", "⬇", "⏹", "🔄", "💾", "🛠", "📁", "📂", "❌", "🧹", "💡", "☀️", "🌙"]
    for emoji in banned_emojis:
        assert emoji not in app.download_btn["text"]
        assert emoji not in app.cancel_btn["text"]
        assert emoji not in app.task_cancel_btn["text"]
        assert emoji not in app.task_refresh_btn["text"]
        assert emoji not in app.task_save_partial_btn["text"]
        assert emoji not in app.task_fix_compat_btn["text"]
        assert emoji not in app.task_open_file_btn["text"]
        assert emoji not in app.task_open_folder_btn["text"]
        assert emoji not in app.task_remove_btn["text"]
        assert emoji not in app.task_clear_btn["text"]




def test_gui_worker_uses_downloader_contract(monkeypatch, tk_root, tmp_path):
    import inspect
    from video_downloader.downloader import Downloader
    app = VideoDownloaderApp(tk_root)
    app.output_dir_var.set(str(tmp_path))
    calls = []
    def fake_download(**kwargs):
        inspect.signature(Downloader.download).bind(None, **kwargs)
        calls.append(kwargs)
        return str(tmp_path / 'video.mp4')
    monkeypatch.setattr(app.downloader, 'download', fake_download)
    app.url_var.set('https://example.com/video.mp4')
    app.start_download()
    app.tasks[1].thread.join(timeout=2)
    assert len(calls) == 1
    assert calls[0]['url'] == 'https://example.com/video.mp4'
    assert callable(calls[0]['progress_callback'])
    assert calls[0]['save_on_cancel'] is False


def test_cancel_waits_for_worker_before_marking_finished(tk_root):
    from video_downloader.gui import DownloadTask
    app = VideoDownloaderApp(tk_root)
    task = DownloadTask(1, 'https://example.com/v', 'test', 'v.mp4', None, 'best', None, None, 1, False)
    app.tasks[1] = task
    app._cancel_task_by_id(1)
    assert task.cancel_event.is_set()
    assert not task.is_finished
    assert not task.was_cancelled
    app._on_task_cancelled(1)
    assert task.is_finished and task.was_cancelled


def test_queue_refresh_preserves_pressed_stop_button(tk_root):
    from video_downloader.gui import DownloadTask
    app = VideoDownloaderApp(tk_root)
    task = DownloadTask(1, 'https://example.com/v', 'test', 'v.mp4', None, 'best', None, None, 1, False)
    app.tasks[1] = task
    app._render_queue()
    card = app.queue_items_frame.winfo_children()[0]
    app._queue_press(None)
    app._tick_tasks()
    assert card.winfo_exists()


def test_gui_mp3_mode_switching_and_download(monkeypatch, tk_root, tmp_path):
    app = VideoDownloaderApp(tk_root)
    app.output_dir_var.set(str(tmp_path))
    app.url_var.set("https://www.youtube.com/watch?v=dQw4w9WgXcQ")
    app._on_qualities_fetched({
        "title": "Test Track",
        "duration": 180,
        "is_live": False,
        "formats": [{"format_id": "137", "label": "1080p", "bandwidth": 3000000}],
    })
    assert app.filename_var.get() == "Test Track.mp4"

    # Switch to MP3 mode
    app.set_output_format("mp3")
    assert app.output_format_var.get() == "mp3"
    assert app.filename_var.get() == "Test Track.mp3"
    assert "MP3" in app.download_btn["text"]
    assert any("192 kbps" in v for v in app.quality_combo["values"])

    # Select 320 kbps and start download
    app.quality_var.set(app.quality_combo["values"][0])
    calls = []

    def fake_download(**kwargs):
        calls.append(kwargs)
        return str(tmp_path / "Test Track.mp3")

    monkeypatch.setattr(app.downloader, "download", fake_download)
    app.start_download()
    app.tasks[1].thread.join(timeout=2)

    assert len(calls) == 1
    assert calls[0]["audio_only"] is True
    assert calls[0]["audio_bitrate"] == "320k"
    assert calls[0]["output_path"].endswith(".mp3")

    # Switch back to MP4 restores video qualities and .mp4 filename
    app.set_output_format("mp4")
    assert app.filename_var.get() == "Test Track.mp4"
    assert any("1080p" in v for v in app.quality_combo["values"])


def test_gui_error_banner_wrapping_and_browser_cookies(tk_root):
    app = VideoDownloaderApp(tk_root)
    app.set_language("en")
    app.set_cookie_browser_combo.set("Firefox")
    app._on_settings_browser_change()
    assert app._get_cookie_browser() == "firefox"

    app.cookie_var.set("C:/fake/cookies.txt")
    app._clear_cookies()
    assert app.cookie_var.get() == ""

    app._on_error(app.tr("err_fetch_qualities", err="YouTube requires verification (bot check)."))
    assert "An error occurred during operation." in app.status_var.get()
    assert "Не удалось" not in app.status_var.get()
    assert int(app.status_label.cget("wraplength")) > 0
    assert str(app.status_label.cget("style")) == "StatusError.TLabel"


def test_gui_background_task_completion_preserves_live_record_button(tk_root):
    app = VideoDownloaderApp(tk_root)
    app.set_language("en")
    app.url_var.set("https://www.twitch.tv/kaicenat")
    app._on_qualities_fetched({
        "title": "KaiCenat (live)",
        "is_live": True,
        "formats": [{"label": "1080p", "format_id": "best"}],
    })
    assert app.is_live is True
    assert "Record" in app.download_btn.cget("text")

    # Background task completing or failing must NOT revert current form's Record button to Download
    app._on_download_complete("downloads/other.mp3", {})
    assert app.is_live is True
    assert "Record" in app.download_btn.cget("text")

    app._on_error("Some background error")
    assert app.is_live is True
    assert "Record" in app.download_btn.cget("text")
