"""Unit tests for the Readout Paper 280 desktop UI (gui_readout.py)."""

import tkinter as tk
from pathlib import Path
from tkinter import ttk

from video_downloader import gui, gui_readout


def test_ascii_progress_helpers() -> None:
    bar0 = gui_readout.format_ascii_vod_bar(0.0, 0, width=20)
    bar50 = gui_readout.format_ascii_vod_bar(50.0, 2, width=20)
    bar100 = gui_readout.format_ascii_vod_bar(100.0, 0, width=20)
    assert len(bar0) == 20
    assert len(bar50) == 20
    assert bar100 == "⣿" * 20
    assert "⣿" in bar50 and "⣀" in bar50

    wave = gui_readout.format_ascii_live_wave(3, width=24)
    assert len(wave) == 24


def test_readout_gui_clean_layout_auto_analyze_and_bars(tmp_path: Path, monkeypatch) -> None:
    cfg = tmp_path / "cfg.json"
    monkeypatch.setattr(gui, "CONFIG_FILE", str(cfg))

    root = tk.Tk()
    root.withdraw()
    try:
        app = gui_readout.ReadoutVideoDownloaderApp(root, start_demo=True)
        root.update_idletasks()

        assert app.root.title() == "Rec:yummy"
        assert app.title_label.winfo_ismapped() == 0
        assert not hasattr(app, "_badge_canvas")
        assert not hasattr(app, "_arrow_btn_canvas")
        assert app.tr("header_subtitle") == ""
        assert app.status_label.winfo_ismapped() == 0
        assert app.footer_dest_lbl.winfo_ismapped() == 0
        assert app.browse_btn.winfo_ismapped() == 0
        assert len(app._ascii_bar_refs) == 2

        cards = [w for w in app.queue_items_frame.winfo_children() if isinstance(w, ttk.Frame)]
        assert len(cards) == 3
        for card in cards:
            for row in card.winfo_children():
                assert row.cget("style") == "Surface.TFrame"

        # _tick_tasks updates in-place without rebuilding cards
        first_card_id = id(cards[0])
        app._tick_tasks()
        cards_after = [w for w in app.queue_items_frame.winfo_children() if isinstance(w, ttk.Frame)]
        assert id(cards_after[0]) == first_card_id

        expected_chars = app._compute_bar_chars()
        for _, lbl in app._ascii_bar_refs:
            assert isinstance(lbl, ttk.Label)
            assert len(lbl.cget("text")) == expected_chars

        # No unclickable dot separators between filter tabs
        q_filters = app.btn_tab_all.master
        assert not any(isinstance(w, ttk.Label) for w in q_filters.winfo_children())

        # Clean ASCII/text buttons without missing-glyph tofu boxes
        assert "\u2913" not in app.download_btn.cget("text")

        # Auto-analyze selects Best Quality (index 0), never 144p, and clean English meta
        app.set_language("en")
        app.url_var.set("https://www.youtube.com/watch?v=AwRQglWAJB0")
        app._analyze_seq = 7
        app._on_auto_analyzed(
            7,
            "https://www.youtube.com/watch?v=AwRQglWAJB0",
            {
                "title": "Sample Stream Title",
                "duration": 149,
                "is_live": False,
                "formats": [
                    {"label": "144p", "format_id": "160", "bandwidth": 80000},
                    {"label": "1080p", "format_id": "137", "bandwidth": 2500000},
                ],
            },
        )
        assert app.card_title_label.cget("text") == "Sample Stream Title"
        assert app.filename_var.get() == "Sample Stream Title.mp4"
        assert app.quality_var.get() == "Best Quality"
        assert "Автоопределение" not in app.card_meta_label.cget("text")
        assert app.card_meta_label.cget("text").startswith("YouTube")
        assert app.status_var.get() == ""

        # Source detection covers X, TikTok, Instagram, VK, Twitch
        assert app._detect_source_from_url("https://x.com/user/status/123/video/1") == "X (Twitter)"
        assert app._detect_source_from_url("https://www.tiktok.com/@user/video/456") == "TikTok"
        assert app._detect_source_from_url("https://www.instagram.com/reel/abc/") == "Instagram"
        assert app._detect_source_from_url("https://vk.com/video-1_2") == "VK"

        # Task queue card meta includes source name
        t_done_meta = app._format_task_meta(app.tasks[903])
        assert t_done_meta.startswith("YouTube · ")

        # Switching MP4 <-> MP3 preserves analyzed title instead of reverting to best.mp3
        app.set_output_format("mp3")
        assert app.filename_var.get() == "Sample Stream Title.mp3"
        app.set_output_format("mp4")
        assert app.filename_var.get() == "Sample Stream Title.mp4"

        # Smart fallback filenames never default to best.mp4 for Twitch/TikTok/X/YouTube
        from video_downloader.url_utils import suggest_filename

        assert suggest_filename("https://www.twitch.tv/relaxbeats", "best").startswith("relaxbeats_live_")
        assert suggest_filename("https://www.twitch.tv/videos/98765", "best").startswith("twitch_vod_98765")
        assert suggest_filename("https://youtu.be/8Zuh44rji24", "best").startswith("youtube_8Zuh44rji24")
        assert suggest_filename("https://x.com/user/status/12345/video/1", "best").startswith("x_user_12345")
        assert suggest_filename("https://www.tiktok.com/@creator/video/777", "best").startswith("tiktok_creator_777")

        # Finished task with existing file gets both Open and In folder buttons
        sample_file = tmp_path / "done.mp4"
        sample_file.write_bytes(b"mp4")
        t_done = app.tasks[903]
        t_done.produced_file = str(sample_file)
        app._render_queue()
        all_btn_texts = []
        for card in app.queue_items_frame.winfo_children():
            for row in card.winfo_children():
                for w in row.winfo_children():
                    if isinstance(w, ttk.Button):
                        all_btn_texts.append(w.cget("text"))
        assert "Open" in all_btn_texts
        assert "In folder" in all_btn_texts

        # Settings height fits cleanly inside 710px window & includes Update Engine
        app.show_settings()
        root.update_idletasks()
        assert app.settings_view.winfo_reqheight() <= 700
        assert hasattr(app, "btn_update_engine")

        # Card shows live-from-start toggle ONLY for eligible live streams (not VOD or MP3)
        app.show_workbench()
        app.url_var.set("https://www.twitch.tv/monstercat")
        app._analyze_seq = 8
        app._on_auto_analyzed(
            8,
            "https://www.twitch.tv/monstercat",
            {"title": "monstercat", "is_live": True, "formats": [{"label": "1080p", "format_id": "1080p"}]},
        )
        root.update_idletasks()
        assert app.card_live_start_chk.winfo_manager() == "pack"
        app.set_output_format("mp3")
        root.update_idletasks()
        assert app.card_live_start_chk.winfo_manager() == ""
        app.set_output_format("mp4")

        # Mainstream source detection (and no sensitive brand leakage)
        from video_downloader.url_utils import _d

        assert app._detect_source_from_url("https://www.twitch.tv/monstercat") == "Twitch Live"
        assert app._detect_source_from_url("https://www.twitch.tv/videos/12345") == "Twitch VOD"
        prot_url = f"https://{_d('cmVjdS5tZQ==')}/vod/1"
        live_url = f"https://{_d('c3RyaXBjaGF0')}.com/demo"
        assert _d("cmVjdQ==") not in app._detect_source_from_url(prot_url).lower()
        assert _d("d2ViY2Ft") not in app._detect_source_from_url(live_url).lower()

        app._quick_toggle_theme()
        app.set_language("en")
        # Ensure queue cards never contain the Windows tofu glyph \u2913
        for card in app.queue_items_frame.winfo_children():
            for row in card.winfo_children():
                for w in row.winfo_children():
                    if isinstance(w, ttk.Label):
                        assert "\u2913" not in str(w.cget("text"))
        app._toggle_demo()
        assert len(app.tasks) == 0

        # No text ever renders in the status gap & download stays locked until analysis finishes
        app.show_workbench()
        app.status_var.set("Saved successfully: ignored.mp4")
        root.update_idletasks()
        assert app.status_label.winfo_ismapped() == 0

        app.url_var.set("https://www.youtube.com/watch?v=pending999")
        root.update_idletasks()
        assert str(app.download_btn.cget("state")) == "disabled"
        tasks_before = len(app.tasks)
        app.start_download()
        assert len(app.tasks) == tasks_before
    finally:
        root.destroy()


def test_readout_gui_release_mode_has_no_demo_button(tmp_path: Path, monkeypatch) -> None:
    cfg = tmp_path / "cfg.json"
    monkeypatch.setattr(gui, "CONFIG_FILE", str(cfg))

    root = tk.Tk()
    root.withdraw()
    try:
        app = gui_readout.ReadoutVideoDownloaderApp(root, start_demo=False)
        root.update_idletasks()
        assert not hasattr(app, "demo_toggle_btn")
        assert len(app.tasks) == 0
    finally:
        root.destroy()


def test_readout_gui_persists_and_clears_history(tmp_path: Path, monkeypatch) -> None:
    cfg = tmp_path / "cfg.json"
    monkeypatch.setattr(gui, "CONFIG_FILE", str(cfg))

    media_file = tmp_path / "saved_clip.mp4"
    media_file.write_bytes(b"mp4data")

    root1 = tk.Tk()
    root1.withdraw()
    try:
        app1 = gui_readout.ReadoutVideoDownloaderApp(root1, start_demo=False)
        t = gui.DownloadTask(
            task_id=1,
            url="https://www.twitch.tv/videos/555",
            source_name="Twitch VOD",
            out_path=str(media_file),
            format_id="best",
            quality_label="1080p",
            headers=None,
            cookies=None,
            concurrent_fragments=4,
            is_live=False,
        )
        t.downloaded_bytes = 2048
        app1.tasks[1] = t
        app1._on_task_complete(1, str(media_file), {})
    finally:
        root1.destroy()

    root2 = tk.Tk()
    root2.withdraw()
    try:
        app2 = gui_readout.ReadoutVideoDownloaderApp(root2, start_demo=False)
        root2.update_idletasks()
        assert len(app2.tasks) == 1
        restored = next(iter(app2.tasks.values()))
        assert restored.is_finished is True
        assert restored.filename == "saved_clip.mp4"
        assert restored.source_name == "Twitch VOD"

        app2.clear_history()
        assert len(app2.tasks) == 0

        # Long Russian filename keeps full width for В папке, Открыть, and ✕; ✕ deletes individually
        long_file = tmp_path / "Очень длинное русское название видео файла чтобы проверить ширину кнопок 987654.mp4"
        long_file.write_bytes(b"mp4")
        t2 = gui.DownloadTask(10, "https://youtube.com/watch?v=x1", "YouTube", str(long_file), None, "best", None, None, 4, False)
        t2.is_finished = True
        t2.produced_file = str(long_file)
        app2.tasks[10] = t2
        app2.set_language("ru")
        app2._render_queue()
        root2.update()
        cards = [w for w in app2.queue_items_frame.winfo_children()]
        r1 = cards[0].winfo_children()[0]
        btns = [w for w in r1.winfo_children() if isinstance(w, ttk.Button)]
        btn_texts = [b.cget("text") for b in btns]
        assert "✕" in btn_texts and "Открыть" in btn_texts and "В папке" in btn_texts
        for b in btns:
            assert b.winfo_width() >= b.winfo_reqwidth()
        app2._remove_task_by_id(10)
        assert 10 not in app2.tasks

        # Theme dropdown hidden in Readout Settings (header toggle used instead)
        app2.show_settings()
        root2.update_idletasks()
        assert app2.set_theme_combo.winfo_manager() == ""
        app2.show_workbench()

        # Deleted file shows red cross icon, File deleted meta, no Open / In folder buttons, only delete X
        missing_file = tmp_path / "removed_clip.mp4"
        t_del = gui.DownloadTask(11, "https://www.twitch.tv/videos/888", "Twitch VOD", str(missing_file), None, "best", None, None, 4, False)
        t_del.is_finished = True
        t_del.produced_file = str(missing_file)
        app2.tasks[11] = t_del
        app2.set_language("en")
        app2._render_queue()
        root2.update_idletasks()
        cards_del = [w for w in app2.queue_items_frame.winfo_children()]
        r1_del = cards_del[0].winfo_children()[0]
        r1_labels = [w for w in r1_del.winfo_children() if isinstance(w, ttk.Label)]
        assert any(lbl.cget("text") == "✕" and lbl.cget("style") == "TaskErrorIcon.TLabel" for lbl in r1_labels)
        del_btn_texts = [w.cget("text") for w in r1_del.winfo_children() if isinstance(w, ttk.Button)]
        assert del_btn_texts == ["✕"]
        assert "File deleted" in app2._format_task_meta(t_del)
        app2._remove_task_by_id(11)

        # Offline live URL switches button to Watch Live and queues waiting task
        app2.url_var.set("https://www.twitch.tv/offlinechannel99")
        app2._analyze_seq = 55
        app2._on_auto_analyze_err(55, "https://www.twitch.tv/offlinechannel99", "Stream is currently offline")
        root2.update_idletasks()
        assert app2._watch_mode_ready is True
        assert str(app2.download_btn.cget("state")) == "normal"
        assert app2.download_btn.cget("text") == app2.tr("watch_live_btn")

        app2.start_download()
        root2.update_idletasks()
        watch_task = next(iter(app2.tasks.values()))
        assert watch_task.is_waiting is True
        assert "WAITING" in app2._format_speed_badge(watch_task)
        app2._cancel_task_by_id(watch_task.task_id)
        assert watch_task.cancel_event.is_set()
    finally:
        root2.destroy()


def test_continuous_live_recording_resumes_and_concats(tmp_path: Path, monkeypatch) -> None:
    cfg = tmp_path / "cfg.json"
    monkeypatch.setattr(gui, "CONFIG_FILE", str(cfg))
    monkeypatch.setattr(gui.random, "uniform", lambda a, b: 0.0)

    root = tk.Tk()
    root.withdraw()
    try:
        app = gui_readout.ReadoutVideoDownloaderApp(root, start_demo=False)
        app.output_dir_var.set(str(tmp_path))

        # Speed up polling wait so test completes rapidly
        orig_wait = gui.threading.Event.wait
        def fast_wait(self, timeout=None):
            return orig_wait(self, timeout=0.05 if (timeout and timeout >= 10.0) else timeout)
        monkeypatch.setattr(gui.threading.Event, "wait", fast_wait)

        dl_calls = []
        concat_calls = []
        target_task_ref = []

        def fake_download(**kwargs):
            idx = len(dl_calls) + 1
            dl_calls.append(kwargs)
            p = Path(kwargs["output_path"])
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(b"SEGMENT_" + str(idx).encode())
            if idx == 2 and target_task_ref:
                target_task_ref[0].cancel_event.set()
            return str(p)

        def fake_get_info(url, **kwargs):
            return {"title": "demo_live", "is_live": True, "formats": [{"format_id": "best", "label": "1080p"}]}

        def fake_concat(parts, output_path):
            concat_calls.append((list(parts), output_path))
            Path(output_path).write_bytes(b"MERGED_MP4")
            return output_path

        monkeypatch.setattr(app.downloader, "download", fake_download)
        monkeypatch.setattr(app.downloader, "get_info", fake_get_info)
        monkeypatch.setattr(app.downloader, "concat_media_parts", fake_concat)

        app.url_var.set("https://www.twitch.tv/contstream")
        app._analyze_seq = 9
        app._on_auto_analyzed(9, "https://www.twitch.tv/contstream", {"title": "contstream", "is_live": True, "formats": [{"label": "1080p", "format_id": "best"}]})
        app.start_download()
        t = next(iter(app.tasks.values()))
        target_task_ref.append(t)
        t.thread.join(timeout=5)
        root.update()

        assert len(dl_calls) == 2
        assert len(concat_calls) == 1
        assert len(concat_calls[0][0]) == 2
        assert Path(t.out_path).is_file()

        # Header Update button appears when GitHub release is newer and hides when current
        app._on_app_update_checked({"has_update": True, "latest_version": "0.2.0", "download_url": "https://example.invalid/RecYummy.exe"})
        root.update_idletasks()
        assert app.btn_header_update.winfo_manager() == "pack"
        app._on_app_update_checked({"has_update": False, "latest_version": "0.1.1"})
        root.update_idletasks()
        assert app.btn_header_update.winfo_manager() == ""

        # Error message stripping does not split on the colon in https://
        app.url_var.set("https://example.com/room/")
        app._analyze_seq = 12
        app._on_auto_analyze_err(
            12,
            "https://example.com/room/",
            "Failed to fetch formats for https://example.com/room/: HTTP 403 (Forbidden)",
        )
        meta_err = app.card_meta_label.cget("text")
        assert "✕ HTTP 403 (Forbidden)" in meta_err
        assert "//example.com" not in meta_err
    finally:
        root.destroy()

    root3 = tk.Tk()
    root3.withdraw()
    try:
        app3 = gui_readout.ReadoutVideoDownloaderApp(root3, start_demo=False)
        assert len(app3.tasks) == 0
    finally:
        root3.destroy()
