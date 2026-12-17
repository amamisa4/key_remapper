"""
tools/send_keys.py
SendInput でキー入力を送り、同時に低レベルフックで「実際に流れたキー」を記録する。
ショートカットが発火したか（変換後のキーが出力されたか）を、人手なしで確認するための道具。

使い方（プロジェクト直下で実行する）:
    .venv\\Scripts\\python.exe tools\\send_keys.py "alt+shift+d"
    .venv\\Scripts\\python.exe tools\\send_keys.py "f1" --observe-ms 500
    .venv\\Scripts\\python.exe tools\\send_keys.py "alt+q" "alt+w" --gap-ms 300

送るキーには test_mode.TEST_INPUT_MAGIC を dwExtraInfo に付ける。
テストモードで起動した main.py だけがこれを実キー入力として処理する。

出力: 観測したキーイベントを1行ずつ表示する。
    [  12.3ms] down vk=0xA4 (LAlt)  src=test
    [  45.0ms] down vk=0x44 (D)     src=test
    [  47.1ms] down vk=0x5B (LWin)  src=remapper   <- 変換後に main.py が送ったキー
src=test は自分が送ったキー、src=remapper は main.py が送ったキー（目印なしの注入）、
src=hardware は実キーボード入力。
"""

import argparse
import ctypes
import ctypes.wintypes as wt
import os
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from test_mode import TEST_INPUT_MAGIC  # noqa: E402

# ── 定数 ───────────────────────────────────────────────────
INPUT_KEYBOARD = 1
KEYEVENTF_EXTENDEDKEY = 0x0001
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_SCANCODE = 0x0008
WH_KEYBOARD_LL = 13
WM_KEYDOWN, WM_KEYUP, WM_SYSKEYDOWN, WM_SYSKEYUP = 0x0100, 0x0101, 0x0104, 0x0105
LLKHF_INJECTED = 0x10
WM_QUIT = 0x0012

MODIFIERS = {"ctrl": 0xA2, "alt": 0xA4, "shift": 0xA0, "win": 0x5B}

NAMED_KEYS = {
    "space": 0x20, "enter": 0x0D, "return": 0x0D, "esc": 0x1B, "escape": 0x1B,
    "tab": 0x09, "backspace": 0x08, "delete": 0x2E, "insert": 0x2D,
    "left": 0x25, "up": 0x26, "right": 0x27, "down": 0x28,
    "home": 0x24, "end": 0x23, "pageup": 0x21, "pagedown": 0x22,
    "kanji": 0x19, "hankaku": 0x19, "oem_auto": 0xF3, "oem_enable": 0xF4,
    "copilot": 0x86,
    "volup": 0xAF, "voldown": 0xAE, "playpause": 0xB3,
}
for _i in range(1, 25):
    NAMED_KEYS[f"f{_i}"] = 0x6F + _i
for _c in "abcdefghijklmnopqrstuvwxyz":
    NAMED_KEYS[_c] = ord(_c.upper())
for _d in "0123456789":
    NAMED_KEYS[_d] = ord(_d)

# 拡張キー（スキャンコードに E0 が付くキー）
EXTENDED_VKS = {0x25, 0x26, 0x27, 0x28, 0x24, 0x23, 0x21, 0x22, 0x2D, 0x2E, 0x5B, 0x5C, 0xA3, 0xA5}

VK_NAMES = {v: k for k, v in NAMED_KEYS.items()}
VK_NAMES.update({0xA0: "LShift", 0xA1: "RShift", 0xA2: "LCtrl", 0xA3: "RCtrl",
                 0xA4: "LAlt", 0xA5: "RAlt", 0x5B: "LWin", 0x5C: "RWin"})


# ── SendInput ──────────────────────────────────────────────
class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wt.WORD), ("wScan", wt.WORD), ("dwFlags", wt.DWORD),
                ("time", wt.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wt.LONG), ("dy", wt.LONG), ("mouseData", wt.DWORD),
                ("dwFlags", wt.DWORD), ("time", wt.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class _INPUT_UNION(ctypes.Union):
    # MOUSEINPUT を含めて、64bit 環境での正しい構造体サイズ（40バイト）にする
    _fields_ = [("ki", KEYBDINPUT), ("mi", MOUSEINPUT)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", wt.DWORD), ("_u", _INPUT_UNION)]


def parse_key(name: str) -> int:
    name = name.strip().lower()
    if name in MODIFIERS:
        return MODIFIERS[name]
    if name in NAMED_KEYS:
        return NAMED_KEYS[name]
    if name.startswith("0x"):
        return int(name, 16)
    raise ValueError(f"unknown key name: {name!r}")


def send_one(vk: int, keyup: bool) -> None:
    scan = ctypes.windll.user32.MapVirtualKeyW(vk, 0)  # MAPVK_VK_TO_VSC
    flags = KEYEVENTF_KEYUP if keyup else 0
    if vk in EXTENDED_VKS:
        flags |= KEYEVENTF_EXTENDEDKEY
    inp = INPUT()
    inp.type = INPUT_KEYBOARD
    inp._u.ki.wVk = vk
    inp._u.ki.wScan = scan
    inp._u.ki.dwFlags = flags
    inp._u.ki.dwExtraInfo = TEST_INPUT_MAGIC
    sent = ctypes.windll.user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))
    if sent != 1:
        raise OSError(f"SendInput failed for vk=0x{vk:02X} (error {ctypes.GetLastError()})")


def send_chord(chord: str, hold_ms: int, step_ms: int) -> None:
    """'alt+shift+d' のように、修飾キーを押したまま最後のキーを押して離す。"""
    vks = [parse_key(p) for p in chord.split("+")]
    for vk in vks:
        send_one(vk, False)
        time.sleep(step_ms / 1000)
    time.sleep(hold_ms / 1000)
    for vk in reversed(vks):
        send_one(vk, True)
        time.sleep(step_ms / 1000)


# ── 観測フック ─────────────────────────────────────────────
class KBDLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [("vkCode", wt.DWORD), ("scanCode", wt.DWORD), ("flags", wt.DWORD),
                ("time", wt.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


HookProc = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, ctypes.c_int, wt.WPARAM, ctypes.POINTER(KBDLLHOOKSTRUCT))


class Observer:
    """別スレッドで低レベルフックを張り、流れたキーイベントを記録する。"""

    def __init__(self):
        self.events = []
        self._t0 = time.perf_counter()
        self._thread_id = None
        self._ready = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._proc = HookProc(self._on_key)  # GC回収防止のため保持する

    def _on_key(self, n_code, w_param, l_param):
        if n_code >= 0:
            kb = l_param.contents
            if kb.flags & LLKHF_INJECTED:
                src = "test" if kb.dwExtraInfo == TEST_INPUT_MAGIC else "remapper"
            else:
                src = "hardware"
            down = w_param in (WM_KEYDOWN, WM_SYSKEYDOWN)
            self.events.append(((time.perf_counter() - self._t0) * 1000, down, kb.vkCode, src))
        return ctypes.windll.user32.CallNextHookEx(None, n_code, w_param, l_param)

    def _run(self):
        self._thread_id = ctypes.windll.kernel32.GetCurrentThreadId()
        hook = ctypes.windll.user32.SetWindowsHookExW(WH_KEYBOARD_LL, self._proc, None, 0)
        if not hook:
            self._ready.set()
            return
        self._ready.set()
        msg = wt.MSG()
        while ctypes.windll.user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            ctypes.windll.user32.TranslateMessage(ctypes.byref(msg))
            ctypes.windll.user32.DispatchMessageW(ctypes.byref(msg))
        ctypes.windll.user32.UnhookWindowsHookEx(hook)

    def start(self):
        self._thread.start()
        self._ready.wait(2)

    def stop(self):
        if self._thread_id:
            ctypes.windll.user32.PostThreadMessageW(self._thread_id, WM_QUIT, 0, 0)
        self._thread.join(2)


def format_event(ev) -> str:
    t, down, vk, src = ev
    name = VK_NAMES.get(vk, "?")
    return f"[{t:8.1f}ms] {'down' if down else 'up  '} vk=0x{vk:02X} ({name})".ljust(44) + f" src={src}"


def main() -> int:
    ap = argparse.ArgumentParser(description="キー入力を送り、実際に流れたキーを観測する")
    ap.add_argument("chords", nargs="+", help='例: "alt+shift+d" "f1"（+ で同時押し）')
    ap.add_argument("--hold-ms", type=int, default=60, help="最後のキーを押している時間")
    ap.add_argument("--step-ms", type=int, default=15, help="キー1つごとの待ち時間")
    ap.add_argument("--gap-ms", type=int, default=200, help="ショートカット間の待ち時間")
    ap.add_argument("--observe-ms", type=int, default=400, help="送信後に観測を続ける時間")
    args = ap.parse_args()

    obs = Observer()
    obs.start()
    try:
        for i, chord in enumerate(args.chords):
            print(f"== send: {chord}")
            n_before = len(obs.events)
            send_chord(chord, args.hold_ms, args.step_ms)
            time.sleep((args.gap_ms if i < len(args.chords) - 1 else args.observe_ms) / 1000)
            for ev in obs.events[n_before:]:
                print(format_event(ev))
    finally:
        obs.stop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
