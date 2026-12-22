"""SendInput でキーを送り、実際に流れたキーを低レベルフックで観測する。

使い方（プロジェクト直下で実行する）:
    .venv\\Scripts\\python.exe tools\\send_keys.py "alt+shift+d"
    .venv\\Scripts\\python.exe tools\\send_keys.py "alt+q" "alt+w" --gap-ms 300

送るキーには目印が付き、テストモードの main.py だけが実キー入力として扱う。
src=test は送ったキー、src=remapper は main.py が出したキー、src=hardware は実キー。
"""

import argparse
import sys
import time

if __package__ in (None, ""):
    import _path  # noqa: F401
else:
    from tools import _path  # noqa: F401

from remapper import keys, send_input, winapi
from remapper.hooks import LLKHF_INJECTED, HookThread
from remapper.test_mode import TEST_INPUT_MAGIC

MODIFIERS = {"ctrl": keys.VK_LCONTROL, "alt": keys.VK_LMENU,
             "shift": keys.VK_LSHIFT, "win": keys.VK_LWIN}
NAMED_KEYS = {
    "space": keys.VK_SPACE, "enter": keys.VK_RETURN, "esc": keys.VK_ESCAPE, "tab": 0x09,
    "backspace": keys.VK_BACK, "delete": keys.VK_DELETE, "insert": 0x2D,
    "left": keys.VK_LEFT, "up": keys.VK_UP, "right": keys.VK_RIGHT, "down": keys.VK_DOWN,
    "home": keys.VK_HOME, "end": keys.VK_END, "pageup": 0x21, "pagedown": 0x22,
    "kanji": keys.VK_HANKAKU_OFF, "kanji_on": keys.VK_HANKAKU_ON,
    "copilot": keys.VK_COPILOT, "volup": keys.VK_VOLUME_UP,
    "voldown": keys.VK_VOLUME_DOWN, "playpause": keys.VK_MEDIA_PLAY_PAUSE,
    **{f"f{number}": keys.VK_F1 + number - 1 for number in range(1, 25)},
    **{char: ord(char.upper()) for char in "abcdefghijklmnopqrstuvwxyz0123456789"},
}
VK_NAMES = {vk: name for name, vk in {**NAMED_KEYS, **MODIFIERS}.items()}


def parse_key(name: str) -> int:
    name = name.strip().lower()
    vk = MODIFIERS.get(name, NAMED_KEYS.get(name))
    if vk is not None:
        return vk
    if name.startswith("0x"):
        return int(name, 16)
    raise ValueError(f"unknown key name: {name!r}")


def send_chord(chord: str, hold_ms: int, step_ms: int) -> None:
    """'alt+shift+d' のように、順に押して逆順に離す。"""
    events = send_input.chord_events(*[parse_key(part) for part in chord.split("+")])
    for index, event in enumerate(events):
        if index == len(events) // 2:
            time.sleep(hold_ms / 1000)
        send_input.send([event], extra_info=TEST_INPUT_MAGIC)
        time.sleep(step_ms / 1000)


class Observer:
    """流れたキーイベントを (経過ミリ秒, 押下, vk, 送信元) で記録する。"""

    def __init__(self):
        self.events = []
        self._started = time.perf_counter()
        self._proc = winapi.HOOKPROC(self._on_key)
        self._thread = HookThread([(winapi.WH_KEYBOARD_LL, self._proc)])

    def _on_key(self, n_code, w_param, l_param):
        if n_code >= 0:
            self.record(w_param, winapi.KBDLLHOOKSTRUCT.from_address(l_param))
        return winapi.user32.CallNextHookEx(None, n_code, w_param, l_param)

    def record(self, message: int, event) -> None:
        source = "hardware"
        if event.flags & LLKHF_INJECTED:
            source = "test" if event.dwExtraInfo == TEST_INPUT_MAGIC else "remapper"
        is_down = message in (winapi.WM_KEYDOWN, winapi.WM_SYSKEYDOWN)
        elapsed = (time.perf_counter() - self._started) * 1000
        self.events.append((elapsed, is_down, event.vkCode, source))

    def __enter__(self):
        self._thread.start()
        return self

    def __exit__(self, *exc_info):
        self._thread.stop()


def format_event(event) -> str:
    elapsed, is_down, vk, source = event
    name = VK_NAMES.get(vk, "?")
    head = f"[{elapsed:8.1f}ms] {'down' if is_down else 'up  '} vk=0x{vk:02X} ({name})"
    return f"{head.ljust(44)} src={source}"


def _parse_args(argv):
    parser = argparse.ArgumentParser(description="キー入力を送り、実際に流れたキーを観測する")
    parser.add_argument("chords", nargs="+", help='例: "alt+shift+d" "f1"（+ で同時押し）')
    parser.add_argument("--hold-ms", type=int, default=60, help="押したままにする時間")
    parser.add_argument("--step-ms", type=int, default=15, help="キー1つごとの待ち時間")
    parser.add_argument("--gap-ms", type=int, default=200, help="ショートカット間の待ち時間")
    parser.add_argument("--observe-ms", type=int, default=400, help="最後に観測を続ける時間")
    return parser.parse_args(argv)


def main(argv=None) -> int:
    args = _parse_args(argv)
    with Observer() as observer:
        for index, chord in enumerate(args.chords):
            print(f"== send: {chord}")
            seen = len(observer.events)
            send_chord(chord, args.hold_ms, args.step_ms)
            is_last = index == len(args.chords) - 1
            time.sleep((args.observe_ms if is_last else args.gap_ms) / 1000)
            for event in observer.events[seen:]:
                print(format_event(event))
    return 0


if __name__ == "__main__":
    sys.exit(main())
