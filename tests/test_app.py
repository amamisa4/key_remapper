import runpy
import unittest
from unittest import mock

from remapper import app, session_events, tray
from tests.test_calc_window import patch


class TrayTests(unittest.TestCase):
    def test_menu_actions_and_fixed_uid(self):
        pystray = patch(self, tray, "pystray")
        patch(self, tray, "Image")
        toggle, exit_app = mock.Mock(), mock.Mock()
        paused = mock.Mock(side_effect=[True, False])
        icon = tray.start(paused, toggle, exit_app)
        (label, on_toggle), (_, on_exit) = [c.args for c in pystray.MenuItem.call_args_list]
        self.assertEqual(["再開", "一時停止"], [label(None), label(None)])
        on_toggle(icon, None)
        on_exit(icon, None)
        toggle.assert_called_once()
        exit_app.assert_called_once()

        target = mock.Mock()
        original = target._message
        icon.run_detached.call_args.kwargs["setup"](target)
        target._message(1, 2, title="t")
        original.assert_called_once_with(1, 2, title="t", uID=tray._UID)
        self.assertTrue(target.visible)


class SessionEventTests(unittest.TestCase):
    def test_resume_and_unlock_call_back(self):
        register = patch(self, session_events, "register_window_class")
        patch(self, session_events, "create_window", return_value=70)
        user32 = patch(self, session_events, "user32")
        patch(self, session_events.ctypes, "windll")
        resumed = mock.Mock()
        self.assertEqual(70, session_events.watch(resumed))
        wnd_proc = register.call_args.args[1]
        for msg, wparam in ((0x0218, 0x12), (0x0218, 0x07), (0x02B1, 8), (0x0218, 0), (0x02B1, 7)):
            wnd_proc(70, msg, wparam, 0)
        self.assertEqual(3, resumed.call_count)
        self.assertEqual(5, user32.DefWindowProcW.call_count)


class ApplicationTests(unittest.TestCase):
    def setUp(self):
        for name in ("Dispatcher", "CalcOverlay"):
            patch(self, app, name)
        self.hooks = patch(self, app, "hooks")
        self.hooks.Pause.return_value.active = False
        self.tray = patch(self, app, "tray")
        patch(self, app, "session_events")
        self.winapi = patch(self, app, "winapi")
        self.application = app.Application()

    def test_run_starts_and_stops_everything(self):
        lines = []
        self.application.run(lines.append)
        self.hooks.HookThread.return_value.start.assert_called_once()
        self.hooks.HookThread.return_value.stop.assert_called_once()
        self.tray.start.return_value.stop.assert_called_once()
        self.assertEqual("起動しました。", lines[0])
        self.assertIn("  Win+Q -> Win+Left", lines)
        self.assertFalse(self.tray.start.call_args.args[0]())

    def test_ctrl_c_and_tray_failure_still_clean_up(self):
        self.hooks.run_message_loop.side_effect = KeyboardInterrupt
        self.application.run(lambda line: None)
        self.tray.start.side_effect = RuntimeError
        with self.assertRaises(RuntimeError):
            self.application.run(lambda line: None)
        self.assertEqual(2, self.hooks.HookThread.return_value.stop.call_count)

    def test_pause_resets_on_resume(self):
        with mock.patch.object(self.application, "reset_input_state") as reset:
            self.application.toggle_pause()
            reset.assert_not_called()
            self.application.toggle_pause()
            reset.assert_called_once()
        self.application.keyboard = mock.Mock()
        self.application.reset_input_state()
        self.application.keyboard.reset.assert_called_once()

    def test_escape_closes_overlay_only_from_outside(self):
        overlay = self.application.overlay
        overlay.close_from_outside.side_effect = [False, True]
        self.application._close_overlay_on_escape()
        self.application._close_overlay_on_escape()
        self.application.dispatcher.post.assert_called_once_with(overlay.hide)

    def test_exit_posts_quit_to_main_thread(self):
        self.application.exit()
        self.winapi.user32.PostThreadMessageW.assert_called_once()


class MainTests(unittest.TestCase):
    def setUp(self):
        self.winapi = patch(self, app, "winapi")
        patch(self, app.ctypes, "windll")
        self.logger = patch(self, app, "logger")
        self.logger.ENABLE_DETAIL_LOG = False
        self.test_mode = patch(self, app, "test_mode")
        self.test_mode.is_test_mode.return_value = False
        self.mutex = patch(self, app, "single_instance")
        self.application = patch(self, app, "Application")
        patch(self, app, "print", create=True)

    def test_requires_admin(self):
        self.winapi.shell32.IsUserAnAdmin.return_value = 0
        self.assertEqual(app.EXIT_NOT_ADMIN, app.main())
        self.application.assert_not_called()

    def test_refuses_second_instance(self):
        self.mutex.acquire.return_value = None
        self.assertEqual(app.EXIT_ALREADY_RUNNING, app.main())

    def test_refused_start_does_not_truncate_the_log(self):
        self.test_mode.is_test_mode.return_value = True
        self.mutex.acquire.return_value = None
        app.main()
        self.logger.configure.assert_called_once_with(detail=False)

    def test_runs_and_releases_mutex(self):
        self.assertEqual(0, app.main())
        self.application.return_value.run.assert_called_once()
        self.winapi.kernel32.CloseHandle.assert_called_once()

    def test_crash_is_logged(self):
        self.application.return_value.run.side_effect = RuntimeError
        with self.assertRaises(RuntimeError):
            app.main()
        self.logger.exception.assert_called_once()

    def test_entry_script(self):
        with mock.patch.object(app, "main", return_value=3), self.assertRaises(SystemExit) as exit:
            runpy.run_path("main.py", run_name="__main__")
        self.assertEqual(3, exit.exception.code)
        runpy.run_path("main.py")
