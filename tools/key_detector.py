"""押したキーの vk と scan code を表示する。Ctrl+C で終了。"""

import sys
import time

if __package__ in (None, ""):
    import _path  # noqa: F401
else:
    from tools import _path  # noqa: F401

from remapper import winapi
from remapper.hooks import HookThread


def format_key(message: int, event) -> str:
    kind = "KeyDown" if message in (winapi.WM_KEYDOWN, winapi.WM_SYSKEYDOWN) else "KeyUp"
    return (f"[{kind}] vkCode: 0x{event.vkCode:02X} ({event.vkCode}), "
            f"scanCode: 0x{event.scanCode:02X} ({event.scanCode})")


def on_key(n_code, w_param, l_param):
    if n_code >= 0:
        event = winapi.KBDLLHOOKSTRUCT.from_address(l_param)
        print(format_key(w_param, event), flush=True)
    return winapi.user32.CallNextHookEx(None, n_code, w_param, l_param)


def main() -> int:
    proc = winapi.HOOKPROC(on_key)
    thread = HookThread([(winapi.WH_KEYBOARD_LL, proc)])
    thread.start()
    print("確認したいキーを押してください。終了は Ctrl + C です。")
    try:
        while True:
            time.sleep(0.5)
    except KeyboardInterrupt:
        pass
    finally:
        thread.stop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
