#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
no_console.py — Chạy ffmpeg/ffprobe NGẦM trên Windows.

Mặc định mỗi lần gọi subprocess (ffmpeg, ffprobe...) từ app GUI trên Windows
sẽ bật 1 cửa sổ CMD đen nháy lên màn hình. Gọi install() 1 lần để mọi
subprocess.Popen / run / check_output trong tiến trình tự thêm cờ
CREATE_NO_WINDOW (không hiện cửa sổ console).

Chỉ thêm cờ CREATE_NO_WINDOW (không ẩn cửa sổ GUI) nên ffplay xem trước vẫn
hiện bình thường. Gọi nhiều lần cũng an toàn. Hệ điều hành khác: không làm gì.
"""
import subprocess
import sys
import threading
from pathlib import Path

CREATE_NO_WINDOW = 0x08000000

# --- Tạm dừng: theo dõi mọi tiến trình ffmpeg/ffprobe để dừng ngay khi cần ---
PAUSE_EVENT = threading.Event()
_LIVE = set()
_LIVE_LOCK = threading.Lock()


class PausedError(RuntimeError):
    """Phiên bị người dùng tạm dừng (không phải lỗi) — có thể chạy tiếp sau."""


def is_paused() -> bool:
    return PAUSE_EVENT.is_set()


def raise_if_paused():
    if PAUSE_EVENT.is_set():
        raise PausedError("Đã tạm dừng.")


def clear_pause():
    PAUSE_EVENT.clear()


def request_pause() -> int:
    """Đặt cờ tạm dừng và kill mọi tiến trình ffmpeg/ffprobe đang chạy."""
    PAUSE_EVENT.set()
    with _LIVE_LOCK:
        procs = list(_LIVE)
    n = 0
    for p in procs:
        try:
            if p.poll() is None:
                p.kill()
                n += 1
        except Exception:
            pass
    return n


def install():
    if getattr(subprocess.Popen, "_video_tool_no_console", False):
        return
    base = subprocess.Popen
    is_win = sys.platform.startswith("win")

    class NoConsolePopen(base):
        _video_tool_no_console = True

        def __init__(self, *args, **kwargs):
            if is_win:
                kwargs["creationflags"] = kwargs.get("creationflags", 0) | CREATE_NO_WINDOW
            super().__init__(*args, **kwargs)
            try:
                cmd = args[0] if args else kwargs.get("args")
                first = cmd[0] if isinstance(cmd, (list, tuple)) else str(cmd).split()[0]
                if Path(str(first)).name.lower().startswith(("ffmpeg", "ffprobe")):
                    with _LIVE_LOCK:
                        _LIVE.add(self)
            except Exception:
                pass

        def wait(self, *a, **k):
            try:
                return super().wait(*a, **k)
            finally:
                if self.poll() is not None:
                    with _LIVE_LOCK:
                        _LIVE.discard(self)

    subprocess.Popen = NoConsolePopen


install()