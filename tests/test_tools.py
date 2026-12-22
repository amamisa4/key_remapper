import contextlib
import io
import os
import runpy
import sys
import tempfile
import unittest
from unittest import mock

from remapper import hooks, winapi
from tests.test_calc_window import patch
from tools import _path, key_detector, send_keys, test_instance


def quiet(test):
    buffer = io.StringIO()
    context = contextlib.redirect_stdout(buffer)
    context.__enter__()
    test.addCleanup(context.__exit__, None, None, None)
    return buffer


def run_script(test, path, *args):
    """python tools/x.py と同じ形で実行し、終了コードを返す。"""
    directory = os.path.join(_path.PROJECT_DIR, "tools")
    with mock.patch.object(sys, "path", [directory, *sys.path]), \
            mock.patch.object(sys, "argv", [path, *args]), test.assertRaises(SystemExit) as exit:
        runpy.run_path(os.path.join(directory, path), run_name="__main__")
    return exit.exception.code


class PathTests(unittest.TestCase):
    def test_adds_project_directory(self):
        with mock.patch.object(sys, "path", []):
            runpy.run_path(_path.__file__)
            self.assertEqual([_path.PROJECT_DIR], sys.path)


class SendKeysTests(unittest.TestCase):
    def test_parse_key(self):
        self.assertEqual([0xA4, 0x44, 0xF3, 0x86, 0x70],
                         [send_keys.parse_key(n) for n in ("Alt", "d", "kanji", "0x86", "f1")])
        with self.assertRaises(ValueError):
            send_keys.parse_key("nope")

    def test_chord_is_marked_and_ordered(self):
        send = patch(self, send_keys.send_input, "send")
        patch(self, send_keys.time, "sleep")
        send_keys.send_chord("alt+d", 1, 1)
        self.assertEqual([[(0xA4, False)], [(0x44, False)], [(0x44, True)], [(0xA4, True)]],
                         [c.args[0] for c in send.call_args_list])

    def test_observer_classifies_sources(self):
        observer = send_keys.Observer()
        for flags, extra in ((0, 0), (0x10, 0), (0x10, send_keys.TEST_INPUT_MAGIC)):
            observer.record(winapi.WM_KEYDOWN, winapi.KBDLLHOOKSTRUCT(flags=flags, dwExtraInfo=extra))
        self.assertEqual(["hardware", "remapper", "test"], [e[3] for e in observer.events])
        event = winapi.KBDLLHOOKSTRUCT(vkCode=0x44)
        with mock.patch.object(send_keys.winapi, "user32") as user32:
            user32.CallNextHookEx.return_value = 0
            observer._on_key(0, winapi.WM_KEYUP, winapi.ctypes.addressof(event))
            observer._on_key(-1, 0, 0)
        self.assertIn("up   vk=0x44 (d)", send_keys.format_event(observer.events[-1]))
        self.assertIn("down", send_keys.format_event(observer.events[0]))

    def test_main_prints_observed_events(self):
        output = quiet(self)
        patch(self, send_keys, "HookThread")
        patch(self, send_keys.time, "sleep")

        def chord(name, hold, step):
            observer.events.append((1.0, True, 0x44, "test"))

        observer = send_keys.Observer()
        patch(self, send_keys, "Observer", return_value=contextlib.nullcontext(observer))
        patch(self, send_keys, "send_chord", side_effect=chord)
        self.assertEqual(0, send_keys.main(["a", "b"]))
        self.assertEqual(2, output.getvalue().count("src=test"))

    def test_observer_context_controls_thread(self):
        thread = patch(self, send_keys, "HookThread").return_value
        with send_keys.Observer():
            thread.start.assert_called_once()
        thread.stop.assert_called_once()

    def test_script_entry(self):
        quiet(self)
        self.assertEqual(0, run_script(self, "send_keys.py", "--help"))


class KeyDetectorTests(unittest.TestCase):
    def test_prints_key_events(self):
        output = quiet(self)
        user32 = patch(self, key_detector.winapi, "user32")
        user32.CallNextHookEx.return_value = 0
        event = winapi.KBDLLHOOKSTRUCT(vkCode=0x41, scanCode=0x1E)
        key_detector.on_key(0, winapi.WM_KEYDOWN, winapi.ctypes.addressof(event))
        key_detector.on_key(0, winapi.WM_KEYUP, winapi.ctypes.addressof(event))
        key_detector.on_key(-1, 0, 0)
        self.assertIn("[KeyDown] vkCode: 0x41", output.getvalue())
        self.assertIn("[KeyUp]", output.getvalue())

    def test_script_runs_until_ctrl_c(self):
        quiet(self)
        thread = patch(self, hooks, "HookThread").return_value
        with mock.patch("time.sleep", side_effect=[None, KeyboardInterrupt]):
            self.assertEqual(0, run_script(self, "key_detector.py"))
        thread.stop.assert_called_once()


class TestInstanceTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.pid_file = os.path.join(directory.name, "pid")
        self.stdout_log = os.path.join(directory.name, "out.log")
        patch(self, test_instance, "LOG_DIR", new=directory.name)
        patch(self, test_instance, "PID_FILE", new=self.pid_file)
        patch(self, test_instance, "STDOUT_LOG", new=self.stdout_log)
        self.run_process = patch(self, test_instance.subprocess, "run")
        self.run_process.return_value.stdout = "python.exe 42 Console"
        self.popen = patch(self, test_instance.subprocess, "Popen")
        self.process = self.popen.return_value
        self.process.pid = 42
        self.process.poll.return_value = None
        self.sleep = patch(self, test_instance.time, "sleep")
        self.output = quiet(self)

    def write_ready(self, *args):
        with open(self.stdout_log, "w", encoding="utf-8") as file:
            file.write(test_instance.READY_TEXT)

    def test_start_status_stop(self):
        self.sleep.side_effect = self.write_ready
        self.assertEqual(0, test_instance.start())
        self.assertEqual(0, test_instance.start())
        self.popen.assert_called_once()
        test_instance.status()
        test_instance.stop()
        self.assertFalse(os.path.exists(self.pid_file))
        test_instance.stop()
        test_instance.status()
        text = self.output.getvalue()
        for expected in ("started: pid 42", "already running", "running: pid 42",
                         "stopped: pid 42", "not running"):
            self.assertIn(expected, text)

    def test_early_exit(self):
        self.process.poll.return_value = 1
        for code, message in ((2, "already running"), (1, "exited early")):
            with self.subTest(code=code):
                self.process.returncode = code
                self.run_process.return_value.stdout = ""
                self.assertEqual(code, test_instance.start())
                self.assertIn(message, self.output.getvalue())

    def test_timeout(self):
        patch(self, test_instance.time, "monotonic", side_effect=[0, 1, 99])
        self.assertEqual(1, test_instance.start())
        self.assertIn("not ready", self.output.getvalue())

    def test_usage_and_script_entry(self):
        self.assertEqual(1, test_instance.main([]))
        self.assertEqual(0, test_instance.main(["status"]))
        self.assertEqual(1, run_script(self, "test_instance.py"))
