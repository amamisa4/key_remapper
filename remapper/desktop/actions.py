"""仮想デスクトップの切り替え、ウィンドウの移動とピン留め。

COM を使うので、フックの中から直接呼ばず Dispatcher 経由で実行する。
"""

import _ctypes
from functools import partial

import pyvda.pyvda as pyvda_module
import win32gui
from pyvda import AppView, VirtualDesktop, get_virtual_desktops
from pyvda.utils import Managers

from remapper import logger
from remapper.desktop import notification, switcher
from remapper.dispatcher import beep


def _with_reconnect(call):
    """Explorer の再起動で COM 接続が切れていたら、作り直して1回だけやり直す。"""
    try:
        return call()
    except _ctypes.COMError:
        logger.warning("仮想デスクトップ: COM 呼び出しに失敗したため再接続します")
        Managers.__init__(pyvda_module.managers)
        return call()


def _neighbor(step: int):
    """step 個隣のデスクトップ（端は反対側へ回る）。1つしか無ければ None。"""
    desktops = _with_reconnect(get_virtual_desktops)
    if len(desktops) < 2:
        return None
    number = _with_reconnect(VirtualDesktop.current).number  # 1 始まり
    return desktops[(number - 1 + step) % len(desktops)]


def _foreground_view():
    hwnd = win32gui.GetForegroundWindow()
    return _with_reconnect(partial(AppView, hwnd=hwnd)) if hwnd else None


def switch_desktop(step: int) -> None:
    target = _neighbor(step)
    if target is None:
        beep()
        return
    switcher.switch_to(target)


def move_window(step: int) -> None:
    """アクティブウィンドウを隣へ移し、表示も切り替える。"""
    target = _neighbor(step)
    view = _foreground_view()
    if target is None or view is None:
        beep()
        return
    view.move(target)
    switcher.switch_to(target)


def toggle_pin() -> None:
    view = _foreground_view()
    if view is None:
        beep()
        return
    if view.is_pinned():
        view.unpin()
        notification.show(view.hwnd, "ピン留めを解除しました")
    else:
        view.pin()
        notification.show(view.hwnd, "ピン留めしました")
