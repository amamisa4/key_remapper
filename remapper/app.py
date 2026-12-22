"""起動処理と部品の組み立て。"""

import ctypes
from collections.abc import Callable

from remapper import (
    hooks,
    logger,
    session_events,
    single_instance,
    test_mode,
    tray,
    winapi,
)
from remapper.calc.overlay import CalcOverlay
from remapper.dispatcher import Dispatcher
from remapper.keyboard import KeyboardRemapper
from remapper.keymap import build_rules
from remapper.mouse import MouseRemapper

APP_ID = "amamisa4.KeyRemapper"
EXIT_NOT_ADMIN = 1
EXIT_ALREADY_RUNNING = 2


def _prepare_process() -> None:
    # 他の pythonw.exe の常駐アプリと同一視されないようにする
    winapi.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)
    # DPI 対応を指定しないと、拡大表示でトレイのメニューが崩れる
    ctypes.windll.shcore.SetProcessDpiAwareness(2)


class Application:
    def __init__(self):
        self.dispatcher = Dispatcher()
        self.overlay = CalcOverlay()
        self.pause = hooks.Pause()
        self.rules = build_rules(self.dispatcher.post, self.overlay.toggle)
        self.keyboard = KeyboardRemapper(self.rules, self._close_overlay_on_escape)
        self.mouse = MouseRemapper(self.dispatcher.post)
        self._main_thread = None

    def _close_overlay_on_escape(self) -> None:
        # フォーカスがある場合は電卓自身が Esc を受け取るので何もしない
        if self.overlay.close_from_outside():
            self.dispatcher.post(self.overlay.hide)

    def reset_input_state(self) -> None:
        self.keyboard.reset()
        self.mouse.reset()

    def toggle_pause(self) -> None:
        if self.pause.active:
            self.reset_input_state()
        self.pause.active = not self.pause.active
        logger.info(f"一時停止: {self.pause.active}")

    def exit(self) -> None:
        """トレイのスレッドから呼ばれるので、メインスレッドへ終了を送る。"""
        winapi.user32.PostThreadMessageW(self._main_thread, winapi.WM_QUIT, 0, 0)

    def run(self, announce: Callable[[str], None] = print) -> None:
        self._main_thread = winapi.kernel32.GetCurrentThreadId()
        self.dispatcher.start()
        hook_thread = hooks.HookThread([
            (winapi.WH_KEYBOARD_LL, hooks.keyboard_proc(self.keyboard, self.pause)),
            (winapi.WH_MOUSE_LL, hooks.mouse_proc(self.mouse, self.pause)),
        ])
        hook_thread.start()
        icon = None
        try:
            session_events.watch(self.reset_input_state)
            icon = tray.start(lambda: self.pause.active, self.toggle_pause, self.exit)
            self._announce_ready(announce)
            hooks.run_message_loop()
        except KeyboardInterrupt:
            pass
        finally:
            if icon:
                icon.stop()
            hook_thread.stop()
            self.dispatcher.stop()
            announce("終了しました。")

    def _announce_ready(self, announce: Callable[[str], None]) -> None:
        announce("起動しました。")
        for rule in self.rules:
            announce(f"  {rule.label}")
        announce("  Copilot -> Alt / 中クリック+左右クリック (仮想デスクトップ切り替え)")


def _report(message: str) -> None:
    """pythonw.exe では print が見えないので、ログにも残す。"""
    print(message)
    logger.warning(message)


def _refuse(message: str, code: int) -> int:
    # 追記モードのままにして、動作中のインスタンスのログを消さない
    logger.configure(detail=False)
    _report(message)
    return code


def main() -> int:
    _prepare_process()
    # テストモードは UAC なしで繰り返せるよう、管理者権限を要求しない
    if not test_mode.is_test_mode() and not winapi.shell32.IsUserAnAdmin():
        return _refuse("[ERROR] 管理者権限で実行してください。", EXIT_NOT_ADMIN)
    mutex = single_instance.acquire()
    if mutex is None:
        return _refuse("[ERROR] key_remapper はすでに起動しています。", EXIT_ALREADY_RUNNING)
    try:
        logger.configure(detail=logger.ENABLE_DETAIL_LOG or test_mode.is_test_mode())
        Application().run()
    except Exception:
        logger.exception("異常終了しました")
        raise
    finally:
        winapi.kernel32.CloseHandle(mutex)
    return 0
