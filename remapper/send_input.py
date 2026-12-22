"""SendInput によるキー送信と、キー状態の取得。"""

import ctypes
import ctypes.wintypes as wt
from collections.abc import Iterable

from remapper import logger
from remapper.keys import EXTENDED_KEYS
from remapper.winapi import user32

INPUT_KEYBOARD = 1
KEYEVENTF_EXTENDEDKEY = 0x0001
KEYEVENTF_KEYUP = 0x0002

Event = tuple[int, bool]  # (仮想キーコード, 解放かどうか)


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wt.WORD), ("wScan", wt.WORD), ("dwFlags", wt.DWORD),
                ("time", wt.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wt.LONG), ("dy", wt.LONG), ("mouseData", wt.DWORD),
                ("dwFlags", wt.DWORD), ("time", wt.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class _InputUnion(ctypes.Union):
    # MOUSEINPUT を含めることで INPUT が正しい大きさになる
    _fields_ = [("ki", KEYBDINPUT), ("mi", MOUSEINPUT)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", wt.DWORD), ("u", _InputUnion)]


def _to_input(vk: int, key_up: bool, extra_info: int) -> INPUT:
    flags = KEYEVENTF_KEYUP if key_up else 0
    if vk in EXTENDED_KEYS:
        flags |= KEYEVENTF_EXTENDEDKEY
    item = INPUT(type=INPUT_KEYBOARD)
    item.u.ki = KEYBDINPUT(wVk=vk, wScan=user32.MapVirtualKeyW(vk, 0),
                           dwFlags=flags, dwExtraInfo=extra_info)
    return item


def send(events: Iterable[Event], extra_info: int = 0) -> None:
    inputs = [_to_input(vk, key_up, extra_info) for vk, key_up in events]
    array = (INPUT * len(inputs))(*inputs)
    if user32.SendInput(len(inputs), array, ctypes.sizeof(INPUT)) != len(inputs):
        logger.warning(f"SendInput が失敗しました error={ctypes.get_last_error()}")


def chord_events(*keys: int) -> list[Event]:
    """順に押して逆順に離すイベント列。"""
    return [(vk, False) for vk in keys] + [(vk, True) for vk in reversed(keys)]


def tap(*keys: int) -> None:
    send(chord_events(*keys))


def tap_without(released: Iterable[int], *keys: int) -> None:
    """押されている修飾キーを一時的に離してから keys を送り、押し直す。"""
    released = sorted(released)
    send([(vk, True) for vk in released] + chord_events(*keys) + [(vk, False) for vk in released])


def is_down(vk: int) -> bool:
    """OS が認識している押下状態。注入したキーも反映される。"""
    return bool(user32.GetAsyncKeyState(vk) & 0x8000)
