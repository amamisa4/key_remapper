"""スライドアニメーションを出さずにデスクトップを切り替える。

SylphyHorn の Switch() に相当する。切り替え前にシェルへ WM_ACTIVATE を送り、
切り替え後に移動先の代表ウィンドウを前面に出す。
"""

import sys
from contextlib import contextmanager

import win32con
import win32gui
import win32process
from pyvda import AppView

from remapper import logger

# キーは Windows 11 かどうか。値は (シェル, タスクビュー) のウィンドウクラス名
_CLASS_NAMES = {
    True: ("ApplicationManager_ImmersiveShellWindow", "XamlExplorerHostIslandWindow"),
    False: ("ApplicationManager_DesktopShellWindow", "Windows.UI.Core.CoreWindow"),
}
_SHELL_CLASS, _TASK_VIEW_CLASS = _CLASS_NAMES[sys.getwindowsversion().build >= 22000]
_TASKBAR_CLASS = "Shell_TrayWnd"


def switch_to(desktop) -> None:
    try:
        _switch_without_animation(desktop)
    except Exception:
        logger.warning("仮想デスクトップ: アニメーション抑止に失敗、通常の切り替えにします", exc_info=True)
        desktop.go()


def _switch_without_animation(desktop) -> None:
    current = win32gui.GetForegroundWindow()
    target = _first_window(desktop)
    if _is_trick_unneeded(current, target):
        desktop.go()
        return
    shell = win32gui.FindWindow(_SHELL_CLASS, None)
    if shell:
        with _attached_input(shell, current):
            _send_activate(shell, win32con.WA_ACTIVE)
    desktop.go()
    if target:
        _focus(target)


def _first_window(desktop) -> int:
    views = desktop.apps_by_z_order(include_pinned=False)
    return views[0].hwnd if views else 0


def _is_trick_unneeded(current: int, target: int) -> bool:
    if not current or current == target:
        return True
    if current == win32gui.FindWindow(_TASKBAR_CLASS, None):
        return True
    if win32gui.GetClassName(current) == _TASK_VIEW_CLASS:
        return True
    return _is_pinned(current)


def _is_pinned(hwnd: int) -> bool:
    try:
        return AppView(hwnd=hwnd).is_pinned()
    except Exception:  # デスクトップなど AppView を持たないウィンドウ
        return False


def _thread_of(hwnd: int) -> int:
    return win32process.GetWindowThreadProcessId(hwnd)[0]


@contextmanager
def _attached_input(first: int, second: int):
    """2つのウィンドウの入力キューを一時的に結合する。"""
    first_thread, second_thread = _thread_of(first), _thread_of(second)
    if first_thread == second_thread:
        yield
        return
    win32process.AttachThreadInput(first_thread, second_thread, True)
    try:
        yield
    finally:
        win32process.AttachThreadInput(first_thread, second_thread, False)


def _send_activate(hwnd: int, state: int) -> None:
    win32gui.SendMessage(hwnd, win32con.WM_ACTIVATE, state, hwnd)


def _focus(target: int) -> None:
    foreground = win32gui.GetForegroundWindow()
    if not foreground or foreground == target:
        return
    if _thread_of(target) == _thread_of(foreground):
        win32gui.SetForegroundWindow(target)
        win32gui.BringWindowToTop(target)
        return
    with _attached_input(target, foreground):
        _send_activate(foreground, win32con.WA_INACTIVE)
        _send_activate(target, win32con.WA_ACTIVE)
        win32gui.SendMessage(target, win32con.WM_SETFOCUS, target, 0)
        win32gui.BringWindowToTop(target)
