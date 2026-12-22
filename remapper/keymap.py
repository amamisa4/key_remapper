"""ショートカットの定義表。上から順に調べ、最初に一致したものを実行する。"""

import webbrowser
from collections.abc import Callable
from dataclasses import dataclass
from functools import partial

from remapper import keys as k
from remapper import send_input, window_resize
from remapper.desktop import actions as desktop

CHATGPT_URL = "https://chatgpt.com/"
_MODIFIER_GROUPS = {"win": k.WIN_KEYS, "shift": k.SHIFT_KEYS, "ctrl": k.CTRL_KEYS, "alt": k.ALT_KEYS}


@dataclass(frozen=True)
class Rule:
    label: str
    keys: frozenset[int]
    needs: frozenset[str]
    forbids: frozenset[str]
    action: Callable[[frozenset[int]], None]  # 引数は押されている修飾キー

    def matches(self, vk: int, held: frozenset[int]) -> bool:
        active = {name for name, group in _MODIFIER_GROUPS.items() if held & group}
        return vk in self.keys and self.needs <= active and not self.forbids & active


def _rule(label: str, key, needs: str, action, forbids: str = "") -> Rule:
    key_set = key if isinstance(key, frozenset) else frozenset({key})
    return Rule(label, key_set, frozenset(needs.split()), frozenset(forbids.split()), action)


def _tap(*vks: int):
    return lambda held: send_input.tap(*vks)


def _clipboard_history(held: frozenset[int]) -> None:
    send_input.tap_without(held & k.ALT_KEYS, k.VK_LCONTROL, k.VK_LWIN, k.VK_V)


def _enter_without_ctrl(held: frozenset[int]) -> None:
    send_input.tap_without(held & k.CTRL_KEYS, k.VK_RETURN)


def build_rules(post: Callable, toggle_calculator: Callable[[], None]) -> list[Rule]:
    """post はフックの外で処理を実行する関数。"""

    def later(function, *args):
        task = partial(function, *args)
        return lambda held: post(task)

    def open_chatgpt(held):
        post(partial(webbrowser.open, CHATGPT_URL))
        send_input.tap(k.VK_LCONTROL)  # Win を離してもスタートメニューが開かないようにする

    resize = window_resize.resize_active_window
    move, switch = desktop.move_window, desktop.switch_desktop
    # Win を使う変換は、Win が物理的に押されたままなので矢印キーだけを送る
    return [
        _rule("Win+Q -> Win+Left", k.VK_Q, "win", _tap(k.VK_LEFT), "shift"),
        _rule("Win+W -> Win+Right", k.VK_W, "win", _tap(k.VK_RIGHT), "shift"),
        _rule("Win+半角/全角 -> Win+Up (最大化)", k.HANKAKU_KEYS, "win", _tap(k.VK_UP), "shift alt"),
        _rule("Win+Shift+Z -> Win+Shift+Left (左画面へ)", k.VK_Z, "win shift", _tap(k.VK_LEFT), "alt"),
        _rule("Win+Shift+X -> Win+Shift+Right (右画面へ)", k.VK_X, "win shift", _tap(k.VK_RIGHT), "alt"),
        _rule("Alt+Shift+Z (左の仮想デスクトップへ移動)", k.VK_Z, "alt shift", later(move, -1)),
        _rule("Alt+Shift+X (右の仮想デスクトップへ移動)", k.VK_X, "alt shift", later(move, 1)),
        _rule("Alt+Shift+D (全デスクトップ表示の切り替え)", k.VK_D, "alt shift", later(desktop.toggle_pin)),
        _rule("F1 -> Win+H (音声入力)", k.VK_F1, "", _tap(k.VK_LWIN, k.VK_H), "win shift ctrl alt"),
        _rule("Alt+F1 (リサイズ 横長)", k.VK_F1, "alt", later(resize, 0.55, 0.681)),
        _rule("Alt+F2 (リサイズ 縦長、左寄せ)", k.VK_F2, "alt", later(resize, 0.477, 0.964, 0.001, 0.024)),
        _rule("Alt+F3 (リサイズ 小)", k.VK_F3, "alt", later(resize, 0.42, 0.55)),
        _rule("Alt+Space (電卓)", k.VK_SPACE, "alt", later(toggle_calculator)),
        _rule("Alt+1 (音量下げ)", k.VK_1, "alt", _tap(k.VK_VOLUME_DOWN)),
        _rule("Alt+2 (音量上げ)", k.VK_2, "alt", _tap(k.VK_VOLUME_UP)),
        _rule("Win+Esc (再生/一時停止)", k.VK_ESCAPE, "win", _tap(k.VK_MEDIA_PLAY_PAUSE)),
        _rule("Alt+C -> Ctrl+Win+V (クリップボード履歴)", k.VK_C, "alt", _clipboard_history),
        _rule("Alt+Q (左の仮想デスクトップ)", k.VK_Q, "alt", later(switch, -1), "shift"),
        _rule("Alt+W (右の仮想デスクトップ)", k.VK_W, "alt", later(switch, 1), "shift"),
        _rule("Ctrl+Space -> Enter", k.VK_SPACE, "ctrl", _enter_without_ctrl),
        _rule("Win+C (ChatGPT を開く)", k.VK_C, "win", open_chatgpt, "shift alt"),
    ]
