"""仮想デスクトップ切替用マウスジェスチャーの状態判定。"""

# Win32 mouse message identifiers
WM_LBUTTONDOWN = 0x0201
WM_LBUTTONUP = 0x0202
WM_RBUTTONDOWN = 0x0204
WM_RBUTTONUP = 0x0205
WM_MBUTTONDOWN = 0x0207
WM_MBUTTONUP = 0x0208

SWITCH_LEFT = "switch_left"
SWITCH_RIGHT = "switch_right"


class MouseGestureState:
    """中クリックを修飾キーとして扱い、対応するUPイベントも抑止する。"""

    def __init__(self):
        self.reset()

    def reset(self) -> None:
        self.middle_pressed = False
        self._suppress_left_up = False
        self._suppress_right_up = False

    def handle(self, message: int) -> tuple[str | None, bool]:
        """(切替操作名, 元のマウスイベントを握りつぶすか) を返す。"""
        if message == WM_MBUTTONDOWN:
            self.middle_pressed = True
            # 中クリックはジェスチャー専用として扱う。
            return None, True

        if message == WM_MBUTTONUP:
            self.middle_pressed = False
            return None, True

        if message == WM_LBUTTONDOWN and self.middle_pressed:
            self._suppress_left_up = True
            return SWITCH_LEFT, True

        if message == WM_RBUTTONDOWN and self.middle_pressed:
            self._suppress_right_up = True
            return SWITCH_RIGHT, True

        if message == WM_LBUTTONUP and self._suppress_left_up:
            self._suppress_left_up = False
            return None, True

        if message == WM_RBUTTONUP and self._suppress_right_up:
            self._suppress_right_up = False
            return None, True

        return None, False
