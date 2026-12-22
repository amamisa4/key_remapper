"""クリップボードの Unicode テキストを読み書きする。"""

import ctypes
from contextlib import contextmanager

from remapper import logger
from remapper.winapi import kernel32, user32

CF_UNICODETEXT = 13
GMEM_MOVEABLE = 0x0002


@contextmanager
def _opened(hwnd):
    opened = bool(user32.OpenClipboard(hwnd))
    if not opened:
        logger.warning("電卓: クリップボードを開けませんでした")
    try:
        yield opened
    finally:
        if opened:
            user32.CloseClipboard()


@contextmanager
def _locked(handle):
    pointer = kernel32.GlobalLock(handle) if handle else None
    try:
        yield pointer
    finally:
        if pointer:
            kernel32.GlobalUnlock(handle)


def read_text(hwnd) -> str | None:
    with _opened(hwnd) as opened:
        if not opened:
            return None
        with _locked(user32.GetClipboardData(CF_UNICODETEXT)) as pointer:
            return ctypes.wstring_at(pointer) if pointer else None


def _allocate(text: str):
    data = text.encode("utf-16-le") + b"\x00\x00"
    handle = kernel32.GlobalAlloc(GMEM_MOVEABLE, len(data))
    with _locked(handle) as pointer:
        if pointer:
            ctypes.memmove(pointer, data, len(data))
            return handle
    if handle:
        kernel32.GlobalFree(handle)
    return None


def write_text(hwnd, text: str) -> bool:
    handle = _allocate(text)
    if not handle:
        logger.warning("電卓: コピー用のメモリを確保できませんでした")
        return False
    with _opened(hwnd) as opened:
        # 成功するとメモリの所有権は Windows に移る
        if opened and user32.EmptyClipboard() and user32.SetClipboardData(CF_UNICODETEXT, handle):
            return True
    kernel32.GlobalFree(handle)
    logger.warning("電卓: クリップボードへ書き込めませんでした")
    return False
