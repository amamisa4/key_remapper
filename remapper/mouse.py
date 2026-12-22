"""中クリックを押しながらの左右クリックを、仮想デスクトップ切り替えにする。"""

from collections.abc import Callable
from functools import partial

from remapper import keys as k
from remapper import logger, send_input
from remapper.desktop import actions as desktop

WM_LBUTTONDOWN, WM_LBUTTONUP = 0x0201, 0x0202
WM_RBUTTONDOWN, WM_RBUTTONUP = 0x0204, 0x0205
_STEP_BY_DOWN = {WM_LBUTTONDOWN: -1, WM_RBUTTONDOWN: 1}
_DOWN_BY_UP = {WM_LBUTTONUP: WM_LBUTTONDOWN, WM_RBUTTONUP: WM_RBUTTONDOWN}


class MouseRemapper:
    def __init__(self, post: Callable):
        self._post = post
        self._suppressed: set[int] = set()  # 解放も握りつぶすボタン

    def reset(self) -> None:
        self._suppressed.clear()

    def handle(self, message: int) -> bool:
        """True を返したイベントはアプリに渡さない。"""
        if message in _STEP_BY_DOWN and send_input.is_down(k.VK_MBUTTON):
            self._suppressed.add(message)
            self._post(partial(desktop.switch_desktop, _STEP_BY_DOWN[message]))
            logger.info(f"中クリック併用: 仮想デスクトップ切り替え step={_STEP_BY_DOWN[message]}")
            return True
        button = _DOWN_BY_UP.get(message)
        if button in self._suppressed:
            self._suppressed.discard(button)
            return True
        return False
