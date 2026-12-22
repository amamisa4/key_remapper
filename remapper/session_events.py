"""スリープ復帰とロック解除を通知する非表示ウィンドウ。"""

import ctypes
import ctypes.wintypes as wt
from collections.abc import Callable

from remapper.winapi import create_window, register_window_class, user32

_CLASS_NAME = "KeyRemapperNotify"
WM_POWERBROADCAST = 0x0218
PBT_APMRESUMESUSPEND, PBT_APMRESUMEAUTOMATIC = 0x0007, 0x0012
WM_WTSSESSION_CHANGE = 0x02B1
WTS_SESSION_UNLOCK = 0x0008


def is_resume_event(msg: int, wparam: int) -> bool:
    if msg == WM_POWERBROADCAST:
        return wparam in (PBT_APMRESUMEAUTOMATIC, PBT_APMRESUMESUSPEND)
    return msg == WM_WTSSESSION_CHANGE and wparam == WTS_SESSION_UNLOCK


def watch(on_resume: Callable[[], None]):
    """呼び出したスレッドのメッセージループで on_resume を実行する。"""

    def wnd_proc(hwnd, msg, wparam, lparam):
        if is_resume_event(msg, wparam):
            on_resume()
        return user32.DefWindowProcW(hwnd, msg, wparam, lparam)

    register_window_class(_CLASS_NAME, wnd_proc)
    hwnd = create_window(_CLASS_NAME)
    ctypes.windll.wtsapi32.WTSRegisterSessionNotification(wt.HWND(hwnd), 0)
    return hwnd
