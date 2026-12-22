"""電卓の描画とキャレット位置。"""

import ctypes
import ctypes.wintypes as wt

from remapper import gdi
from remapper.winapi import gdi32, user32

WIDTH, HEIGHT = 560, 88
_RADIUS, _PADDING = 20, 24
CARET_WIDTH, CARET_HEIGHT = 2, 32
_STATUS_WIDTH = 80
# タスクトレイのアイコン（assets/icon.svg）と揃えた配色
_BACKGROUND, _ACCENT, _TEXT = (0x1C, 0x1C, 0x1E), (0x5A, 0xC8, 0xFA), (0xF2, 0xF2, 0xF2)


class View:
    def __init__(self):
        self._brush = gdi32.CreateSolidBrush(gdi.rgb(_BACKGROUND))
        self._pen = gdi32.CreatePen(gdi.PS_SOLID, 2, gdi.rgb(_ACCENT))
        self._font = gdi.create_font(28, 500)
        self._status_font = gdi.create_font(16, 600)

    def paint(self, hwnd, text: str, status: str) -> None:
        with gdi.painting(hwnd) as (hdc, rect):
            gdi.fill_round_rect(hdc, rect, self._brush, self._pen, _RADIUS)
            right = rect.right - _PADDING
            text_rect = wt.RECT(_PADDING, 0, right - (_STATUS_WIDTH if status else 0), rect.bottom)
            gdi.draw_text(hdc, text, text_rect, self._font, _TEXT, gdi.DT_LEFT)
            if status:
                status_rect = wt.RECT(right - _STATUS_WIDTH, 0, right, rect.bottom)
                gdi.draw_text(hdc, status, status_rect, self._status_font, _ACCENT, gdi.DT_RIGHT)

    def place_caret(self, hwnd, text_before_caret: str) -> None:
        hdc = user32.GetDC(hwnd)
        size = wt.SIZE()
        with gdi.selected(hdc, self._font):
            gdi32.GetTextExtentPoint32W(hdc, text_before_caret, len(text_before_caret),
                                        ctypes.byref(size))
        user32.ReleaseDC(hwnd, hdc)
        user32.SetCaretPos(_PADDING + size.cx, (HEIGHT - CARET_HEIGHT) // 2)
