"""電卓ウィンドウの表示と入力。

EDIT コントロールはテーマ描画が背景色を上書きするため、文字とキャレットは自前で扱う。
"""

from remapper import gdi, keys, winapi
from remapper.calc import clipboard
from remapper.calc.document import Document
from remapper.calc.view import CARET_HEIGHT, CARET_WIDTH, HEIGHT, WIDTH, View
from remapper.winapi import create_window, kernel32, register_window_class, user32

_CLASS_NAME = "KeyRemapperCalcOverlay"
_TIMER_ID, _STATUS_MS = 1, 1500
SW_HIDE, SW_SHOW = 0, 5
SWP_NOSIZE, SWP_NOZORDER = 0x0001, 0x0004
WA_INACTIVE = 0


class CalcOverlay:
    def __init__(self):
        self.document = Document()
        self.status = ""
        self.hwnd = None
        self._view = None
        self._taking_focus = False

    def _ensure_window(self) -> None:
        if self.hwnd:
            return
        self._view = View()
        register_window_class(_CLASS_NAME, self._wnd_proc, style=winapi.CS_DROPSHADOW)
        self.hwnd = create_window(_CLASS_NAME, winapi.WS_EX_TOPMOST | winapi.WS_EX_TOOLWINDOW,
                                  winapi.WS_POPUP, width=WIDTH, height=HEIGHT)
        gdi.round_window_corners(self.hwnd)

    def is_visible(self) -> bool:
        return bool(self.hwnd) and bool(user32.IsWindowVisible(self.hwnd))

    def toggle(self) -> None:
        if self.is_visible():
            self.hide()
        else:
            self.show()

    def show(self) -> None:
        self._ensure_window()
        self._move_to_active_monitor()
        self.document.clear()
        self._set_status("")
        # 前面を取る途中で一瞬非アクティブになるので、その間は閉じない
        self._taking_focus = True
        try:
            self._take_focus()
        finally:
            self._taking_focus = False

    def hide(self) -> None:
        if self.hwnd:
            self._set_status("")
            user32.ShowWindow(self.hwnd, SW_HIDE)

    def close_from_outside(self) -> bool:
        """他のアプリにフォーカスがある状態で閉じる必要があるか。"""
        return self.is_visible() and user32.GetForegroundWindow() != self.hwnd

    def _move_to_active_monitor(self) -> None:
        left, top, width, height = winapi.monitor_work_area(user32.GetForegroundWindow())
        user32.SetWindowPos(self.hwnd, None, left + (width - WIDTH) // 2,
                            top + (height - HEIGHT) // 2, 0, 0, SWP_NOSIZE | SWP_NOZORDER)

    def _take_focus(self) -> None:
        """フォアグラウンドロックを避けるため、前面のスレッドに一時的に結合する。"""
        foreground = user32.GetForegroundWindow()
        current = kernel32.GetCurrentThreadId()
        other = user32.GetWindowThreadProcessId(foreground, None) if foreground else 0
        attach = bool(other) and other != current
        if attach:
            user32.AttachThreadInput(other, current, True)
        user32.ShowWindow(self.hwnd, SW_SHOW)
        user32.BringWindowToTop(self.hwnd)
        user32.SetForegroundWindow(self.hwnd)
        user32.SetFocus(self.hwnd)
        if attach:
            user32.AttachThreadInput(other, current, False)

    def _redraw(self) -> None:
        user32.InvalidateRect(self.hwnd, None, False)

    def _set_status(self, status: str) -> None:
        self.status = status
        if status:
            user32.SetTimer(self.hwnd, _TIMER_ID, _STATUS_MS, None)
        else:
            user32.KillTimer(self.hwnd, _TIMER_ID)
        self._redraw()

    def copy_result(self) -> None:
        result = self.document.result
        if result is not None and clipboard.write_text(self.hwnd, result):
            self._set_status("Copied")

    def paste(self) -> None:
        text = clipboard.read_text(self.hwnd)
        if text is not None:
            self.document.paste(text)
            self._set_status("")

    def on_key(self, vk: int) -> None:
        document = self.document
        # 処理中のメッセージの時点の状態を使う（自動貼り付けは Ctrl をすぐ離す）
        if user32.GetKeyState(keys.VK_CONTROL) & 0x8000:
            shortcut = {keys.VK_C: self.copy_result, keys.VK_V: self.paste}.get(vk)
            if shortcut:
                shortcut()
                return
        actions = {
            keys.VK_RETURN: document.evaluate,
            keys.VK_ESCAPE: self.hide,
            keys.VK_LEFT: lambda: document.move_to(document.caret - 1),
            keys.VK_RIGHT: lambda: document.move_to(document.caret + 1),
            keys.VK_HOME: lambda: document.move_to(0),
            keys.VK_END: lambda: document.move_to(len(document.text)),
            keys.VK_DELETE: document.delete_forward,
        }
        action = actions.get(vk)
        if action:
            action()
            self._redraw()

    def on_char(self, code: int) -> None:
        if code == ord("="):
            self.document.evaluate()
        elif code == keys.VK_BACK:
            self.document.backspace()
        elif code >= 0x20:
            self.document.type_char(chr(code))
        else:  # Enter や Esc は on_key で処理済み
            return
        self._set_status("")

    def _paint(self) -> None:
        user32.HideCaret(self.hwnd)
        self._view.paint(self.hwnd, self.document.display(), self.status)
        if user32.GetFocus() == self.hwnd:
            self._show_caret()

    def _show_caret(self) -> None:
        self._view.place_caret(self.hwnd, self.document.text[: self.document.caret])
        user32.ShowCaret(self.hwnd)

    def _wnd_proc(self, hwnd, msg, wparam, lparam):
        # CreateWindowExW の戻り前に呼ばれる分は self.hwnd が未設定なので既定処理にする
        if self.hwnd is None:
            return user32.DefWindowProcW(hwnd, msg, wparam, lparam)
        if msg == winapi.WM_ACTIVATE:
            if wparam & 0xFFFF == WA_INACTIVE and not self._taking_focus:
                user32.ShowWindow(hwnd, SW_HIDE)
        elif msg == winapi.WM_SETFOCUS:
            user32.CreateCaret(hwnd, None, CARET_WIDTH, CARET_HEIGHT)
            self._show_caret()
        elif msg == winapi.WM_KILLFOCUS:
            user32.DestroyCaret()
        elif msg == winapi.WM_ERASEBKGND:
            return 1
        elif msg == winapi.WM_PAINT:
            self._paint()
        elif msg == winapi.WM_TIMER and wparam == _TIMER_ID:
            self._set_status("")
        elif msg == winapi.WM_KEYDOWN:
            self.on_key(wparam)
        elif msg == winapi.WM_CHAR:
            self.on_char(wparam)
        else:
            return user32.DefWindowProcW(hwnd, msg, wparam, lparam)
        return 0
