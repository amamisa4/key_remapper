"""フックの外で処理を実行するためのキュー。

低レベルフックの呼び出し中は COM を呼べず、時間のかかる処理は入力を遅らせる。
そのためフックは post() だけを行い、処理は UI スレッドのメッセージループで実行する。
"""

import winsound
from collections import deque
from collections.abc import Callable

from remapper import logger
from remapper.winapi import WM_APP, create_window, register_window_class, user32

_CLASS_NAME = "KeyRemapperDispatch"
_HWND_MESSAGE = -3
WM_RUN_TASKS = WM_APP + 1


def beep() -> None:
    winsound.MessageBeep(winsound.MB_ICONASTERISK)


class Dispatcher:
    def __init__(self):
        self._tasks: deque[Callable[[], None]] = deque()
        self._hwnd = None

    def start(self) -> None:
        """タスクを実行するスレッドで呼ぶ。"""
        register_window_class(_CLASS_NAME, self._wnd_proc)
        self._hwnd = create_window(_CLASS_NAME, parent=_HWND_MESSAGE)

    def stop(self) -> None:
        if self._hwnd:
            user32.DestroyWindow(self._hwnd)
            self._hwnd = None

    def post(self, task: Callable[[], None]) -> None:
        self._tasks.append(task)
        user32.PostMessageW(self._hwnd, WM_RUN_TASKS, 0, 0)

    def run_pending(self) -> None:
        while self._tasks:
            task = self._tasks.popleft()
            try:
                task()
            except Exception:
                logger.exception(f"処理に失敗しました: {task!r}")
                beep()

    def _wnd_proc(self, hwnd, msg, wparam, lparam):
        if msg == WM_RUN_TASKS:
            self.run_pending()
            return 0
        return user32.DefWindowProcW(hwnd, msg, wparam, lparam)
