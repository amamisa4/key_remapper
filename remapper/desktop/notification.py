"""対象ウィンドウの中央に短いメッセージを一時表示する。"""

import ctypes
import ctypes.wintypes as wt

from remapper import gdi, winapi
from remapper.winapi import create_window, gdi32, register_window_class, user32

_CLASS_NAME = "KeyRemapperPinNotify"
_WIDTH, _HEIGHT, _RADIUS = 240, 64, 16
_TIMER_ID, _DURATION_MS = 1, 900
_BACKGROUND, _TEXT = (0x1C, 0x1C, 0x1E), (0xF2, 0xF2, 0xF2)
SW_SHOWNOACTIVATE = 4


class _Toast:
    hwnd = None
    text = ""
    brush = None
    font = None


_toast = _Toast()


def _ensure_resources() -> None:
    if _toast.brush:
        return
    _toast.brush = gdi32.CreateSolidBrush(gdi.rgb(_BACKGROUND))
    _toast.font = gdi.create_font(20, 500)
    register_window_class(_CLASS_NAME, _wnd_proc, style=winapi.CS_DROPSHADOW)


def _center_of(hwnd) -> tuple[int, int]:
    rect = wt.RECT()
    user32.GetWindowRect(wt.HWND(hwnd), ctypes.byref(rect))
    return (rect.left + rect.right) // 2, (rect.top + rect.bottom) // 2


def _close() -> None:
    if _toast.hwnd:
        user32.DestroyWindow(_toast.hwnd)
        _toast.hwnd = None


def show(target_hwnd: int, text: str) -> None:
    _ensure_resources()
    _close()
    _toast.text = text
    center_x, center_y = _center_of(target_hwnd)
    _toast.hwnd = create_window(
        _CLASS_NAME, winapi.WS_EX_TOPMOST | winapi.WS_EX_TOOLWINDOW, winapi.WS_POPUP,
        center_x - _WIDTH // 2, center_y - _HEIGHT // 2, _WIDTH, _HEIGHT,
    )
    gdi.round_window_corners(_toast.hwnd)
    user32.ShowWindow(_toast.hwnd, SW_SHOWNOACTIVATE)
    user32.SetTimer(_toast.hwnd, _TIMER_ID, _DURATION_MS, None)


def _paint(hwnd) -> None:
    with gdi.painting(hwnd) as (hdc, rect):
        gdi.fill_round_rect(hdc, rect, _toast.brush, gdi32.GetStockObject(gdi.NULL_PEN), _RADIUS)
        gdi.draw_text(hdc, _toast.text, rect, _toast.font, _TEXT, gdi.DT_CENTER)


def _wnd_proc(hwnd, msg, wparam, lparam):
    if msg == winapi.WM_ERASEBKGND:
        return 1
    if msg == winapi.WM_PAINT:
        _paint(hwnd)
        return 0
    if msg == winapi.WM_TIMER:
        _close()
        return 0
    return user32.DefWindowProcW(hwnd, msg, wparam, lparam)
