import ctypes
import unittest
from unittest import mock

import main


class CalculatorEscapeTests(unittest.TestCase):
    def test_escape_closes_visible_overlay_and_reaches_focused_app(self):
        self._check_escape(visible=True, closes=True)

    def test_escape_does_not_hide_invisible_overlay(self):
        self._check_escape(visible=False, closes=False)

    def test_escape_release_does_not_hide_overlay(self):
        self._check_escape(visible=True, closes=False, message=main.WM_KEYUP)

    def _check_escape(self, visible, closes, message=main.WM_KEYDOWN):
        keyboard = main.KBDLLHOOKSTRUCT()
        keyboard.vkCode = main.VK_ESCAPE
        with (
            mock.patch.object(main, "paused", False),
            mock.patch.object(main, "win_pressed", False),
            mock.patch.object(main, "hooked_vk", None),
            mock.patch.object(main, "is_physically_down", return_value=False),
            mock.patch.object(main.calc_overlay, "is_visible", return_value=visible),
            mock.patch.object(main.calc_overlay, "hide_overlay") as hide,
            mock.patch.object(main.ctypes.windll.user32, "CallNextHookEx", return_value=123),
        ):
            self.assertEqual(123, main.hook_proc(0, message, ctypes.pointer(keyboard)))
        self.assertEqual(int(closes), hide.call_count)


if __name__ == "__main__":
    unittest.main()
