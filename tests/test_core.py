import ctypes
import logging
import os
import tempfile
import unittest
from unittest import mock

from remapper import dispatcher, gdi, logger, send_input, single_instance, test_mode, winapi
from remapper import window_resize


class DispatcherTests(unittest.TestCase):
    """画面に出ないメッセージ専用ウィンドウを実際に作って確かめる。"""

    def test_tasks_run_from_the_message_loop_and_errors_are_contained(self):
        done = []
        queue = dispatcher.Dispatcher()
        queue.start()
        self.addCleanup(queue.stop)
        with mock.patch.object(dispatcher, "beep") as beep, \
                mock.patch.object(dispatcher.logger, "exception") as log:
            queue.post(lambda: 1 / 0)
            queue.post(lambda: done.append(True))
            self.assertEqual([], done)
            message = ctypes.wintypes.MSG()
            while winapi.user32.PeekMessageW(ctypes.byref(message), None, 0, 0, 1):
                winapi.user32.DispatchMessageW(ctypes.byref(message))
        self.assertEqual([True], done)
        beep.assert_called_once()
        log.assert_called_once()
        queue.stop()
        queue.stop()

    def test_beep(self):
        with mock.patch.object(dispatcher.winsound, "MessageBeep") as sound:
            dispatcher.beep()
        sound.assert_called_once()


class WinapiTests(unittest.TestCase):
    def test_class_is_registered_only_once(self):
        with mock.patch.dict(winapi._window_procs), \
                mock.patch.object(winapi, "user32") as user32:
            user32.LoadCursorW.return_value = None
            winapi.register_window_class("KeyRemapperTwice", lambda *args: 0)
            winapi.register_window_class("KeyRemapperTwice", lambda *args: 0)
        user32.RegisterClassW.assert_called_once()

    def test_create_window_failure_raises(self):
        with self.assertRaises(OSError):
            winapi.create_window("KeyRemapperNoSuchClass")

    def test_monitor_work_area_of_primary_monitor(self):
        _, _, width, height = winapi.monitor_work_area(None)
        self.assertGreater(width, 0)
        self.assertGreater(height, 0)


class GdiTests(unittest.TestCase):
    def test_rgb_and_drawing_restore_objects(self):
        self.assertEqual(0x030201, gdi.rgb((1, 2, 3)))
        with mock.patch.object(gdi, "gdi32") as g, mock.patch.object(gdi, "user32") as u:
            g.SelectObject.return_value = "old"
            gdi.create_font(20, 500)
            with gdi.painting(1) as (hdc, rect):
                gdi.fill_round_rect(hdc, rect, "brush", "pen", 4)
                gdi.draw_text(hdc, "a", rect, "font", (0, 0, 0), gdi.DT_LEFT)
        u.EndPaint.assert_called_once()
        self.assertEqual(mock.call(u.BeginPaint.return_value, "old"), g.SelectObject.call_args)

    def test_round_window_corners(self):
        with mock.patch.object(gdi.ctypes, "windll") as windll:
            gdi.round_window_corners(1)
        windll.dwmapi.DwmSetWindowAttribute.assert_called_once()


class WindowResizeTests(unittest.TestCase):
    def resize(self, *args, hwnd=5):
        with mock.patch.object(window_resize, "user32") as user32, \
                mock.patch.object(window_resize, "monitor_work_area",
                                  return_value=(100, 0, 1000, 500)):
            user32.GetForegroundWindow.return_value = hwnd
            return window_resize.resize_active_window(*args), user32

    def test_resize_only_and_move(self):
        _, user32 = self.resize(0.5, 0.5)
        self.assertEqual((5, None, 0, 0, 500, 250, 0x16), user32.SetWindowPos.call_args.args)
        ok, user32 = self.resize(0.5, 0.5, 0.1, 0.2)
        self.assertTrue(ok)
        self.assertEqual((5, None, 200, 100, 500, 250, 0x14), user32.SetWindowPos.call_args.args)

    def test_no_foreground_window(self):
        self.assertFalse(self.resize(0.5, 0.5, hwnd=None)[0])


class LoggerTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = os.path.join(directory.name, "logs", "app.log")
        self.addCleanup(logger.close)

    def read(self):
        logger.close()
        with open(self.path, encoding="utf-8") as file:
            return file.read()

    def test_normal_mode_keeps_warnings_only(self):
        logger.configure(False, self.path)
        logger.info("skipped")
        logger.warning("kept")
        text = self.read()
        self.assertIn("kept", text)
        self.assertNotIn("skipped", text)

    def test_detail_mode_writes_file_and_stdout(self):
        with mock.patch.object(logger.sys, "stdout") as stdout:
            logger.configure(True, self.path)
            logger.debug("detail")
        self.assertIn("detail", self.read())
        stdout.write.assert_called()
        self.assertEqual([logging.NullHandler], [type(h) for h in logger._logger.handlers])


class SmallModuleTests(unittest.TestCase):
    def test_test_mode_requires_environment_and_marker(self):
        with mock.patch.dict("os.environ", {test_mode.ENV_NAME: "1"}):
            self.assertTrue(test_mode.is_test_input(test_mode.TEST_INPUT_MAGIC))
            self.assertFalse(test_mode.is_test_input(0))
        with mock.patch.dict("os.environ", {test_mode.ENV_NAME: "0"}):
            self.assertFalse(test_mode.is_test_mode())

    def test_second_instance_is_refused(self):
        name = f"Local\\KeyRemapper.Test.{os.getpid()}"
        first = single_instance.acquire(name)
        self.addCleanup(winapi.kernel32.CloseHandle, first)
        self.assertIsNotNone(first)
        self.assertIsNone(single_instance.acquire(name))

    def test_access_denied_means_running(self):
        with mock.patch.object(single_instance, "kernel32") as kernel32, \
                mock.patch.object(single_instance.ctypes, "get_last_error",
                                  return_value=single_instance.ERROR_ACCESS_DENIED):
            kernel32.CreateMutexW.return_value = None
            self.assertIsNone(single_instance.acquire())
        kernel32.CloseHandle.assert_not_called()

    def test_is_down_is_callable_without_mock(self):
        self.assertIsInstance(send_input.is_down(0x87), bool)
