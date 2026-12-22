import unittest
from unittest import mock

from remapper import keys as k
from remapper import winapi
from remapper.calc import clipboard, overlay, view


def patch(test, target, name, **kwargs):
    patcher = mock.patch.object(target, name, **kwargs)
    mocked = patcher.start()
    test.addCleanup(patcher.stop)
    return mocked


class ClipboardTests(unittest.TestCase):
    def setUp(self):
        self.user32 = patch(self, clipboard, "user32")
        self.kernel32 = patch(self, clipboard, "kernel32")
        self.ctypes = patch(self, clipboard, "ctypes")

    def test_read(self):
        self.ctypes.wstring_at.return_value = "12"
        self.assertEqual("12", clipboard.read_text(1))
        self.kernel32.GlobalUnlock.assert_called_once()
        self.user32.CloseClipboard.assert_called_once()

    def test_read_without_text_or_access(self):
        self.user32.GetClipboardData.return_value = None
        self.assertIsNone(clipboard.read_text(1))
        self.user32.OpenClipboard.return_value = 0
        self.assertIsNone(clipboard.read_text(1))

    def test_write_transfers_ownership(self):
        self.assertTrue(clipboard.write_text(1, "3"))
        self.kernel32.GlobalFree.assert_not_called()

    def test_write_failures_free_memory(self):
        self.user32.SetClipboardData.return_value = None
        self.assertFalse(clipboard.write_text(1, "3"))
        self.kernel32.GlobalLock.return_value = None
        self.assertFalse(clipboard.write_text(1, "3"))
        self.assertEqual(2, self.kernel32.GlobalFree.call_count)
        self.kernel32.GlobalAlloc.return_value = None
        self.assertFalse(clipboard.write_text(1, "3"))
        self.assertEqual(2, self.kernel32.GlobalFree.call_count)


class ViewTests(unittest.TestCase):
    def test_paint_and_caret(self):
        gdi = patch(self, view, "gdi")
        patch(self, view, "gdi32")
        user32 = patch(self, view, "user32")
        gdi.painting.return_value.__enter__.return_value = (1, mock.Mock(right=560, bottom=88))
        screen = view.View()
        screen.paint(1, "1+2", "")
        screen.paint(1, "1+2", "Copied")
        self.assertEqual(3, gdi.draw_text.call_count)
        screen.place_caret(1, "1+")
        user32.SetCaretPos.assert_called_once()


class HandleTypeTests(unittest.TestCase):
    """64bit では DC ハンドルが 32bit を超えることがある。本物の gdi32 に渡して確かめる。"""

    def test_caret_accepts_a_large_device_context(self):
        screen = view.View()
        with mock.patch.object(view.user32, "GetDC", return_value=0xFFFFFFFF9A010ABC), \
                mock.patch.object(view.user32, "ReleaseDC"), \
                mock.patch.object(view.user32, "SetCaretPos") as set_caret:
            screen.place_caret(1, "1+")
        set_caret.assert_called_once()


class OverlayTests(unittest.TestCase):
    def setUp(self):
        self.user32 = patch(self, overlay, "user32")
        self.kernel32 = patch(self, overlay, "kernel32")
        self.clipboard = patch(self, overlay, "clipboard")
        self.view = patch(self, overlay, "View").return_value
        self.user32.GetKeyState.return_value = 0
        self.create = patch(self, overlay, "create_window", return_value=50)
        patch(self, overlay, "register_window_class")
        patch(self, overlay.gdi, "round_window_corners")
        patch(self, overlay.winapi, "monitor_work_area", return_value=(0, 0, 1000, 500))
        self.user32.IsWindowVisible.return_value = False
        self.user32.GetForegroundWindow.return_value = 9
        self.calc = overlay.CalcOverlay()

    def send(self, msg, wparam=0):
        return self.calc._wnd_proc(50, msg, wparam, 0)

    def type(self, text):
        for char in text:
            self.send(winapi.WM_CHAR, ord(char))

    def test_show_centers_window_and_takes_focus(self):
        self.kernel32.GetCurrentThreadId.return_value = 1
        self.user32.GetWindowThreadProcessId.return_value = 2
        self.calc.toggle()
        self.assertEqual((50, None, 220, 206), self.user32.SetWindowPos.call_args.args[:4])
        self.assertEqual(2, self.user32.AttachThreadInput.call_count)
        self.user32.GetForegroundWindow.return_value = None
        self.calc.show()
        self.create.assert_called_once()
        self.assertEqual(2, self.user32.AttachThreadInput.call_count)

    def test_deactivation_while_taking_focus_keeps_window_open(self):
        def deactivate(hwnd):
            self.send(winapi.WM_ACTIVATE, overlay.WA_INACTIVE)

        self.user32.BringWindowToTop.side_effect = deactivate
        self.calc.show()
        self.assertNotIn(mock.call(50, overlay.SW_HIDE), self.user32.ShowWindow.call_args_list)
        self.send(winapi.WM_ACTIVATE, overlay.WA_INACTIVE)
        self.assertIn(mock.call(50, overlay.SW_HIDE), self.user32.ShowWindow.call_args_list)

    def test_toggle_hides_visible_window(self):
        self.calc.hide()
        self.user32.ShowWindow.assert_not_called()
        self.calc.show()
        self.user32.IsWindowVisible.return_value = True
        self.assertTrue(self.calc.close_from_outside())
        self.user32.GetForegroundWindow.return_value = 50
        self.assertFalse(self.calc.close_from_outside())
        self.calc.toggle()
        self.assertEqual((50, overlay.SW_HIDE), self.user32.ShowWindow.call_args.args)

    def test_typing_editing_and_evaluating(self):
        self.calc.show()
        self.type("12+3")
        for vk in (k.VK_HOME, k.VK_RIGHT, k.VK_LEFT, k.VK_DELETE, k.VK_END, 0x41):
            self.send(winapi.WM_KEYDOWN, vk)
        self.assertEqual("2+3", self.calc.document.text)
        self.type("=")
        self.assertEqual("5", self.calc.document.result)
        self.type("\b\r")
        self.assertIsNone(self.calc.document.result)
        self.send(winapi.WM_KEYDOWN, k.VK_RETURN)
        self.assertEqual("5", self.calc.document.result)
        self.send(winapi.WM_KEYDOWN, k.VK_ESCAPE)
        self.assertEqual((50, overlay.SW_HIDE), self.user32.ShowWindow.call_args.args)

    def test_copy_and_paste_shortcuts(self):
        self.calc.show()
        # 非同期の状態ではなく、メッセージ時点の状態 (GetKeyState) を見る
        self.user32.GetKeyState.return_value = -32768
        self.send(winapi.WM_KEYDOWN, k.VK_C)
        self.clipboard.write_text.assert_not_called()
        self.clipboard.read_text.return_value = "4"
        self.send(winapi.WM_KEYDOWN, k.VK_V)
        self.clipboard.read_text.return_value = None
        self.send(winapi.WM_KEYDOWN, k.VK_V)
        self.send(winapi.WM_KEYDOWN, k.VK_RETURN)
        self.send(winapi.WM_KEYDOWN, k.VK_C)
        self.clipboard.write_text.assert_called_once_with(50, "4")
        self.assertEqual("Copied", self.calc.status)
        self.send(winapi.WM_TIMER, 1)
        self.assertEqual("", self.calc.status)

    def test_window_messages(self):
        self.assertIs(self.user32.DefWindowProcW.return_value, self.send(winapi.WM_PAINT))
        self.calc.show()
        self.assertEqual(1, self.send(winapi.WM_ERASEBKGND))
        self.send(winapi.WM_SETFOCUS)
        self.user32.CreateCaret.assert_called_once()
        self.user32.GetFocus.return_value = 50
        self.send(winapi.WM_PAINT)
        self.user32.GetFocus.return_value = 0
        self.send(winapi.WM_PAINT)
        self.assertEqual(2, self.view.paint.call_count)
        self.assertEqual(2, self.view.place_caret.call_count)
        self.send(winapi.WM_KILLFOCUS)
        self.user32.DestroyCaret.assert_called_once()
        self.user32.ShowWindow.reset_mock()
        self.send(winapi.WM_ACTIVATE, 1)
        self.user32.ShowWindow.assert_not_called()
        self.send(winapi.WM_ACTIVATE, 0)
        self.user32.ShowWindow.assert_called_once_with(50, overlay.SW_HIDE)
        self.assertIs(self.user32.DefWindowProcW.return_value, self.send(0x0400))
