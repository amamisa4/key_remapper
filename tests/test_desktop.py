import unittest
from unittest import mock

from remapper import winapi
from remapper.desktop import actions, notification, switcher
from tests.test_calc_window import patch


class ActionTests(unittest.TestCase):
    def setUp(self):
        self.desktops = ["first", "second", "third"]
        patch(self, actions, "get_virtual_desktops", side_effect=lambda: self.desktops)
        self.current = patch(self, actions, "VirtualDesktop").current
        self.current.return_value.number = 1
        self.view = patch(self, actions, "AppView").return_value
        self.win32gui = patch(self, actions, "win32gui")
        self.win32gui.GetForegroundWindow.return_value = 7
        self.switcher = patch(self, actions, "switcher")
        self.notification = patch(self, actions, "notification")
        self.beep = patch(self, actions, "beep")

    def test_switch_wraps_around(self):
        actions.switch_desktop(-1)
        self.switcher.switch_to.assert_called_once_with("third")

    def test_single_desktop_beeps(self):
        self.desktops = ["only"]
        actions.switch_desktop(1)
        actions.move_window(1)
        self.assertEqual(2, self.beep.call_count)
        self.switcher.switch_to.assert_not_called()

    def test_move_window(self):
        actions.move_window(1)
        self.view.move.assert_called_once_with("second")
        self.switcher.switch_to.assert_called_once_with("second")

    def test_no_foreground_window_beeps(self):
        self.win32gui.GetForegroundWindow.return_value = 0
        actions.move_window(1)
        actions.toggle_pin()
        self.assertEqual(2, self.beep.call_count)

    def test_toggle_pin(self):
        self.view.is_pinned.side_effect = [True, False]
        actions.toggle_pin()
        actions.toggle_pin()
        self.view.unpin.assert_called_once()
        self.view.pin.assert_called_once()
        self.assertEqual(2, self.notification.show.call_count)

    def test_com_error_reconnects_once(self):
        init = patch(self, actions.Managers, "__init__", new=mock.Mock(return_value=None))
        call = mock.Mock(side_effect=[actions._ctypes.COMError(1, "x", None), "ok"])
        self.assertEqual("ok", actions._with_reconnect(call))
        init.assert_called_once()


class SwitcherTests(unittest.TestCase):
    def setUp(self):
        self.gui = patch(self, switcher, "win32gui")
        self.process = patch(self, switcher, "win32process")
        self.app_view = patch(self, switcher, "AppView")
        self.app_view.return_value.is_pinned.return_value = False
        self.process.GetWindowThreadProcessId.side_effect = lambda hwnd: (hwnd, 0)
        self.gui.GetForegroundWindow.return_value = 1
        self.gui.FindWindow.side_effect = lambda name, _: {switcher._SHELL_CLASS: 3}.get(name, 4)
        self.gui.GetClassName.return_value = "App"
        self.desktop = mock.Mock()
        self.desktop.apps_by_z_order.return_value = [mock.Mock(hwnd=2)]

    def test_full_switch_activates_shell_and_focuses_target(self):
        switcher.switch_to(self.desktop)
        self.desktop.go.assert_called_once()
        self.gui.BringWindowToTop.assert_called_once_with(2)
        self.assertEqual(4, self.process.AttachThreadInput.call_count)

    def test_same_thread_does_not_attach(self):
        self.process.GetWindowThreadProcessId.side_effect = lambda hwnd: (1, 0)
        switcher.switch_to(self.desktop)
        self.process.AttachThreadInput.assert_not_called()

    def test_target_on_the_same_thread_is_set_foreground(self):
        self.process.GetWindowThreadProcessId.side_effect = lambda hwnd: (1, 0)
        switcher.switch_to(self.desktop)
        self.gui.SetForegroundWindow.assert_called_once_with(2)
        self.gui.BringWindowToTop.assert_called_once_with(2)

    def test_no_shell_and_empty_desktop(self):
        self.gui.FindWindow.side_effect = lambda name, _: 0
        self.desktop.apps_by_z_order.return_value = []
        switcher.switch_to(self.desktop)
        self.desktop.go.assert_called_once()
        self.gui.SendMessage.assert_not_called()

    def test_target_already_foreground_after_switch(self):
        self.gui.GetForegroundWindow.side_effect = [1, 2]
        switcher.switch_to(self.desktop)
        self.gui.BringWindowToTop.assert_not_called()

    def test_cases_that_skip_the_trick(self):
        for foreground, class_name, pinned in ((0, "App", False), (2, "App", False),
                                               (4, "App", False), (1, switcher._TASK_VIEW_CLASS, False),
                                               (1, "App", True)):
            with self.subTest(foreground=foreground, class_name=class_name, pinned=pinned):
                self.gui.GetForegroundWindow.return_value = foreground
                self.gui.GetClassName.return_value = class_name
                self.app_view.return_value.is_pinned.return_value = pinned
                switcher.switch_to(self.desktop)
                self.gui.SendMessage.assert_not_called()

    def test_window_without_app_view_is_not_pinned(self):
        self.app_view.side_effect = RuntimeError
        self.assertFalse(switcher._is_pinned(1))

    def test_failure_falls_back_to_plain_switch(self):
        self.desktop.apps_by_z_order.side_effect = RuntimeError
        switcher.switch_to(self.desktop)
        self.desktop.go.assert_called_once()


class NotificationTests(unittest.TestCase):
    def setUp(self):
        self.user32 = patch(self, notification, "user32")
        patch(self, notification, "gdi32")
        self.gdi = patch(self, notification, "gdi")
        self.create = patch(self, notification, "create_window", side_effect=[60, 61])
        self.register = patch(self, notification, "register_window_class")
        patch(self, notification, "_toast", new=notification._Toast())

    def test_show_replaces_previous_toast(self):
        notification.show(1, "a")
        notification.show(1, "b")
        self.register.assert_called_once()
        self.user32.DestroyWindow.assert_called_once_with(60)
        self.assertEqual("b", notification._toast.text)

    def test_window_messages(self):
        notification.show(1, "a")
        self.gdi.painting.return_value.__enter__.return_value = (1, mock.Mock())
        self.assertEqual(1, notification._wnd_proc(60, winapi.WM_ERASEBKGND, 0, 0))
        notification._wnd_proc(60, winapi.WM_PAINT, 0, 0)
        self.gdi.draw_text.assert_called_once()
        notification._wnd_proc(60, winapi.WM_TIMER, 0, 0)
        notification._wnd_proc(60, winapi.WM_TIMER, 0, 0)
        self.user32.DestroyWindow.assert_called_once_with(60)
        notification._wnd_proc(60, winapi.WM_DESTROY, 0, 0)
        self.user32.DefWindowProcW.assert_called_once()
