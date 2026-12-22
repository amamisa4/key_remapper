"""アクティブウィンドウを、属するモニターの作業領域に対する割合でリサイズする。"""

from remapper.winapi import monitor_work_area, user32

SWP_NOMOVE, SWP_NOZORDER, SWP_NOACTIVATE = 0x0002, 0x0004, 0x0010
SW_RESTORE = 9


def resize_active_window(w_ratio: float, h_ratio: float,
                         x_ratio: float | None = None, y_ratio: float | None = None) -> bool:
    """x_ratio と y_ratio の両方を指定したときだけ移動する。"""
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return False
    # 最大化やスナップを解除しないと、ドラッグしたときに元の大きさへ戻る
    user32.ShowWindow(hwnd, SW_RESTORE)
    left, top, width, height = monitor_work_area(hwnd)
    flags = SWP_NOZORDER | SWP_NOACTIVATE
    x = y = 0
    if x_ratio is None or y_ratio is None:
        flags |= SWP_NOMOVE
    else:
        x, y = left + int(width * x_ratio), top + int(height * y_ratio)
    return bool(user32.SetWindowPos(hwnd, None, x, y, int(width * w_ratio), int(height * h_ratio), flags))
