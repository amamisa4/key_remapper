"""電卓と通知ウィンドウで共有する描画部品。"""

import ctypes
import ctypes.wintypes as wt
from contextlib import contextmanager

from remapper.winapi import PAINTSTRUCT, gdi32, user32

DT_LEFT, DT_CENTER, DT_RIGHT, DT_VCENTER, DT_SINGLELINE = 0x0, 0x1, 0x2, 0x4, 0x20
NULL_PEN = 8
PS_SOLID = 0
TRANSPARENT = 1
DWMWA_WINDOW_CORNER_PREFERENCE = 33
DWMWCP_ROUND = 2


def rgb(color: tuple[int, int, int]) -> int:
    red, green, blue = color
    return red | (green << 8) | (blue << 16)


def create_font(size: int, weight: int):
    return gdi32.CreateFontW(-size, 0, 0, 0, weight, 0, 0, 0, 1, 0, 0, 0, 0, "Yu Gothic UI")


@contextmanager
def selected(hdc, gdi_object):
    """GDI オブジェクトを一時的に選択し、抜けるときに元へ戻す。"""
    previous = gdi32.SelectObject(hdc, gdi_object)
    try:
        yield
    finally:
        gdi32.SelectObject(hdc, previous)


@contextmanager
def painting(hwnd):
    """WM_PAINT の開始と終了。(hdc, クライアント矩形) を渡す。"""
    paint = PAINTSTRUCT()
    hdc = user32.BeginPaint(hwnd, ctypes.byref(paint))
    try:
        rect = wt.RECT()
        user32.GetClientRect(hwnd, ctypes.byref(rect))
        yield hdc, rect
    finally:
        user32.EndPaint(hwnd, ctypes.byref(paint))


def fill_round_rect(hdc, rect, brush, pen, radius: int) -> None:
    with selected(hdc, brush), selected(hdc, pen):
        gdi32.RoundRect(hdc, 0, 0, rect.right, rect.bottom, radius, radius)


def draw_text(hdc, text: str, rect, font, color, align: int) -> None:
    gdi32.SetBkMode(hdc, TRANSPARENT)
    gdi32.SetTextColor(hdc, rgb(color))
    with selected(hdc, font):
        user32.DrawTextW(hdc, text, -1, ctypes.byref(rect), align | DT_VCENTER | DT_SINGLELINE)


def round_window_corners(hwnd) -> None:
    """Windows 11 の角丸を指定する（非対応の環境では何も起きない）。"""
    preference = ctypes.c_int(DWMWCP_ROUND)
    ctypes.windll.dwmapi.DwmSetWindowAttribute(
        wt.HWND(hwnd), DWMWA_WINDOW_CORNER_PREFERENCE,
        ctypes.byref(preference), ctypes.sizeof(preference),
    )
