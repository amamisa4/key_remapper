import ctypes
import unittest
from unittest import mock

import main
from mouse_gestures import WM_LBUTTONDOWN, WM_RBUTTONDOWN


class MainMouseHookTests(unittest.TestCase):
    def setUp(self):
        main.paused = False
        main.mouse_gestures.reset()

    @staticmethod
    def _event(message: int) -> int:
        mouse = main.MSLLHOOKSTRUCT()
        mouse.flags = 0
        return main.mouse_hook_proc(0, message, ctypes.pointer(mouse))

    @mock.patch.object(main.key_logger, "info")
    @mock.patch.object(main.virtual_desktop, "switch_left")
    @mock.patch.object(main, "is_physically_down", return_value=True)
    def test_middle_left_calls_same_switch_api_as_alt_q(self, _middle_pressed, switch_left, _log):
        self.assertEqual(1, self._event(WM_LBUTTONDOWN))
        switch_left.assert_called_once_with()

    @mock.patch.object(main.key_logger, "info")
    @mock.patch.object(main.virtual_desktop, "switch_right")
    @mock.patch.object(main, "is_physically_down", return_value=True)
    def test_middle_right_calls_same_switch_api_as_alt_w(self, _middle_pressed, switch_right, _log):
        self.assertEqual(1, self._event(WM_RBUTTONDOWN))
        switch_right.assert_called_once_with()

    @mock.patch.object(main.ctypes.windll.user32, "CallNextHookEx", return_value=123)
    @mock.patch.object(main, "is_physically_down", return_value=False)
    def test_regular_click_is_passed_to_the_target_application(self, _middle_not_pressed, call_next):
        self.assertEqual(123, self._event(WM_LBUTTONDOWN))
        call_next.assert_called_once()


if __name__ == "__main__":
    unittest.main()
