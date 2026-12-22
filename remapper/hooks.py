"""低レベルフックの設置と、フックのイベントを各リマッパーへ渡す処理。"""

import ctypes
import ctypes.wintypes as wt
import threading

from remapper import logger, test_mode, winapi
from remapper.winapi import HOOKPROC, KBDLLHOOKSTRUCT, MSLLHOOKSTRUCT, user32

LLKHF_INJECTED = 0x10
LLMHF_INJECTED = 0x01


class Pause:
    """タスクトレイからの一時停止状態。"""

    def __init__(self):
        self.active = False


def _guarded(handle, pause: Pause):
    """handle が True なら入力を止めるフック関数を作る。例外時は入力を通す。"""

    def proc(n_code, w_param, l_param):
        try:
            if n_code >= 0 and not pause.active and handle(w_param, l_param):
                return 1
        except Exception:
            logger.exception("フック処理に失敗しました")
        return user32.CallNextHookEx(None, n_code, w_param, l_param)

    return HOOKPROC(proc)


def keyboard_proc(remapper, pause: Pause):
    def handle(message: int, address: int) -> bool:
        event = KBDLLHOOKSTRUCT.from_address(address)
        injected = bool(event.flags & LLKHF_INJECTED)
        is_down = message in (winapi.WM_KEYDOWN, winapi.WM_SYSKEYDOWN)
        logger.debug(f"KEY vk=0x{event.vkCode:02X} {'down' if is_down else 'up'} "
                     f"injected={injected} held={sorted(remapper.held)}")
        # 自分が送ったキーは再処理しない（テストモードの目印付きキーは除く）
        if injected and not test_mode.is_test_input(event.dwExtraInfo):
            return False
        return remapper.handle(event.vkCode, is_down)

    return _guarded(handle, pause)


def mouse_proc(remapper, pause: Pause):
    def handle(message: int, address: int) -> bool:
        event = MSLLHOOKSTRUCT.from_address(address)
        return not event.flags & LLMHF_INJECTED and remapper.handle(message)

    return _guarded(handle, pause)


class HookThread:
    """フック専用のスレッド。UI 側の処理が長引いても入力は止まらない。"""

    def __init__(self, hooks: list[tuple[int, object]]):
        self._hooks = hooks  # (フック種別, HOOKPROC)
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread_id = None
        self._ready = threading.Event()
        self._error = None

    def start(self) -> None:
        self._thread.start()
        self._ready.wait(5)
        if self._error:
            raise OSError(self._error)

    def stop(self) -> None:
        user32.PostThreadMessageW(self._thread_id, winapi.WM_QUIT, 0, 0)
        self._thread.join(5)

    def _run(self) -> None:
        self._thread_id = winapi.kernel32.GetCurrentThreadId()
        handles = []
        try:
            for hook_id, proc in self._hooks:
                handle = user32.SetWindowsHookExW(hook_id, proc, None, 0)
                if not handle:
                    self._error = f"SetWindowsHookExW failed: id={hook_id} error={ctypes.get_last_error()}"
                    return
                handles.append(handle)
            self._ready.set()
            run_message_loop()
        finally:
            for handle in handles:
                user32.UnhookWindowsHookEx(handle)
            self._ready.set()


def run_message_loop() -> None:
    message = wt.MSG()
    while user32.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
        user32.TranslateMessage(ctypes.byref(message))
        user32.DispatchMessageW(ctypes.byref(message))
